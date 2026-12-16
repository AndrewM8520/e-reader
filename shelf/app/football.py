"""Aston Villa's last result and league position, from ESPN's public JSON (no key needed).

Shelf checks once an hour (SHELF_FOOTBALL_POLL_MINUTES), plus one extra check about two hours
after each kick-off, so a result shows up soon after full time without polling constantly.
The result goes on the dashboard and at the top of the News book.
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx

from .config import Settings
from .dates import short_day

log = logging.getLogger("shelf.football")

SITE = "https://site.api.espn.com/apis/site/v2/sports/soccer"
STANDINGS = "https://site.api.espn.com/apis/v2/sports/soccer"
FULL_TIME_AFTER = timedelta(minutes=115)   # kick-off + 90 min + half-time + stoppage
SECOND_LOOK_AFTER = timedelta(minutes=150)  # extra time, delays


def _parse_time(s: str) -> datetime:
    # ESPN writes "2026-10-28T19:45Z"
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def competition_name(event: dict) -> str:
    """'2026-27 English Carabao Cup' -> 'Carabao Cup'; 'UEFA Champions League' stays."""
    name = event.get("season", {}).get("displayName", "")
    name = re.sub(r"^\d{4}(-\d{2,4})?\s+", "", name)
    return re.sub(r"^English\s+", "", name).strip() or "Match"


def round_name(event: dict) -> str | None:
    """'Fourth Round', 'League Phase'; None when ESPN just repeats the season name."""
    rnd = (event.get("seasonType") or {}).get("name") or ""
    if not rnd or re.match(r"^\d{4}", rnd):
        return None
    return rnd


def is_friendly(event: dict) -> bool:
    return "friendly" in event.get("season", {}).get("displayName", "").lower()


def parse_last_result(schedule: dict, team_id: str, tz: ZoneInfo) -> dict | None:
    """Most recent finished competitive match, from the team's point of view."""
    done = []
    for e in schedule.get("events", []):
        comp = (e.get("competitions") or [{}])[0]
        if not comp.get("status", {}).get("type", {}).get("completed") or is_friendly(e):
            continue
        done.append((e, comp))
    if not done:
        return None
    event, comp = max(done, key=lambda ec: ec[0]["date"])
    us = next((c for c in comp["competitors"] if str(c["id"]) == str(team_id)), None)
    them = next((c for c in comp["competitors"] if str(c["id"]) != str(team_id)), None)
    if us is None or them is None:
        return None

    def score(c):
        s = c.get("score")
        s = s.get("displayValue") if isinstance(s, dict) else s
        try:
            return int(s)
        except (TypeError, ValueError):
            return None

    gf, ga = score(us), score(them)
    if gf is None or ga is None:
        return None
    kickoff = _parse_time(event["date"])
    return {
        "event_id": str(event["id"]),
        "kickoff": kickoff.isoformat(),
        "day": short_day(kickoff.astimezone(tz)),
        "competition": competition_name(event),
        "round": round_name(event),
        "home": us.get("homeAway") == "home",
        "team": us["team"]["displayName"],
        "opponent": them["team"]["displayName"],
        "goals_for": gf,
        "goals_against": ga,
        "result": "W" if gf > ga else "L" if gf < ga else "D",
        "venue": (comp.get("venue") or {}).get("fullName"),
    }


def parse_next_kickoff(fixtures: dict, now: datetime) -> str | None:
    times = []
    for e in fixtures.get("events", []):
        if is_friendly(e):
            continue
        t = _parse_time(e["date"])
        if t > now - SECOND_LOOK_AFTER:  # include a game that's underway
            times.append(t)
    return min(times).isoformat() if times else None


def parse_scorers(summary: dict, team_id: str) -> dict:
    """{'for': ["Watkins 23'"], 'against': [...]} using surnames."""
    out = {"for": [], "against": []}
    for ke in summary.get("keyEvents", []):
        if not ke.get("scoringPlay"):
            continue
        people = ke.get("participants") or []
        if not people:
            continue
        name = people[0]["athlete"]["displayName"].split()[-1]
        minute = (ke.get("clock") or {}).get("displayValue") or ""
        kind = (ke.get("type") or {}).get("text", "").lower()
        tag = " (og)" if "own" in kind else " (pen)" if "penalty" in kind else ""
        side = "for" if str((ke.get("team") or {}).get("id")) == str(team_id) else "against"
        out[side].append(f"{name} {minute}{tag}".strip())
    return out


def parse_table(standings: dict, team_id: str) -> dict | None:
    for group in standings.get("children", []):
        entries = group.get("standings", {}).get("entries", [])

        def stat(entry, name):
            for s in entry["stats"]:
                if s["name"] == name:
                    v = s.get("value")
                    return int(v) if isinstance(v, (int, float)) else int(float(s["displayValue"]))
            return None

        ranked = sorted(entries, key=lambda e: stat(e, "rank") or 99)
        ours = next((e for e in ranked if str(e["team"]["id"]) == str(team_id)), None)
        if ours is None:
            continue
        pts = stat(ours, "points")
        fourth = stat(ranked[3], "points") if len(ranked) >= 4 else None
        return {
            "league": re.sub(r"^(\d{4}(-\d{2,4})?\s+)?(English\s+)?", "",
                             group.get("name") or "Premier League"),
            "position": stat(ours, "rank"),
            "points": pts,
            "played": stat(ours, "gamesPlayed"),
            "won": stat(ours, "wins"),
            "drawn": stat(ours, "ties"),
            "lost": stat(ours, "losses"),
            "goal_diff": stat(ours, "pointDifferential"),
            "points_off_4th": max(0, fourth - pts) if fourth is not None and pts is not None else None,
        }
    return None


# ---------------------------------------------------------------- words

def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def result_line(last: dict) -> str:
    """'Lost 3–0 at AFC Bournemouth' / 'Beat Manchester City 2–1 at home' / 'Drew 2–2 with Brentford'."""
    hi, lo = max(last["goals_for"], last["goals_against"]), min(last["goals_for"], last["goals_against"])
    where = "at home" if last["home"] else "away"
    if last["result"] == "W":
        return f"Beat {last['opponent']} {hi}–{lo} {where}"
    if last["result"] == "L":
        return (f"Lost {hi}–{lo} at {last['opponent']}" if not last["home"]
                else f"Lost {hi}–{lo} to {last['opponent']} at home")
    return f"Drew {hi}–{lo} with {last['opponent']} {where}"


def context_line(last: dict) -> str:
    parts = [last["competition"]]
    if last.get("round"):
        parts[0] += f", {last['round']}"
    parts.append(last["day"])
    return " · ".join(parts)


def table_line(t: dict) -> str:
    gd = t["goal_diff"]
    line = (f"{ordinal(t['position'])} in the {t['league']} · {t['points']} pts from "
            f"{t['played']} (W{t['won']} D{t['drawn']} L{t['lost']}, GD {gd:+d})")
    if t.get("points_off_4th"):
        line += f" · {t['points_off_4th']} pts off 4th"
    elif t["position"] <= 4:
        line += " · in the top 4"
    return line


def for_dashboard(state: dict | None) -> dict | None:
    """The small, display-ready version the reader's dashboard draws."""
    if not state or not (state.get("last") or state.get("table")):
        return None
    last = state.get("last")
    return {
        "team": (last or {}).get("team"),
        "result": result_line(last) if last else None,
        "context": context_line(last) if last else None,
        "score": (f"{last['goals_for']}–{last['goals_against']}" if last else None),
        "outcome": last["result"] if last else None,
        "table": table_line(state["table"]) if state.get("table") else None,
        "checked_at": state.get("checked_at"),
    }


def summary_text(state: dict) -> str | None:
    """One line for the web page and logs."""
    last = state.get("last")
    if not last:
        return None
    return f"{result_line(last)} ({last['competition']}, {last['day']})"


# ---------------------------------------------------------------- fetching

def state_path(settings: Settings) -> Path:
    return settings.data_dir / "football.json"


def load_state(settings: Settings) -> dict | None:
    path = state_path(settings)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError:
        return None


def refresh(settings: Settings, transport: httpx.BaseTransport | None = None,
            now: datetime | None = None) -> dict:
    """Fetch and store the latest state. Keeps the previous values for anything that fails."""
    now = now or datetime.now(timezone.utc)
    tz = ZoneInfo(settings.timezone)
    team = settings.football_team_id
    old = load_state(settings) or {}
    state = dict(old)
    state["errors"] = []
    with httpx.Client(transport=transport, timeout=20, headers={"User-Agent": "Shelf"}) as client:
        def get(url, **params):
            resp = client.get(url, params=params or None)
            resp.raise_for_status()
            return resp.json()

        try:
            last = parse_last_result(get(f"{SITE}/all/teams/{team}/schedule"), team, tz)
            if last:
                old_last = old.get("last") or {}
                if old_last.get("event_id") == last["event_id"] and "scorers" in old_last:
                    last["scorers"] = old_last["scorers"]  # one summary download per match
                else:
                    try:
                        last["scorers"] = parse_scorers(
                            get(f"{SITE}/all/summary", event=last["event_id"]), team)
                    except (httpx.HTTPError, ValueError, KeyError) as exc:
                        state["errors"].append(f"scorers: {exc.__class__.__name__}")
                state["last"] = last
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            state["errors"].append(f"results: {exc.__class__.__name__}")
        try:
            state["next_kickoff"] = parse_next_kickoff(
                get(f"{SITE}/all/teams/{team}/schedule", fixture="true"), now)
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            state["errors"].append(f"fixtures: {exc.__class__.__name__}")
        try:
            table = parse_table(get(f"{STANDINGS}/{settings.football_league}/standings"), team)
            if table:
                state["table"] = table
        except (httpx.HTTPError, ValueError, KeyError) as exc:
            state["errors"].append(f"table: {exc.__class__.__name__}")
    state["checked_at"] = now.isoformat()
    state_path(settings).write_text(json.dumps(state, indent=1))
    if state["errors"]:
        log.warning("football refresh had errors: %s", state["errors"])
    return state


def next_check_in(now: datetime, next_kickoff: str | None, poll_minutes: int) -> float:
    """Seconds until the next check: the regular poll, or sooner if a full-time check is due."""
    regular = timedelta(minutes=max(15, poll_minutes))
    wait = regular
    if next_kickoff:
        kickoff = datetime.fromisoformat(next_kickoff)
        for after in (FULL_TIME_AFTER, SECOND_LOOK_AFTER):
            due = kickoff + after
            if now < due < now + wait:
                wait = due - now
                break
    return max(60.0, wait.total_seconds())


def news_blocks(state: dict | None) -> list[tuple[str, str]]:
    """Blocks for the top of the News book (empty when there's nothing to show)."""
    if not state or not (state.get("last") or state.get("table")):
        return []
    last = state.get("last")
    team = (last or {}).get("team") or state.get("team") or "Your team"
    blocks: list[tuple[str, str]] = [("h1", team)]
    if last:
        blocks.append(("h3", result_line(last)))
        blocks.append(("small", context_line(last)))
        sc = last.get("scorers") or {}
        if sc.get("for"):
            blocks.append(("p", f"{team}: " + ", ".join(sc["for"])))
        if sc.get("against"):
            blocks.append(("p", f"{last['opponent']}: " + ", ".join(sc["against"])))
    if state.get("table"):
        blocks.append(("p", table_line(state["table"])))
    return blocks
