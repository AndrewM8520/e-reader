"""The ingest pipeline: upload -> (convert) -> simplify -> store."""

from __future__ import annotations

import hashlib
import logging
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import BinaryIO

from . import convert, epub
from .config import Settings
from .db import Database

log = logging.getLogger("shelf.library")


def new_id() -> str:
    return uuid.uuid4().hex[:12]


def book_dir(settings: Settings, book_id: str) -> Path:
    return settings.books_dir / book_id


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _finish(settings: Settings, db: Database, book_id: str, source_epub: Path) -> None:
    dest = book_dir(settings, book_id)
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / "book.epub"
    result = epub.simplify_epub(str(source_epub), str(out), settings.image_max_w,
                                settings.image_max_h, settings.image_mode)
    if result.cover_jpeg:
        (dest / "cover.jpg").write_bytes(result.cover_jpeg)
    if result.cover_bw:
        (dest / "cover.png").write_bytes(result.cover_bw)
    db.set_ready(book_id, result.title, result.author, sha256_of(out), out.stat().st_size,
                 bool(result.cover_jpeg))
    log.info("ready: %s (%s) %d chapters, %d images", result.title, book_id,
             result.chapters, result.images)


def save_upload(src: BinaryIO, dest: Path, limit: int) -> bool:
    """Copy an upload to dest. Over the limit: nothing is kept and it returns False."""
    size = 0
    with open(dest, "wb") as out:
        while chunk := src.read(1 << 20):
            size += len(chunk)
            if size > limit:
                break
            out.write(chunk)
    if size > limit:
        dest.unlink(missing_ok=True)
        return False
    return True


def _fail(settings: Settings, db: Database, book_id: str, message: str) -> None:
    db.set_failed(book_id, message)
    shutil.rmtree(book_dir(settings, book_id), ignore_errors=True)  # _finish may have started it


def fail_interrupted(settings: Settings, db: Database) -> None:
    """Run at startup. Conversions run inside this process, so a book that is still pending was cut
    off by a restart and would say "Converting" forever. Its half-done files go too."""
    for book in db.list(status="pending"):
        log.warning("conversion of %s was interrupted by a restart", book["id"])
        _fail(settings, db, book["id"], "Shelf restarted before this finished. Remove it and add it again")
    for path in settings.incoming_dir.iterdir():
        if path.is_dir():
            shutil.rmtree(path, ignore_errors=True)
        else:
            path.unlink(missing_ok=True)


def safe_filename(name: str) -> str:
    """Keep the user's filename (Calibre uses it as the title when a file has none), minus anything risky."""
    name = Path(name).name
    cleaned = "".join(c for c in name if c.isalnum() or c in " ._-()&',").strip(" .")
    return cleaned[:150] or "book"


def ingest_file(settings: Settings, db: Database, book_id: str, upload: Path,
                original_name: str | None = None) -> None:
    """Runs in the background after an upload. Never raises: failures are stored on the book."""
    try:
        with tempfile.TemporaryDirectory(dir=settings.incoming_dir) as work:
            named = Path(work) / safe_filename(original_name or upload.name)
            if named.suffix.lower() != upload.suffix.lower():
                named = named.with_name(named.name + upload.suffix.lower())
            shutil.move(str(upload), named)
            src_epub = convert.to_epub(named, Path(work))
            _finish(settings, db, book_id, src_epub)
    except (convert.ConversionError, epub.EpubError) as exc:
        _fail(settings, db, book_id, str(exc))
    except Exception as exc:  # keep the service alive whatever a book does
        log.exception("ingest failed for %s", book_id)
        _fail(settings, db, book_id, f"Unexpected error: {exc.__class__.__name__}")
    finally:
        upload.unlink(missing_ok=True)


def ingest_url(settings: Settings, db: Database, book_id: str, url: str) -> None:
    try:
        with tempfile.TemporaryDirectory(dir=settings.incoming_dir) as work:
            raw = Path(work) / "article.epub"
            convert.url_to_epub(url, raw)
            _finish(settings, db, book_id, raw)
    except (convert.ConversionError, epub.EpubError) as exc:
        _fail(settings, db, book_id, str(exc))
    except Exception as exc:
        log.exception("url ingest failed for %s", book_id)
        _fail(settings, db, book_id, f"Unexpected error: {exc.__class__.__name__}")


def remove(settings: Settings, db: Database, book_id: str) -> None:
    db.delete(book_id)
    shutil.rmtree(book_dir(settings, book_id), ignore_errors=True)
