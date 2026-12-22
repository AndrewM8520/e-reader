import asyncio
import json
import zipfile
from datetime import date, timedelta

import httpx
import pytest
from fastapi.testclient import TestClient

from app import news
from app.config import Settings
from app.main import create_app
from tests.test_api import AUTH, TOKEN, FakeDashboard


def item(key, importance=3, topic="tech", headline=None, summary="Summary.", why="", sources=None):
    return {"key": key, "topic": topic, "headline": headline or f"Headline {key}",
            "summary": summary, "why": why, "importance": importance,
            "sources": sources if sources is not None else [{"name": "Reuters",
                                                             "url": "https://reuters.com/x"}]}


def write_brief(settings, day: date, items):
    settings.news_dir.mkdir(parents=True, exist_ok=True)
    (settings.news_dir / f"{day.isoformat()}.json").write_text(
        json.dumps({"date": day.isoformat(), "items": items}))


def briefs_from(spec: dict[date, list[dict]]):
    out = {}
    for d, items in spec.items():
        parsed = news.parse_brief({"items": items})
        for it in parsed:
            it.day = d
        out[d] = parsed
    return out


D = date(2026, 10, 29)


# ---------------------------------------------------------------- parsing

def test_parse_brief_cleans_bad_input():
    items = news.parse_brief({"items": [
        {"headline": "  Real story  ", "importance": 9, "topic": "Weird", "key": "Big News!!"},
        {"headline": "", "importance": 5},
        "not a dict",
        {"headline": "No importance", "importance": "high", "sources": [{}, {"name": "ABC"}]},
    ]})
    assert [i.headline for i in items] == ["Real story", "No importance"]
    assert items[0].importance == 5 and items[0].topic == "world" and items[0].key == "big-news"
    assert items[1].importance == 3 and items[1].sources == [{"name": "ABC"}]


# ---------------------------------------------------------------- composing

def test_first_time_shows_latest_only():
    comp = news.compose(briefs_from({D: [item("a")]}), None, D)
    assert comp.latest_day == D and comp.catchup == []


def test_read_yesterday_means_no_catchup():
    b = briefs_from({D - timedelta(1): [item("x", 5)], D: [item("a")]})
    comp = news.compose(b, D - timedelta(1), D)
    assert comp.catchup == []


def test_catchup_keeps_only_big_deduped_and_skips_todays_stories():
    b = briefs_from({
        D - timedelta(4): [item("a", 5, summary="old write-up"), item("b", 3)],
        D - timedelta(3): [item("a", 4, summary="newer write-up"), item("c", 4, topic="cars")],
        D - timedelta(2): [item("d", 4)],
        D - timedelta(1): [item("e", 2)],
        D: [item("d", 3), item("today", 3)],
    })
    comp = news.compose(b, D - timedelta(5), D)
    assert [i.key for i in comp.catchup] == ["a", "c"]
    a = comp.catchup[0]
    assert a.summary == "newer write-up"   # latest version of a running story
    assert a.importance == 5               # but at its highest importance
    assert a.day == D - timedelta(3)
    assert comp.missed_days == 4 and comp.missed_total == 6
    assert comp.catchup_since == D - timedelta(5)


def test_catchup_is_capped_and_ranked():
    b = briefs_from({
        D - timedelta(2): [item(f"s{i}", 4) for i in range(10)] + [item("huge", 5)],
        D - timedelta(1): [item(f"t{i}", 4) for i in range(10)],
        D: [item("today")],
    })
    comp = news.compose(b, D - timedelta(3), D, max_catchup=5)
    assert len(comp.catchup) == 5
    assert comp.catchup[0].key == "huge"
    # among equal importance, newer days first
    assert all(i.day == D - timedelta(1) for i in comp.catchup[1:])


def test_future_dated_brief_is_ignored_and_stale_brief_still_shows():
    b = briefs_from({D - timedelta(3): [item("old")], D + timedelta(1): [item("future")]})
    comp = news.compose(b, None, D)
    assert comp.latest_day == D - timedelta(3)


def test_no_briefs_means_no_book():
    assert news.compose({}, None, D) is None


def test_chapters_put_catchup_first_and_group_topics():
    b = briefs_from({
        D - timedelta(2): [item("big", 5, why="It changes things")],
        D: [item("w", 4, topic="world"), item("t", 3, topic="tech"), item("c", 5, topic="cars")],
    })
    chapters = news.to_chapters(news.compose(b, D - timedelta(3), D))
    assert [c[0] for c in chapters] == ["Since you last read", "Thu 29 Oct"]
    catch = chapters[0][1]
    assert ("h1", "Since you last read (Mon 26 Oct)") in catch
    assert ("small", "Only the big stories: 1 of 1 from 1 brief you missed.") in catch
    assert ("em_p", "Why it matters: It changes things") in catch
    assert ("small", "Tue 27 Oct · Engineering, tech & AI · major story") in catch
    headings = [t for k, t in chapters[1][1] if k == "h2"]
    assert headings == ["Engineering, tech & AI", "JDM & cars", "Australia & world"]
    # under topic headings, stories don't repeat their topic; a 5 is still flagged
    smalls = [t for k, t in chapters[1][1] if k == "small" and not t.startswith("Sources")]
    assert smalls == ["major story"]


# ---------------------------------------------------------------- the book file

@pytest.fixture
def settings(tmp_path):
    s = Settings(data_dir=tmp_path / "data", device_token=TOKEN, news_repo="me/e-reader",
                 github_token="ghp_test")
    s.ensure_dirs()
    return s


def test_build_book_writes_epub_and_reuses_it(settings):
    write_brief(settings, D, [item("a", 4, headline="Robot <arm> & more")])
    comp, path = news.build_book(settings, None, D)
    with zipfile.ZipFile(path) as zf:
        text = zf.read("OEBPS/chapter1.xhtml").decode()
    assert "Robot &lt;arm&gt; &amp; more" in text
    mtime = path.stat().st_mtime_ns
    news.build_book(settings, None, D)
    assert path.stat().st_mtime_ns == mtime  # unchanged inputs, no rewrite


# ---------------------------------------------------------------- GitHub sync

def github(files: dict[str, str], shas: dict[str, str] | None = None, status=200, log=None):
    shas = shas or {}

    def handler(request: httpx.Request):
        if log is not None:
            log.append((request.method, request.url.path, request.headers.get("authorization")))
        if status != 200:
            return httpx.Response(status)
        path = request.url.path
        if path.endswith("/contents/briefs"):
            listing = [{"name": n, "path": f"briefs/{n}", "sha": shas.get(n, "sha-" + n),
                        "type": "file"} for n in files]
            return httpx.Response(200, json=listing)
        name = path.rsplit("/", 1)[-1]
        assert request.headers["accept"] == "application/vnd.github.raw+json"
        return httpx.Response(200, text=files[name])
    return httpx.MockTransport(handler)


def test_sync_downloads_new_briefs_once(settings):
    today = date.today()
    files = {f"{today}.json": json.dumps({"items": [item("a")]}), "README.md": "hi",
             f"{today - timedelta(1)}.json": json.dumps({"items": [item("b")]})}
    log = []
    res = news.sync_from_github(settings, github(files, log=log))
    assert res.error is None and sorted(res.downloaded) == sorted(
        [f"{today}.json", f"{today - timedelta(1)}.json"])
    assert all(a == "Bearer ghp_test" for _, _, a in log)
    assert (settings.news_dir / f"{today}.json").exists()
    assert not (settings.news_dir / "README.md").exists()
    res2 = news.sync_from_github(settings, github(files))
    assert res2.downloaded == []  # same shas, nothing fetched again
    res3 = news.sync_from_github(settings, github(files, shas={f"{today}.json": "new"}))
    assert res3.downloaded == [f"{today}.json"]  # brief was rewritten upstream


def test_sync_skips_invalid_json_and_old_files(settings):
    today = date.today()
    files = {f"{today}.json": "{not json", f"{today - timedelta(400)}.json": "{}"}
    res = news.sync_from_github(settings, github(files))
    assert res.downloaded == [] and res.error is None


def test_sync_reports_bad_token_and_missing_branch(settings):
    assert news.sync_from_github(settings, github({}, status=401)).error == "GitHub rejected the token"
    assert news.sync_from_github(settings, github({}, status=404)).error == "No briefs on GitHub yet"


def test_sync_not_configured(tmp_path):
    s = Settings(data_dir=tmp_path / "d")
    s.ensure_dirs()
    assert "isn't set up" in news.sync_from_github(s).error


# ---------------------------------------------------------------- API

@pytest.fixture
def client(settings):
    return TestClient(create_app(settings, dashboard=FakeDashboard(), background_sync=False))


def test_news_book_in_library_and_reading_it_clears_catchup(client, settings):
    today = news.today_in(settings.timezone)
    write_brief(settings, today - timedelta(2), [item("missed-big", 5), item("missed-small", 2)])
    write_brief(settings, today, [item("now", 3)])
    client.app.state.db.set_device("news_last_read", (today - timedelta(3)).isoformat())

    books = client.get("/api/library", headers=AUTH).json()["books"]
    entry = books[0]
    assert entry["id"] == "news" and entry["kind"] == "news"
    assert entry["catchup_stories"] == 1
    first = client.get("/api/books/news.epub", headers=AUTH)
    assert first.status_code == 200 and first.content[:2] == b"PK"
    assert len(first.content) == entry["size"]

    assert client.post("/api/progress", headers=AUTH,
                       json={"book_id": "news", "percent": 5}).status_code == 200
    after = client.get("/api/library", headers=AUTH).json()["books"][0]
    assert after["catchup_stories"] == 0
    assert after["sha256"] != entry["sha256"]  # reader sees a new version to download


def test_no_news_book_without_briefs(client):
    assert client.get("/api/library", headers=AUTH).json()["books"] == []
    assert client.get("/api/books/news.epub", headers=AUTH).status_code == 404


def test_news_page_and_card(client, settings):
    today = news.today_in(settings.timezone)
    write_brief(settings, today, [item("x", 5, headline="Toyota <reveals> GR", topic="cars",
                                       sources=[{"name": "Bad", "url": "javascript:alert(1)"}])])
    page = client.get("/news").text
    assert "Toyota &lt;reveals&gt; GR" in page
    assert "javascript:" not in page
    assert "JDM &amp; cars" in page
    home = client.get("/").text
    assert "Latest brief:" in home and "1 stories" in home


def test_sync_button_reports_errors(tmp_path):
    s = Settings(data_dir=tmp_path / "d")
    c = TestClient(create_app(s, dashboard=FakeDashboard(), background_sync=False))
    assert "Off." in c.get("/").text
    r = c.post("/news/sync", follow_redirects=False)
    assert "isn%27t%20set%20up" in r.headers["location"]


# ---------------------------------------------------------------- bad briefs and replies

@pytest.mark.parametrize("body", [[], None, "text", {"items": 5}, {"items": {"a": 1}}])
def test_brief_with_the_wrong_shape_is_ignored(client, settings, body):
    today = news.today_in(settings.timezone)
    write_brief(settings, today - timedelta(1), [item("good")])
    (settings.news_dir / f"{today}.json").write_text(json.dumps(body))
    assert client.get("/").status_code == client.get("/news").status_code == 200
    books = client.get("/api/library", headers=AUTH).json()["books"]
    assert books[0]["title"] == f"News · {news.short_day(today - timedelta(1))}"


def test_odd_values_inside_an_item_do_not_break_the_pages(client, settings):
    today = news.today_in(settings.timezone)
    write_brief(settings, today, [item("a", float("inf"), sources=[{"name": 5, "url": 7}]),
                                  item("b", sources=3)])
    assert client.get("/news").status_code == 200
    assert client.get("/api/library", headers=AUTH).json()["books"][0]["id"] == "news"


def test_sync_skips_impossible_dates_and_wrong_shapes(settings):
    today = date.today()
    files = {"2026-13-45.json": "{}", f"{today}.json": "[]",
             f"{today - timedelta(1)}.json": json.dumps({"items": [item("a")]})}
    res = news.sync_from_github(settings, github(files))
    assert res.error is None and res.downloaded == [f"{today - timedelta(1)}.json"]


@pytest.mark.parametrize("reply", [{"text": "<html>"}, {"json": {"message": "hi"}}, {"json": 5}])
def test_sync_reports_a_reply_it_cannot_read(settings, reply):
    transport = httpx.MockTransport(lambda request: httpx.Response(200, **reply))
    assert "couldn't read" in news.sync_from_github(settings, transport).error


def test_news_loop_survives_a_failed_sync(settings, monkeypatch):
    calls = []

    def sync(_settings):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("disk full")
        return news.SyncResult()

    async def run():
        real_sleep = asyncio.sleep
        app = create_app(settings, dashboard=FakeDashboard())
        monkeypatch.setattr("app.main.asyncio.sleep", lambda _seconds: real_sleep(0))
        async with app.router.lifespan_context(app):
            for _ in range(500):
                if len(calls) >= 2:
                    break
                await real_sleep(0.01)

    settings.football_team_id = ""
    monkeypatch.setattr(news, "sync_from_github", sync)
    asyncio.run(run())
    assert len(calls) >= 2
