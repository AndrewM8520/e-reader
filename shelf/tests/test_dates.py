"""Day and time labels everywhere the reader or the web page shows one.

Single-digit days and afternoon hours are the cases that matter: the labels drop the leading
zero ("2 Nov", "1:05").
"""

import json
from datetime import date, datetime

from fastapi.testclient import TestClient

from app import dashboard, dates, football, news
from app.config import Settings
from app.main import create_app
from tests.test_api import FakeDashboard
from tests.test_dashboard import ICAL, SYD

MON_2_NOV = date(2026, 11, 2)


def test_short_day_has_no_leading_zero():
    assert dates.short_day(MON_2_NOV) == "Mon 2 Nov"


def test_news_latest_brief_heading_is_the_long_date():
    briefs = {MON_2_NOV: news.parse_brief({"items": [{"headline": "H", "topic": "tech"}]})}
    chapters = news.to_chapters(news.compose(briefs, None, MON_2_NOV))
    assert chapters[-1][0] == "Mon 2 Nov"
    assert chapters[-1][1][0] == ("h1", "Monday 2 November")


def test_dashboard_clock_is_12_hour_without_leading_zero():
    def clock(h, m):
        return dashboard.time_block(SYD, datetime(2026, 11, 2, h, m, tzinfo=SYD))["clock"]

    assert clock(9, 5) == "9:05"
    assert clock(13, 5) == "1:05"
    assert clock(0, 30) == "12:30"
    assert clock(12, 0) == "12:00"
    assert dashboard.time_block(SYD, datetime(2026, 11, 2, 9, 5, tzinfo=SYD))["date"] == "Monday 2 November"


def test_calendar_next_event_day():
    # Sat 31 Oct has nothing, the next event is Monday's lecture
    assert dashboard.parse_calendar(ICAL, SYD, date(2026, 10, 31))["next"]["day"] == "Mon 2 Nov"


def test_football_match_day_is_in_local_time():
    schedule = {"events": [{
        "id": "1", "date": "2026-11-01T20:00Z", "season": {"displayName": "2026-27 English Premier League"},
        "competitions": [{"status": {"type": {"completed": True}}, "competitors": [
            {"id": "362", "homeAway": "home", "score": "2", "team": {"displayName": "Aston Villa"}},
            {"id": "1", "homeAway": "away", "score": "0", "team": {"displayName": "Fulham"}}]}],
    }]}
    # 20:00 UTC Sunday is 7 am Monday in Sydney
    assert football.parse_last_result(schedule, "362", SYD)["day"] == "Mon 2 Nov"


def test_web_page_shows_when_the_reader_last_checked_in(tmp_path):
    client = TestClient(create_app(Settings(data_dir=tmp_path / "d"), dashboard=FakeDashboard(),
                                   background_sync=False))
    client.app.state.db.set_device("last_seen", "2026-11-02T02:05:00+00:00")  # 1:05 pm AEDT
    assert "Reader last checked in Mon 2 Nov, 1:05 pm" in client.get("/").text


def test_news_page_heading_is_the_long_date(tmp_path):
    settings = Settings(data_dir=tmp_path / "d")
    settings.ensure_dirs()
    today = news.today_in(settings.timezone)
    (settings.news_dir / f"{today}.json").write_text(json.dumps({"items": [{"headline": "H", "topic": "tech"}]}))
    client = TestClient(create_app(settings, dashboard=FakeDashboard(), background_sync=False))
    assert f"<h1>{today:%A} {today.day} {today:%B}</h1>" in client.get("/news").text
