"""Turn whatever was uploaded into an EPUB the simplifier can work on."""

from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import httpx

from . import epub

# Calibre's ebook-convert handles these (DRM-free only)
CALIBRE_INPUTS = {".mobi", ".azw", ".azw3", ".azw4", ".prc", ".pdb", ".fb2", ".lit", ".docx",
                  ".odt", ".rtf", ".txt", ".html", ".htm", ".pdf", ".cbz", ".txtz", ".htmlz"}
ACCEPTED = CALIBRE_INPUTS | {".epub"}

USER_AGENT = "Mozilla/5.0 (Shelf e-reader service; home use)"


class ConversionError(Exception):
    pass


def run_calibre(src: Path, dst: Path, timeout: int = 900) -> None:
    """Run Calibre's ebook-convert. Kept as its own function so tests can stub it."""
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen")
    try:
        proc = subprocess.run(["ebook-convert", str(src), str(dst)], capture_output=True,
                              text=True, timeout=timeout, env=env)
    except FileNotFoundError as exc:
        raise ConversionError("Calibre (ebook-convert) isn't installed in this container") from exc
    except subprocess.TimeoutExpired as exc:
        raise ConversionError("Conversion took too long and was stopped") from exc
    if proc.returncode != 0 or not dst.exists():
        log = (proc.stderr or "") + (proc.stdout or "")
        if "DRM" in log:
            raise ConversionError("This book is DRM-protected, so it can't be converted")
        tail = log.strip().splitlines()[-3:]
        raise ConversionError("Calibre couldn't convert it: " + " | ".join(tail))


def to_epub(src: Path, work_dir: Path) -> Path:
    """Return a path to an EPUB version of src (src itself if it's already an EPUB)."""
    ext = src.suffix.lower()
    if ext == ".epub":
        return src
    if ext not in CALIBRE_INPUTS:
        raise ConversionError(f"Can't read {ext or 'that'} files")
    out = work_dir / (src.stem + ".converted.epub")
    run_calibre(src, out)
    return out


def _fetch(url: str) -> str:
    with httpx.Client(follow_redirects=True, timeout=30,
                      headers={"User-Agent": USER_AGENT}) as client:
        resp = client.get(url)
        resp.raise_for_status()
        return resp.text


def url_to_epub(url: str, dst: Path) -> None:
    """Fetch a web page, pull out the main text, and package it as a one-chapter EPUB."""
    import trafilatura

    if not re.match(r"^https?://", url):
        raise ConversionError("Links must start with http:// or https://")
    try:
        page = _fetch(url)
    except httpx.HTTPStatusError as exc:
        raise ConversionError(
            f"The site refused the request (HTTP {exc.response.status_code})") from exc
    except httpx.HTTPError as exc:
        raise ConversionError(f"Couldn't fetch the page ({exc.__class__.__name__})") from exc
    text = trafilatura.extract(page, include_comments=False, include_tables=False,
                               favor_recall=True)
    if not text or len(text) < 200:
        raise ConversionError("Couldn't find the main text on that page")
    meta = trafilatura.extract_metadata(page)
    title = (meta.title if meta and meta.title else url)[:200]
    # The site name is more reliable than the guessed author (Wikipedia's "author" comes back as
    # footer text), and it's what you'd want to see in the library anyway.
    from urllib.parse import urlparse
    author = ((meta.sitename if meta else None) or (meta.author if meta else None)
              or urlparse(url).hostname or "Web")[:80]
    paragraphs = [p for p in text.split("\n") if p.strip()]
    epub.text_to_epub(str(dst), title, author, paragraphs)
