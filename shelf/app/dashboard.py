"""Builds the one small JSON the reader draws its dashboard from.

Each section is fetched independently: if the weather API is down, the calendar and NAS
status still come through, and the failure is listed in "errors".
"""

from __future__ import annotations

import asyncio
import json
import ssl
import time
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import httpx

from .config import Settings
from .dates import clock, long_day, short_day

OPEN_METEO = "https://api.open-meteo.com/v1/forecast"

WMO_TEXT = {
    0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "overcast",
    45: "fog", 48: "fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle",
    56: "freezing drizzle", 57: "freezing drizzle", 61: "light rain", 63: "rain",
    65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow",
    73: "snow", 75: "heavy snow", 77: "snow grains", 80: "showers", 81: "showers",
    82: "heavy showers", 85: "snow showers", 86: "snow showers", 95: "thunderstorm",
    96: "storm, hail", 99: "storm, hail",
}


# ---------------------------------------------------------------- weather

def parse_weather(data: dict) -> dict:
    cur = data.get("current", {})
    daily = data.get("daily", {})

    def first(key):
        vals = daily.get(key) or [None]
        return vals[0]

    code = cur.get("weather_code")
    out = {
        "now_c": round(cur["temperature_2m"]) if cur.get("temperature_2m") is not None else None,
        "text": WMO_TEXT.get(code, "unknown"),
        "max_c": round(first("temperature_2m_max")) if first("temperature_2m_max") is not None else None,
        "min_c": round(first("temperature_2m_min")) if first("temperature_2m_min") is not None else None,
        "rain_chance": first("precipitation_probability_max"),
    }
    return out


async def fetch_weather(client: httpx.AsyncClient, s: Settings) -> dict:
    params = {
        "latitude": s.latitude, "longitude": s.longitude, "timezone": s.timezone,
        "current": "temperature_2m,weather_code",
        "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
        "forecast_days": 1,
    }
    resp = await client.get(OPEN_METEO, params=params, timeout=15)
    resp.raise_for_status()
    return parse_weather(resp.json())


# ---------------------------------------------------------------- calendar

def parse_calendar(ical_text: str, tz: ZoneInfo, today: date, limit: int = 5) -> dict:
    import icalendar
    import recurring_ical_events

    cal = icalendar.Calendar.from_ical(ical_text)
    start = datetime.combine(today, datetime.min.time(), tz)
    week_end = start + timedelta(days=7)
    events = []
    for ev in recurring_ical_events.of(cal).between(start, week_end):
        dt = ev.get("DTSTART").dt
        all_day = not isinstance(dt, datetime)
        if all_day:
            local = datetime.combine(dt, datetime.min.time(), tz)
        else:
            local = dt.astimezone(tz) if dt.tzinfo else dt.replace(tzinfo=tz)
        events.append((local, all_day, str(ev.get("SUMMARY", "(no title)"))))
    events.sort(key=lambda e: (e[0], not e[1]))

    def fmt(e):
        local, all_day, title = e
        return {"time": "all day" if all_day else local.strftime("%H:%M"), "title": title[:60]}

    todays = [fmt(e) for e in events if e[0].date() == today][:limit]
    upcoming = next((e for e in events if e[0].date() > today), None)
    out = {"today": todays}
    if not todays and upcoming:
        nxt = fmt(upcoming)
        nxt["day"] = short_day(upcoming[0])
        out["next"] = nxt
    return out


async def fetch_calendar(client: httpx.AsyncClient, s: Settings) -> dict:
    url = s.ical_url.replace("webcal://", "https://", 1)
    resp = await client.get(url, timeout=20, follow_redirects=True)
    resp.raise_for_status()
    tz = ZoneInfo(s.timezone)
    return parse_calendar(resp.text, tz, datetime.now(tz).date())


# ---------------------------------------------------------------- TrueNAS

def summarize_nas(pools: list | None, apps: list | None, temps: dict | None,
                  info: dict | None) -> dict:
    out: dict = {}
    if pools is not None:
        out["pools"] = []
        for p in pools:
            size, used = p.get("size") or 0, p.get("allocated") or 0
            out["pools"].append({
                "name": p.get("name"),
                "healthy": bool(p.get("healthy")),
                "status": p.get("status"),
                "used_pct": round(100 * used / size) if size else None,
            })
    if apps is not None:
        out["apps"] = [{"name": a.get("name"), "running": a.get("state") == "RUNNING"}
                       for a in apps]
    if temps:
        values = []
        for v in temps.values():
            if isinstance(v, dict):
                v = v.get("temp") or v.get("temperature")
            if isinstance(v, (int, float)):
                values.append(v)
        if values:
            out["disk_temp_c"] = {"min": round(min(values)), "max": round(max(values))}
    if info and info.get("uptime_seconds") is not None:
        out["uptime_days"] = round(info["uptime_seconds"] / 86400, 1)
    return out


class TrueNASClient:
    """Minimal JSON-RPC 2.0 over WebSocket client (TrueNAS 25.04+; REST is being removed)."""

    def __init__(self, ws):
        self.ws = ws
        self._next = 0

    async def call(self, method: str, params: list | None = None):
        self._next += 1
        msg_id = self._next
        await self.ws.send(json.dumps({"jsonrpc": "2.0", "id": msg_id, "method": method,
                                       "params": params or []}))
        while True:
            reply = json.loads(await asyncio.wait_for(self.ws.recv(), timeout=15))
            if reply.get("id") != msg_id:
                continue  # skip event notifications
            if "error" in reply:
                raise RuntimeError(f"{method}: {reply['error'].get('message', reply['error'])}")
            return reply.get("result")


async def fetch_nas(s: Settings, connect=None) -> dict:
    import websockets

    connect = connect or websockets.connect
    ctx = ssl.create_default_context()
    if not s.truenas_verify_tls:  # TrueNAS ships a self-signed cert by default
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
    uri = f"wss://{s.truenas_host}/api/current"
    async with connect(uri, ssl=ctx, open_timeout=10, max_size=2**22) as ws:
        rpc = TrueNASClient(ws)
        if not await rpc.call("auth.login_with_api_key", [s.truenas_api_key]):
            raise RuntimeError("TrueNAS rejected the API key")

        async def safe(method, params=None):
            try:
                return await rpc.call(method, params)
            except Exception:
                return None

        pools = await safe("pool.query")
        apps = await safe("app.query")
        temps = await safe("disk.temperatures")
        info = await safe("system.info")
    return summarize_nas(pools, apps, temps, info)


# ---------------------------------------------------------------- assembly

def time_block(tz: ZoneInfo, now: datetime | None = None) -> dict:
    now = now or datetime.now(tz)
    offset = now.utcoffset() or timedelta(0)
    return {
        "epoch": int(now.timestamp()),
        "utc_offset_min": int(offset.total_seconds() // 60),
        "clock": clock(now),
        "date": long_day(now),
    }


def _error_text(exc: Exception) -> str:
    """Short reason for "errors". httpx puts the URL in its HTTP status errors, and the calendar's URL
    is a secret, so those are reduced to the status code."""
    if isinstance(exc, httpx.HTTPStatusError):
        return f"HTTP {exc.response.status_code}"
    return f"{exc.__class__.__name__}: {str(exc)[:120]}"


class Dashboard:
    def __init__(self, settings: Settings, transport: httpx.AsyncBaseTransport | None = None,
                 nas_connect=None):
        self.s = settings
        self.transport = transport
        self.nas_connect = nas_connect
        self._cache: dict | None = None
        self._cached_at = 0.0
        self._lock = asyncio.Lock()

    async def build(self) -> dict:
        out: dict = {"errors": []}
        async with httpx.AsyncClient(transport=self.transport,
                                     headers={"User-Agent": "Shelf/1.0"}) as client:
            tasks = {"weather": fetch_weather(client, self.s)}
            if self.s.ical_url:
                tasks["calendar"] = fetch_calendar(client, self.s)
            if self.s.truenas_host and self.s.truenas_api_key:
                tasks["nas"] = fetch_nas(self.s, self.nas_connect)
            results = await asyncio.gather(*tasks.values(), return_exceptions=True)
        for name, res in zip(tasks, results, strict=True):
            if isinstance(res, Exception):
                out[name] = None
                out["errors"].append(f"{name}: {_error_text(res)}")
            else:
                out[name] = res
        return out

    async def get(self) -> dict:
        async with self._lock:
            fresh = time.monotonic() - self._cached_at < self.s.dashboard_cache_seconds
            if self._cache is None or not fresh:
                self._cache = await self.build()
                self._cached_at = time.monotonic()
            result = dict(self._cache)
        result["time"] = time_block(ZoneInfo(self.s.timezone))  # clock is never stale
        return result
