import io
import json
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import pytest
from fastapi.testclient import TestClient

from app import football, news
from app.config import Settings
from app.main import create_app
from tests.test_api import AUTH, TOKEN, FakeDashboard

FIX = Path(__file__).parent / "fixtures"
SYD = ZoneInfo("Australia/Sydney")
VILLA = "362"


def load(name):
    return json.loads((FIX / name).read_text())


# ---------------------------------------------------------------- parsing (real ESPN data, Oct 2026)

def test_last_result_is_latest_competitive_match():
    last = football.parse_last_result(load("espn_schedule.json"), VILLA, SYD)
    assert last["opponent"] == "AFC Bournemouth"
    assert (last["goals_for"], last["goals_against"], last["result"]) == (0, 3, "L")
    assert last["home"] is False
    assert last["competition"] == "Carabao Cup"
    assert last["round"] == "Fourth Round"
    assert last["day"] == "Thu 29 Oct"  # 19:45 UTC Wed = 6:45 am Thu in Sydney


def test_friendlies_are_skipped():
    sched = load("espn_schedule.json")
    latest = max(sched["events"], key=lambda e: e["date"])
    latest["season"]["displayName"] = "2026 Club Friendly"
    last = football.parse_last_result(sched, VILLA, SYD)
    assert last["opponent"] != "AFC Bournemouth"


def test_unfinished_matches_are_ignored():
    sched = load("espn_schedule.json")
    latest = max(sched["events"], key=lambda e: e["date"])
    latest["competitions"][0]["status"]["type"]["completed"] = False
    assert football.parse_last_result(sched, VILLA, SYD)["opponent"] != "AFC Bournemouth"


@pytest.mark.parametrize("raw, short", [
    ("2026-27 English Carabao Cup", "Carabao Cup"),
    ("2026-27 English Premier League", "Premier League"),
    ("2026 UEFA Champions League", "UEFA Champions League"),
    ("UEFA Europa League", "UEFA Europa League"),
    ("", "Match"),
])
def test_competition_names_lose_the_season_and_english(raw, short):
    assert football.competition_name({"season": {"displayName": raw}}) == short


def test_premier_league_has_no_round_and_short_name():
    sched = load("espn_schedule.json")
    pl = [e for e in sched["events"] if "Premier" in e["season"]["displayName"]][-1]
    assert football.competition_name(pl) == "Premier League"
    assert football.round_name(pl) is None


def test_scorers_split_by_side():
    sc = football.parse_scorers(load("espn_summary.json"), VILLA)
    assert sc["for"] == []
    assert sc["against"] == ["Adli 7'", "Cook 51'", "Rodríguez 69'"]


def test_scorer_tags_for_pens_and_own_goals():
    summary = {"keyEvents": [
        {"type": {"text": "Penalty - Scored"}, "clock": {"displayValue": "12'"}, "scoringPlay": True,
         "team": {"id": VILLA}, "participants": [{"athlete": {"displayName": "Ollie Watkins"}}]},
        {"type": {"text": "Own Goal"}, "clock": {"displayValue": "80'"}, "scoringPlay": True,
         "team": {"id": "1"}, "participants": [{"athlete": {"displayName": "Some Defender"}}]},
        {"type": {"text": "Yellow Card"}, "scoringPlay": False, "team": {"id": VILLA},
         "participants": [{"athlete": {"displayName": "X"}}]},
    ]}
    assert football.parse_scorers(summary, VILLA) == {"for": ["Watkins 12' (pen)"],
                                                     "against": ["Defender 80' (og)"]}


def test_table_position_and_gap_to_fourth():
    t = football.parse_table(load("espn_standings.json"), VILLA)
    entries = load("espn_standings.json")["children"][0]["standings"]["entries"]
    pts = {e["team"]["id"]: next(s["value"] for s in e["stats"] if s["name"] == "points") for e in entries}
    rank = {e["team"]["id"]: next(s["value"] for s in e["stats"] if s["name"] == "rank") for e in entries}
    fourth = next(tid for tid, r in rank.items() if r == 4)
    assert (t["position"], t["points"], t["played"]) == (9, 11, 8)
    assert (t["won"], t["drawn"], t["lost"], t["goal_diff"]) == (3, 2, 3, -3)
    assert t["points_off_4th"] == pts[fourth] - 11
    assert t["league"] == "Premier League"


def test_next_kickoff_from_fixtures():
    now = datetime(2026, 10, 29, 12, 0, tzinfo=timezone.utc)
    assert football.parse_next_kickoff(load("espn_fixtures.json"), now) == "2026-10-31T20:00:00+00:00"


# ---------------------------------------------------------------- words

def result(gf, ga, home, opp="Fulham"):
    return {"goals_for": gf, "goals_against": ga, "home": home, "opponent": opp,
            "result": "W" if gf > ga else "L" if gf < ga else "D"}


def test_result_lines_read_naturally():
    assert football.result_line(result(0, 3, False, "AFC Bournemouth")) == "Lost 3–0 at AFC Bournemouth"
    assert football.result_line(result(2, 1, True, "Manchester City")) == "Beat Manchester City 2–1 at home"
    assert football.result_line(result(1, 2, True)) == "Lost 2–1 to Fulham at home"
    assert football.result_line(result(3, 2, False)) == "Beat Fulham 3–2 away"
    assert football.result_line(result(2, 2, True)) == "Drew 2–2 with Fulham at home"


def test_table_line():
    t = {"league": "Premier League", "position": 9, "points": 11, "played": 8, "won": 3,
         "drawn": 2, "lost": 3, "goal_diff": -3, "points_off_4th": 5}
    assert football.table_line(t) == ("9th in the Premier League · 11 pts from 8 "
                                      "(W3 D2 L3, GD -3) · 5 pts off 4th")
    assert football.table_line({**t, "position": 2, "points_off_4th": 0}).endswith("in the top 4")
    assert [football.ordinal(n) for n in (1, 2, 3, 4, 11, 12, 13, 21, 22)] == \
        ["1st", "2nd", "3rd", "4th", "11th", "12th", "13th", "21st", "22nd"]


# ---------------------------------------------------------------- when to check

def test_regular_poll_when_no_game_soon():
    now = datetime(2026, 10, 29, 12, 0, tzinfo=timezone.utc)
    assert football.next_check_in(now, "2026-11-03T20:00:00+00:00", 60) == 3600


def test_checks_at_full_time_when_it_comes_before_the_next_poll():
    kickoff = datetime(2026, 10, 31, 20, 0, tzinfo=timezone.utc)
    now = kickoff + timedelta(minutes=90)  # 25 min before the full-time check
    assert football.next_check_in(now, kickoff.isoformat(), 60) == 25 * 60
    now = kickoff + timedelta(minutes=120)  # past full time: the second look at +150
    assert football.next_check_in(now, kickoff.isoformat(), 60) == 30 * 60


def test_poll_interval_has_a_floor():
    now = datetime(2026, 10, 29, tzinfo=timezone.utc)
    assert football.next_check_in(now, None, 1) == 15 * 60


# ---------------------------------------------------------------- refresh

def espn(calls, fail=()):
    def handler(request: httpx.Request):
        url = str(request.url)
        calls.append(url)
        for bad in fail:
            if bad in url:
                return httpx.Response(500)
        if "/standings" in url:
            return httpx.Response(200, json=load("espn_standings.json"))
        if "/summary" in url:
            return httpx.Response(200, json=load("espn_summary.json"))
        if "fixture=true" in url:
            return httpx.Response(200, json=load("espn_fixtures.json"))
        if "/schedule" in url:
            return httpx.Response(200, json=load("espn_schedule.json"))
        return httpx.Response(404)
    return httpx.MockTransport(handler)


@pytest.fixture
def settings(tmp_path):
    s = Settings(data_dir=tmp_path / "data", device_token=TOKEN)
    s.ensure_dirs()
    return s


NOW = datetime(2026, 10, 29, 12, 0, tzinfo=timezone.utc)


def test_refresh_stores_everything_and_fetches_scorers_once(settings):
    calls = []
    state = football.refresh(settings, espn(calls), NOW)
    assert state["errors"] == []
    assert state["last"]["scorers"]["against"][0] == "Adli 7'"
    assert state["table"]["position"] == 9
    assert state["next_kickoff"] == "2026-10-31T20:00:00+00:00"
    assert football.load_state(settings)["last"]["opponent"] == "AFC Bournemouth"
    football.refresh(settings, espn(calls), NOW)
    assert sum("/summary" in c for c in calls) == 1  # same match: scorers reused


def test_refresh_keeps_old_values_when_a_call_fails(settings):
    football.refresh(settings, espn([]), NOW)
    state = football.refresh(settings, espn([], fail=("/standings",)), NOW)
    assert state["table"]["position"] == 9
    assert state["errors"] == ["table: HTTPStatusError"]


def test_dashboard_and_news_shapes(settings):
    state = football.refresh(settings, espn([]), NOW)
    dash = football.for_dashboard(state)
    assert dash["team"] == "Aston Villa" and dash["score"] == "0–3" and dash["outcome"] == "L"
    assert dash["context"] == "Carabao Cup, Fourth Round · Thu 29 Oct"
    blocks = football.news_blocks(state)
    assert blocks[0] == ("h1", "Aston Villa")
    assert ("h3", "Lost 3–0 at AFC Bournemouth") in blocks
    assert ("p", "AFC Bournemouth: Adli 7', Cook 51', Rodríguez 69'") in blocks
    assert football.news_blocks(None) == []


# ---------------------------------------------------------------- through the app

def test_dashboard_api_and_news_book_include_villa(settings):
    football.refresh(settings, espn([]), NOW)
    today = news.today_in(settings.timezone)
    (settings.news_dir / f"{today}.json").write_text(json.dumps({"items": [
        {"key": "a", "topic": "villa", "headline": "Villa sign a striker", "summary": "S.",
         "importance": 3, "sources": [{"name": "BBC", "url": "https://bbc.co.uk"}]}]}))
    client = TestClient(create_app(settings, dashboard=FakeDashboard(), background_sync=False))
    dash = client.get("/api/dashboard", headers=AUTH).json()
    assert dash["football"]["result"] == "Lost 3–0 at AFC Bournemouth"
    resp = client.get("/api/books/news.epub", headers=AUTH)
    with zipfile.ZipFile(io.BytesIO(resp.content)) as zf:
        first = zf.read("OEBPS/chapter1.xhtml").decode()
        second = zf.read("OEBPS/chapter2.xhtml").decode()
    assert "<h1>Aston Villa</h1>" in first and "Lost 3–0 at AFC Bournemouth" in first
    assert "<h2>Aston Villa news</h2>" in second and "Villa sign a striker" in second
    page = client.get("/news").text
    assert "Lost 3–0 at AFC Bournemouth" in page and "Adli 7&#39;" in page
    assert "Lost 3–0 at AFC Bournemouth" in client.get("/").text


def test_football_off_when_no_team(tmp_path):
    s = Settings(data_dir=tmp_path / "d", football_team_id="")
    client = TestClient(create_app(s, dashboard=FakeDashboard(), background_sync=False))
    assert client.get("/api/dashboard").json()["football"] is None
