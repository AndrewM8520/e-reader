"""Shelf: the NAS side of the e-reader.

Web page (for your phone):  GET /  upload files or links, see the library and progress
                            GET /news  today's brief (and catch-up) in the browser
Reader API (token):         /api/library, /api/books/{id}.epub, /api/books/{id}/cover.png,
                            /api/progress, /api/dashboard, /api/firmware
The news brief is a book with the id "news" in /api/library.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import logging
from datetime import date, datetime
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from . import convert, football, library, news
from .config import Settings
from .dashboard import Dashboard
from .dates import clock, long_day, short_day
from .db import Database, now

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
# httpx logs every URL it fetches at INFO, and the calendar's address is itself the secret
logging.getLogger("httpx").setLevel(logging.WARNING)
TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


class Progress(BaseModel):
    book_id: str
    percent: float = Field(ge=0, le=100)
    position: str | None = Field(default=None, max_length=200)


def create_app(settings: Settings | None = None, dashboard: Dashboard | None = None,
               background_sync: bool = True) -> FastAPI:
    settings = settings or Settings()
    settings.ensure_dirs()
    db = Database(settings.db_path)
    library.fail_interrupted(settings, db)
    dash = dashboard or Dashboard(settings)

    def run_news_sync() -> news.SyncResult:
        result = news.sync_from_github(settings)
        db.set_device("news_last_sync", now())
        db.set_device("news_sync_error", result.error or "")
        if result.downloaded:
            logging.getLogger("shelf.news").info("downloaded %s", ", ".join(result.downloaded))
        return result

    async def news_loop():
        while True:
            try:
                await run_in_threadpool(run_news_sync)
            except Exception:  # one bad sync mustn't stop the ones after it
                logging.getLogger("shelf.news").exception("news sync failed")
            await asyncio.sleep(max(5, settings.news_sync_minutes) * 60)

    async def football_loop():
        while True:
            try:
                state = await run_in_threadpool(football.refresh, settings)
            except Exception:  # never let a bad response kill the loop
                logging.getLogger("shelf.football").exception("football refresh failed")
                state = football.load_state(settings) or {}
            delay = football.next_check_in(datetime.now(ZoneInfo("UTC")),
                                           state.get("next_kickoff"),
                                           settings.football_poll_minutes)
            await asyncio.sleep(delay)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        tasks = []
        if background_sync and settings.news_repo and settings.github_token:
            tasks.append(asyncio.create_task(news_loop()))
        if background_sync and settings.football_team_id:
            tasks.append(asyncio.create_task(football_loop()))
        yield
        for task in tasks:
            task.cancel()

    app = FastAPI(title="Shelf", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.settings, app.state.db = settings, db

    def news_last_read() -> date | None:
        value = db.get_device("news_last_read")
        return date.fromisoformat(value) if value else None

    def football_state() -> dict | None:
        return football.load_state(settings) if settings.football_team_id else None

    def news_book():
        """(composition, path) for the News book, or None when there are no briefs yet."""
        return news.build_book(settings, news_last_read(), news.today_in(settings.timezone),
                               football.news_blocks(football_state()))

    def require_token(request: Request) -> None:
        if not settings.device_token:
            return
        header = request.headers.get("authorization", "")
        supplied = header[7:] if header.lower().startswith("bearer ") else ""
        if not hmac.compare_digest(supplied.encode(), settings.device_token.encode()):
            raise HTTPException(status_code=401, detail="Bad or missing token")

    def ready_book(book_id: str) -> dict:
        book = db.get(book_id)
        if not book or book["status"] != "ready":
            raise HTTPException(status_code=404, detail="No such book")
        return book

    def back(msg: str) -> RedirectResponse:
        return RedirectResponse(f"/?msg={quote(msg)}", status_code=303)

    # ------------------------------------------------------------ web page

    def local_time(iso: str | None) -> str | None:
        if not iso:
            return None
        dt = datetime.fromisoformat(iso).astimezone(ZoneInfo(settings.timezone))
        return f"{short_day(dt)}, {clock(dt)} {'am' if dt.hour < 12 else 'pm'}"

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, msg: str = ""):
        books = db.list()
        return TEMPLATES.TemplateResponse(request, "index.html", {
            "books": books,
            "msg": msg,
            "pending": any(b["status"] == "pending" for b in books),
            "accepted": ", ".join(sorted(convert.ACCEPTED)),
            "token_set": bool(settings.device_token),
            "last_seen": local_time(db.get_device("last_seen")),
            "max_mb": settings.max_upload_mb,
            "news_enabled": bool(settings.news_repo and settings.github_token),
            "news": news.latest_summary(settings, news_last_read(),
                                        news.today_in(settings.timezone)),
            "news_error": db.get_device("news_sync_error"),
            "news_synced": local_time(db.get_device("news_last_sync")),
            "football": football.for_dashboard(football_state()),
        })

    @app.get("/news", response_class=HTMLResponse)
    def news_page(request: Request):
        built = news_book()
        return TEMPLATES.TemplateResponse(request, "news.html", {
            "comp": built[0] if built else None,
            "topics": news.TOPICS,
            "short_day": short_day,
            "long_day": long_day,
            "football": football.for_dashboard(football_state()),
            "scorers": ((football_state() or {}).get("last") or {}).get("scorers"),
        })

    @app.post("/news/sync")
    async def news_sync():
        result = await run_in_threadpool(run_news_sync)
        if result.error:
            return back(f"News sync: {result.error}")
        n = len(result.downloaded)
        return back(f"News sync: {n} new brief{'s' if n != 1 else ''}" if n else
                    "News sync: already up to date")

    @app.post("/upload")
    async def upload(background: BackgroundTasks, files: list[UploadFile] = File(...)):
        added, rejected = 0, []
        limit = settings.max_upload_mb * 1024 * 1024
        for f in files:
            name = Path(f.filename or "upload").name
            ext = Path(name).suffix.lower()
            if ext not in convert.ACCEPTED:
                rejected.append(name)
                continue
            book_id = library.new_id()
            dest = settings.incoming_dir / f"{book_id}{ext}"
            # blocking file I/O, so it runs in a worker thread; on the event loop every 1 MB write
            # would pause all other requests, the reader's included
            if not await run_in_threadpool(library.save_upload, f.file, dest, limit):
                rejected.append(f"{name} (over {settings.max_upload_mb} MB)")
                continue
            db.add_pending(book_id, name)
            background.add_task(library.ingest_file, settings, db, book_id, dest, name)
            added += 1
        parts = []
        if added:
            parts.append(f"Added {added} book{'s' if added != 1 else ''}, converting now")
        if rejected:
            parts.append("Skipped: " + ", ".join(rejected))
        return back(". ".join(parts) or "Nothing uploaded")

    @app.post("/add-url")
    def add_url(background: BackgroundTasks, url: str = Form(...)):
        url = url.strip()
        if not url.startswith(("http://", "https://")):
            return back("Links must start with http:// or https://")
        book_id = library.new_id()
        db.add_pending(book_id, url[:300])
        background.add_task(library.ingest_url, settings, db, book_id, url)
        return back("Fetching the page, it'll appear in a moment")

    @app.post("/books/{book_id}/delete")
    def delete(book_id: str):
        book = db.get(book_id)
        if not book:
            return back("That book was already gone")
        library.remove(settings, db, book_id)
        return back(f"Removed {book['title'] or book['source_name']}")

    @app.get("/covers/{book_id}.jpg")
    def page_cover(book_id: str):
        ready_book(book_id)
        path = library.book_dir(settings, book_id) / "cover.jpg"
        if not path.exists():
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type="image/jpeg")

    @app.get("/download/{book_id}.epub")
    def page_download(book_id: str):
        book = ready_book(book_id)
        return FileResponse(library.book_dir(settings, book_id) / "book.epub",
                            media_type="application/epub+zip",
                            filename=f"{(book['title'] or book_id)[:80]}.epub")

    @app.get("/healthz")
    def healthz():
        return {"ok": True}

    # ------------------------------------------------------------ reader API

    @app.get("/api/library", dependencies=[Depends(require_token)])
    def api_library():
        db.set_device("last_seen", now())
        books = []
        built = news_book()
        if built:
            comp, path = built
            books.append({
                "id": news.NEWS_BOOK_ID, "kind": "news", "title": comp.title,
                "author": "Daily brief", "size": path.stat().st_size,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "updated_at": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(),
                "has_cover": False, "progress": None,
                "catchup_stories": len(comp.catchup),
            })
        for b in db.list(status="ready"):
            books.append({
                "id": b["id"], "title": b["title"], "author": b["author"],
                "size": b["size"], "sha256": b["sha256"], "updated_at": b["updated_at"],
                "has_cover": bool(b["has_cover"]),
                "progress": ({"percent": b["percent"], "position": b["position"],
                              "updated_at": b["progress_at"]}
                             if b["percent"] is not None else None),
            })
        return {"generated_at": now(), "books": books}

    @app.get("/api/books/{book_id}.epub", dependencies=[Depends(require_token)])
    def api_book(book_id: str):
        if book_id == news.NEWS_BOOK_ID:
            built = news_book()
            if not built:
                raise HTTPException(status_code=404, detail="No news yet")
            return FileResponse(built[1], media_type="application/epub+zip")
        ready_book(book_id)
        return FileResponse(library.book_dir(settings, book_id) / "book.epub",
                            media_type="application/epub+zip")

    @app.get("/api/books/{book_id}/cover.png", dependencies=[Depends(require_token)])
    def api_cover(book_id: str):
        """120x180 1-bit dithered cover for the reader's library screen."""
        ready_book(book_id)
        path = library.book_dir(settings, book_id) / "cover.png"
        if not path.exists():
            raise HTTPException(status_code=404)
        return FileResponse(path, media_type="image/png")

    @app.post("/api/progress", dependencies=[Depends(require_token)])
    def api_progress(p: Progress):
        if p.book_id == news.NEWS_BOOK_ID:
            # opening the brief counts as reading it; the next build drops the catch-up
            db.set_device("news_last_read", news.today_in(settings.timezone).isoformat())
            return {"ok": True}
        ready_book(p.book_id)
        db.set_progress(p.book_id, p.percent, p.position)
        return {"ok": True}

    @app.get("/api/dashboard", dependencies=[Depends(require_token)])
    async def api_dashboard():
        db.set_device("last_seen", now())
        result = dict(await dash.get())
        result["football"] = football.for_dashboard(football_state())
        return result

    @app.get("/api/firmware", dependencies=[Depends(require_token)])
    def api_firmware():
        """Firmware updates: drop firmware.bin + version.txt into <data>/firmware/."""
        fw = settings.firmware_dir / "firmware.bin"
        ver = settings.firmware_dir / "version.txt"
        if not fw.exists() or not ver.exists():
            return JSONResponse({"version": None}, status_code=404)
        return {"version": ver.read_text().strip(), "size": fw.stat().st_size,
                "sha256": library.sha256_of(fw), "url": "/api/firmware/firmware.bin"}

    @app.get("/api/firmware/firmware.bin", dependencies=[Depends(require_token)])
    def api_firmware_bin():
        fw = settings.firmware_dir / "firmware.bin"
        if not fw.exists():
            raise HTTPException(status_code=404)
        return FileResponse(fw, media_type="application/octet-stream")

    return app
# Run with: uvicorn app.main:create_app --factory --host 0.0.0.0 --port 8420
