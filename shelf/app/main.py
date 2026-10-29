"""Shelf: the NAS side of the e-reader.

Web page (for your phone):  GET /  upload files or links, see the library and progress
Reader API (token):         /api/library, /api/books/{id}.epub, /api/books/{id}/cover.jpg,
                            /api/progress, /api/dashboard, /api/firmware
"""

from __future__ import annotations

import hmac
import logging
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from urllib.parse import quote

from fastapi import BackgroundTasks, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from . import convert, library
from .config import Settings
from .dashboard import Dashboard
from .db import Database, now

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))


class Progress(BaseModel):
    book_id: str
    percent: float = Field(ge=0, le=100)
    position: str | None = Field(default=None, max_length=200)


def create_app(settings: Settings | None = None, dashboard: Dashboard | None = None) -> FastAPI:
    settings = settings or Settings()
    settings.ensure_dirs()
    db = Database(settings.db_path)
    dash = dashboard or Dashboard(settings)
    app = FastAPI(title="Shelf", docs_url=None, redoc_url=None)
    app.state.settings, app.state.db = settings, db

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
        return dt.strftime("%a %-d %b, %-I:%M %p").replace("AM", "am").replace("PM", "pm")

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
        })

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
            size = 0
            with open(dest, "wb") as out:
                while chunk := await f.read(1 << 20):
                    size += len(chunk)
                    if size > limit:
                        break
                    out.write(chunk)
            if size > limit:
                dest.unlink(missing_ok=True)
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
        ready_book(book_id)
        return FileResponse(library.book_dir(settings, book_id) / "book.epub",
                            media_type="application/epub+zip")

    @app.get("/api/books/{book_id}/cover.jpg", dependencies=[Depends(require_token)])
    def api_cover(book_id: str):
        return page_cover(book_id)

    @app.post("/api/progress", dependencies=[Depends(require_token)])
    def api_progress(p: Progress):
        ready_book(p.book_id)
        db.set_progress(p.book_id, p.percent, p.position)
        return {"ok": True}

    @app.get("/api/dashboard", dependencies=[Depends(require_token)])
    async def api_dashboard():
        db.set_device("last_seen", now())
        return await dash.get()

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
