import shutil

import pytest
from fastapi.testclient import TestClient

from app import convert
from app.config import Settings
from app.main import create_app
from tests.conftest import make_messy_epub

TOKEN = "test-token"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class FakeDashboard:
    async def get(self):
        return {"time": {"clock": "7:42"}, "weather": None, "errors": []}


@pytest.fixture
def settings(tmp_path):
    return Settings(data_dir=tmp_path / "data", device_token=TOKEN, max_upload_mb=5)


@pytest.fixture
def client(settings):
    return TestClient(create_app(settings, dashboard=FakeDashboard()))


def upload(client, path, name=None):
    with open(path, "rb") as f:
        return client.post("/upload", files=[("files", (name or path.name, f))],
                           follow_redirects=False)


def test_upload_epub_then_reader_sees_it(client, tmp_path):
    make_messy_epub(tmp_path / "book.epub")
    r = upload(client, tmp_path / "book.epub")
    assert r.status_code == 303 and "Added%201%20book" in r.headers["location"]

    lib = client.get("/api/library", headers=AUTH).json()
    assert len(lib["books"]) == 1
    book = lib["books"][0]
    assert book["title"] == "The Test Book"
    assert book["has_cover"] is True
    assert len(book["sha256"]) == 64

    epub = client.get(f"/api/books/{book['id']}.epub", headers=AUTH)
    assert epub.status_code == 200
    assert epub.content[:2] == b"PK"
    assert len(epub.content) == book["size"]
    cover = client.get(f"/api/books/{book['id']}/cover.png", headers=AUTH)
    assert cover.headers["content-type"] == "image/png"
    assert client.get(f"/covers/{book['id']}.jpg").headers["content-type"] == "image/jpeg"


def test_api_needs_token(client):
    assert client.get("/api/library").status_code == 401
    assert client.get("/api/library", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/dashboard").status_code == 401


def test_open_api_when_no_token(tmp_path):
    c = TestClient(create_app(Settings(data_dir=tmp_path / "d"), dashboard=FakeDashboard()))
    assert c.get("/api/library").status_code == 200
    assert "No device token set" in c.get("/").text


def test_progress_round_trip_and_shows_on_page(client, tmp_path):
    make_messy_epub(tmp_path / "book.epub")
    upload(client, tmp_path / "book.epub")
    book_id = client.get("/api/library", headers=AUTH).json()["books"][0]["id"]
    r = client.post("/api/progress", headers=AUTH,
                    json={"book_id": book_id, "percent": 42.4, "position": "ch1:p12"})
    assert r.status_code == 200
    book = client.get("/api/library", headers=AUTH).json()["books"][0]
    assert book["progress"]["percent"] == 42.4
    assert book["progress"]["position"] == "ch1:p12"
    assert "42% read" in client.get("/").text


def test_progress_validation(client):
    assert client.post("/api/progress", headers=AUTH,
                       json={"book_id": "nope", "percent": 10}).status_code == 404
    assert client.post("/api/progress", headers=AUTH,
                       json={"book_id": "x", "percent": 150}).status_code == 422


def test_unsupported_file_is_skipped(client, tmp_path):
    bad = tmp_path / "virus.exe"
    bad.write_bytes(b"MZ")
    r = upload(client, bad)
    assert "Skipped" in r.headers["location"]
    assert client.get("/api/library", headers=AUTH).json()["books"] == []


def test_upload_size_limit(client, tmp_path):
    big = tmp_path / "big.txt"
    big.write_bytes(b"a" * (6 * 1024 * 1024))
    r = upload(client, big)
    assert "over%205%20MB" in r.headers["location"]


def test_broken_epub_is_marked_failed_not_crash(client, tmp_path):
    bad = tmp_path / "broken.epub"
    bad.write_bytes(b"not a zip at all")
    upload(client, bad)
    page = client.get("/").text
    assert "Not a valid EPUB" in page
    assert client.get("/api/library", headers=AUTH).json()["books"] == []


def test_non_epub_goes_through_calibre(client, tmp_path, monkeypatch):
    fixture = make_messy_epub(tmp_path / "fixture.epub")
    calls = []

    def fake_calibre(src, dst, timeout=900):
        calls.append(src.suffix)
        shutil.copy(fixture, dst)

    monkeypatch.setattr(convert, "run_calibre", fake_calibre)
    mobi = tmp_path / "book.mobi"
    mobi.write_bytes(b"fake mobi")
    upload(client, mobi)
    assert calls == [".mobi"]
    assert client.get("/api/library", headers=AUTH).json()["books"][0]["title"] == "The Test Book"


def test_calibre_sees_the_original_filename(client, tmp_path, monkeypatch):
    # Calibre titles metadata-less files (TXT, HTML) after the filename, so it must not be our ID
    fixture = make_messy_epub(tmp_path / "fixture.epub")
    seen = []

    def fake_calibre(src, dst, timeout=900):
        seen.append(src.name)
        shutil.copy(fixture, dst)

    monkeypatch.setattr(convert, "run_calibre", fake_calibre)
    notes = tmp_path / "My Holiday Notes.txt"
    notes.write_text("hello")
    upload(client, notes)
    assert seen == ["My Holiday Notes.txt"]


def test_safe_filename():
    from app.library import safe_filename
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("Dune; rm -rf.epub") == "Dune rm -rf.epub"
    assert safe_filename("...") == "book"


def test_drm_error_message_is_friendly(client, tmp_path, monkeypatch):
    def drm(src, dst, timeout=900):
        raise convert.ConversionError("This book is DRM-protected, so it can't be converted")

    monkeypatch.setattr(convert, "run_calibre", drm)
    f = tmp_path / "store.azw3"
    f.write_bytes(b"x")
    upload(client, f)
    assert "DRM-protected" in client.get("/").text


def test_delete_removes_files(client, settings, tmp_path):
    make_messy_epub(tmp_path / "book.epub")
    upload(client, tmp_path / "book.epub")
    book_id = client.get("/api/library", headers=AUTH).json()["books"][0]["id"]
    assert (settings.books_dir / book_id).exists()
    client.post(f"/books/{book_id}/delete", follow_redirects=False)
    assert not (settings.books_dir / book_id).exists()
    assert client.get(f"/api/books/{book_id}.epub", headers=AUTH).status_code == 404


def test_upload_leaves_no_temp_files(client, settings, tmp_path):
    make_messy_epub(tmp_path / "book.epub")
    upload(client, tmp_path / "book.epub")
    assert list(settings.incoming_dir.iterdir()) == []


def test_filename_cannot_escape_incoming_dir(client, settings, tmp_path):
    make_messy_epub(tmp_path / "book.epub")
    upload(client, tmp_path / "book.epub", name="../../escape.epub")
    assert not (settings.data_dir.parent / "escape.epub").exists()
    assert len(client.get("/api/library", headers=AUTH).json()["books"]) == 1


def test_bad_url_rejected(client):
    r = client.post("/add-url", data={"url": "file:///etc/passwd"}, follow_redirects=False)
    assert "must%20start%20with" in r.headers["location"]


def test_url_article_becomes_book(client, monkeypatch):
    article = "<html><head><title>Long Read</title></head><body><article>" + \
        "".join(f"<p>Paragraph {i} " + "words " * 40 + "</p>" for i in range(8)) + \
        "</article></body></html>"
    monkeypatch.setattr(convert, "_fetch", lambda url: article)
    client.post("/add-url", data={"url": "https://example.com/story"})
    books = client.get("/api/library", headers=AUTH).json()["books"]
    assert len(books) == 1
    assert books[0]["title"] == "Long Read"


def test_url_article_uses_site_name_as_author(monkeypatch, tmp_path):
    from app import epub
    page = ('<html><head><title>Electronic paper</title>'
            '<meta property="og:site_name" content="Wikipedia">'
            '<meta property="og:title" content="Electronic paper"></head><body><article>'
            + "".join(f"<p>Para {i} " + "ink " * 50 + "</p>" for i in range(6))
            + '</article><footer><div class="author">Authority control databases</div></footer>'
            '</body></html>')
    monkeypatch.setattr(convert, "_fetch", lambda url: page)
    out = tmp_path / "a.epub"
    convert.url_to_epub("https://en.wikipedia.org/wiki/Electronic_paper", out)
    res = epub.simplify_epub(str(out), str(tmp_path / "b.epub"))
    assert res.author == "Wikipedia"


def test_url_refused_gives_clear_message(monkeypatch, tmp_path):
    import httpx

    def refuse(url):
        req = httpx.Request("GET", url)
        raise httpx.HTTPStatusError("no", request=req, response=httpx.Response(403, request=req))

    monkeypatch.setattr(convert, "_fetch", refuse)
    with pytest.raises(convert.ConversionError, match="refused the request \\(HTTP 403\\)"):
        convert.url_to_epub("https://example.com/x", tmp_path / "a.epub")


def test_dashboard_endpoint(client):
    assert client.get("/api/dashboard", headers=AUTH).json()["time"]["clock"] == "7:42"
    assert "Reader last checked in" in client.get("/").text


def test_firmware_absent_then_present(client, settings):
    assert client.get("/api/firmware", headers=AUTH).status_code == 404
    (settings.firmware_dir / "firmware.bin").write_bytes(b"\xe9" * 100)
    (settings.firmware_dir / "version.txt").write_text("0.1.0\n")
    meta = client.get("/api/firmware", headers=AUTH).json()
    assert meta["version"] == "0.1.0" and meta["size"] == 100
    assert client.get(meta["url"], headers=AUTH).content == b"\xe9" * 100


def test_failed_url_import_leaves_no_book_folder(client, settings, monkeypatch):
    # url_to_epub succeeds but writes something the simplifier rejects, after the book's
    # folder has been created
    monkeypatch.setattr(convert, "url_to_epub", lambda url, dst: dst.write_bytes(b"not a zip"))
    client.post("/add-url", data={"url": "https://example.com/story"})
    book = client.app.state.db.list()[0]
    assert book["status"] == "failed"
    assert not (settings.books_dir / book["id"]).exists()


def test_upload_limit_is_inclusive_and_leaves_nothing_behind(client, settings, tmp_path, monkeypatch):
    monkeypatch.setattr(convert, "run_calibre", lambda src, dst, timeout=900: None)
    limit = settings.max_upload_mb * 1024 * 1024
    exact, over = tmp_path / "exact.txt", tmp_path / "over.txt"
    exact.write_bytes(b"a" * limit)
    over.write_bytes(b"a" * (limit + 1))
    assert "Added%201%20book" in upload(client, exact).headers["location"]
    assert "over%205%20MB" in upload(client, over).headers["location"]
    assert list(settings.incoming_dir.iterdir()) == []


def test_restart_fails_interrupted_conversions(settings, tmp_path):
    first = TestClient(create_app(settings, dashboard=FakeDashboard()))
    make_messy_epub(tmp_path / "book.epub")
    upload(first, tmp_path / "book.epub")
    db = first.app.state.db
    db.add_pending("abc", "big.mobi")
    (settings.incoming_dir / "abc.mobi").write_bytes(b"x")
    (settings.incoming_dir / "tmpwork").mkdir()

    page = TestClient(create_app(settings, dashboard=FakeDashboard())).get("/").text
    assert db.get("abc")["status"] == "failed" and "restarted" in db.get("abc")["error"]
    assert "Converting" not in page and 'http-equiv="refresh"' not in page
    assert [b["title"] for b in db.list(status="ready")] == ["The Test Book"]  # finished books stay
    assert list(settings.incoming_dir.iterdir()) == []


@pytest.mark.parametrize("value, mode", [("grey", "gray"), ("GRAY", "gray"), ("colour", "bw"), ("", "bw")])
def test_image_mode_setting_is_always_a_real_mode(monkeypatch, value, mode):
    monkeypatch.setenv("SHELF_IMAGE_MODE", value)
    assert Settings().image_mode == mode
