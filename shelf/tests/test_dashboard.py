import asyncio
import json
import logging
from datetime import date, datetime
from zoneinfo import ZoneInfo

import httpx

from app import dashboard
from app.config import Settings

SYD = ZoneInfo("Australia/Sydney")

WEATHER = {
    "current": {"temperature_2m": 21.6, "weather_code": 2},
    "daily": {"temperature_2m_max": [26.2], "temperature_2m_min": [15.4],
              "precipitation_probability_max": [10]},
}

ICAL = """BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//test//EN
BEGIN:VEVENT
UID:1
DTSTART;TZID=Australia/Sydney:20261029T140000
DTEND;TZID=Australia/Sydney:20261029T150000
SUMMARY:Mentor meeting
END:VEVENT
BEGIN:VEVENT
UID:2
DTSTART;TZID=Australia/Sydney:20261019T100000
DTEND;TZID=Australia/Sydney:20261019T120000
RRULE:FREQ=WEEKLY;BYDAY=MO,TH
SUMMARY:Lecture
END:VEVENT
BEGIN:VEVENT
UID:3
DTSTART;VALUE=DATE:20261029
DTEND;VALUE=DATE:20261030
SUMMARY:Assignment due
END:VEVENT
BEGIN:VEVENT
UID:4
DTSTART:20261029T080000Z
DTEND:20261029T090000Z
SUMMARY:Gym
END:VEVENT
END:VCALENDAR
"""


def test_parse_weather():
    w = dashboard.parse_weather(WEATHER)
    assert w == {"now_c": 22, "text": "partly cloudy", "max_c": 26, "min_c": 15, "rain_chance": 10}


def test_calendar_today_sorted_with_recurring_and_all_day():
    cal = dashboard.parse_calendar(ICAL, SYD, date(2026, 10, 29))
    assert cal["today"] == [
        {"time": "all day", "title": "Assignment due"},
        {"time": "10:00", "title": "Lecture"},
        {"time": "14:00", "title": "Mentor meeting"},
        {"time": "19:00", "title": "Gym"},  # 08:00 UTC = 19:00 AEDT
    ]
    assert "next" not in cal


def test_calendar_empty_day_shows_next_event():
    cal = dashboard.parse_calendar(ICAL, SYD, date(2026, 10, 31))  # Saturday
    assert cal["today"] == []
    assert cal["next"]["title"] == "Lecture"
    assert cal["next"]["day"] == "Mon 2 Nov"


def test_summarize_nas_handles_both_temperature_shapes():
    pools = [{"name": "tank", "healthy": True, "status": "ONLINE", "size": 1000, "allocated": 380}]
    apps = [{"name": "jellyfin", "state": "RUNNING"}, {"name": "minecraft", "state": "STOPPED"}]
    temps = {"sda": 34, "sdb": {"temp": 37.4}, "sdc": None}
    out = dashboard.summarize_nas(pools, apps, temps, {"uptime_seconds": 86400 * 3.25})
    assert out["pools"] == [{"name": "tank", "healthy": True, "status": "ONLINE", "used_pct": 38}]
    assert out["apps"] == [{"name": "jellyfin", "running": True},
                           {"name": "minecraft", "running": False}]
    assert out["disk_temp_c"] == {"min": 34, "max": 37}
    assert out["uptime_days"] == 3.2


def test_summarize_nas_with_nothing():
    assert dashboard.summarize_nas(None, None, None, None) == {}


def test_time_block():
    t = dashboard.time_block(SYD, datetime(2026, 10, 29, 7, 42, tzinfo=SYD))
    assert t["clock"] == "7:42"
    assert t["date"] == "Thursday 29 October"
    assert t["utc_offset_min"] == 660


class FakeWS:
    """Pretends to be TrueNAS's JSON-RPC websocket, including an unrelated event message."""

    def __init__(self, fail_methods=()):
        self.fail = set(fail_methods)
        self.sent = []
        self.queue = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *a):
        return False

    async def send(self, raw):
        msg = json.loads(raw)
        self.sent.append(msg["method"])
        self.queue.append({"jsonrpc": "2.0", "method": "collection_update", "params": {}})
        results = {
            "auth.login_with_api_key": True,
            "pool.query": [{"name": "tank", "healthy": True, "status": "ONLINE",
                            "size": 100, "allocated": 50}],
            "app.query": [{"name": "immich", "state": "RUNNING"}],
            "disk.temperatures": {"sda": 35},
            "system.info": {"uptime_seconds": 86400},
        }
        if msg["method"] in self.fail:
            self.queue.append({"jsonrpc": "2.0", "id": msg["id"],
                               "error": {"code": -1, "message": "nope"}})
        else:
            self.queue.append({"jsonrpc": "2.0", "id": msg["id"], "result": results[msg["method"]]})

    async def recv(self):
        return json.dumps(self.queue.pop(0))


def nas_settings(**kw):
    return Settings(truenas_host="nas.local", truenas_api_key="k", **kw)


def test_fetch_nas_over_jsonrpc():
    ws = FakeWS()
    out = asyncio.run(dashboard.fetch_nas(nas_settings(), connect=lambda *a, **k: ws))
    assert ws.sent[0] == "auth.login_with_api_key"
    assert out["pools"][0]["used_pct"] == 50
    assert out["apps"] == [{"name": "immich", "running": True}]
    assert out["disk_temp_c"] == {"min": 35, "max": 35}


def test_fetch_nas_one_failing_call_keeps_the_rest():
    ws = FakeWS(fail_methods={"disk.temperatures"})
    out = asyncio.run(dashboard.fetch_nas(nas_settings(), connect=lambda *a, **k: ws))
    assert "disk_temp_c" not in out
    assert out["pools"]


def test_dashboard_isolates_failures_and_caches(tmp_path):
    calls = {"weather": 0}

    def handler(request: httpx.Request):
        if "open-meteo" in request.url.host:
            calls["weather"] += 1
            return httpx.Response(200, json=WEATHER)
        return httpx.Response(500)  # calendar host is down

    s = Settings(ical_url="https://cal.example/basic.ics", dashboard_cache_seconds=300)
    d = dashboard.Dashboard(s, transport=httpx.MockTransport(handler))
    out = asyncio.run(d.get())
    assert out["weather"]["text"] == "partly cloudy"
    assert out["calendar"] is None
    assert out["errors"] and out["errors"][0].startswith("calendar:")
    assert "nas" not in out  # not configured, so not attempted
    asyncio.run(d.get())
    assert calls["weather"] == 1  # second call served from cache


def test_calendar_address_stays_out_of_logs_and_errors(caplog):
    s = Settings(ical_url="https://cal.example/private-SECRET/basic.ics")
    d = dashboard.Dashboard(s, transport=httpx.MockTransport(lambda request: httpx.Response(404)))
    with caplog.at_level(logging.INFO):
        out = asyncio.run(d.get())
    assert "calendar: HTTP 404" in out["errors"]
    assert "SECRET" not in caplog.text + str(out)
