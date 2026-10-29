"""SQLite storage for the library and reading progress."""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS books (
    id          TEXT PRIMARY KEY,
    source_name TEXT NOT NULL,
    title       TEXT,
    author      TEXT,
    status      TEXT NOT NULL,          -- pending | ready | failed
    error       TEXT,
    sha256      TEXT,
    size        INTEGER,
    has_cover   INTEGER NOT NULL DEFAULT 0,
    added_at    TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS progress (
    book_id    TEXT PRIMARY KEY REFERENCES books(id) ON DELETE CASCADE,
    percent    REAL NOT NULL,
    position   TEXT,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS device (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


class Database:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        with self._conn() as c:
            c.executescript(SCHEMA)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    def _write(self, sql: str, args: tuple = ()) -> None:
        with self._lock, self._conn() as c:
            c.execute(sql, args)

    # books
    def add_pending(self, book_id: str, source_name: str) -> None:
        t = now()
        self._write("INSERT INTO books (id, source_name, status, added_at, updated_at) "
                    "VALUES (?, ?, 'pending', ?, ?)", (book_id, source_name, t, t))

    def set_ready(self, book_id: str, title: str, author: str, sha256: str, size: int,
                  has_cover: bool) -> None:
        self._write("UPDATE books SET status='ready', error=NULL, title=?, author=?, sha256=?, "
                    "size=?, has_cover=?, updated_at=? WHERE id=?",
                    (title, author, sha256, size, int(has_cover), now(), book_id))

    def set_failed(self, book_id: str, error: str) -> None:
        self._write("UPDATE books SET status='failed', error=?, updated_at=? WHERE id=?",
                    (error[:500], now(), book_id))

    def get(self, book_id: str) -> dict | None:
        with self._conn() as c:
            row = c.execute(
                "SELECT b.*, p.percent, p.position, p.updated_at AS progress_at FROM books b "
                "LEFT JOIN progress p ON p.book_id = b.id WHERE b.id=?", (book_id,)).fetchone()
        return dict(row) if row else None

    def list(self, status: str | None = None) -> list[dict]:
        sql = ("SELECT b.*, p.percent, p.position, p.updated_at AS progress_at FROM books b "
               "LEFT JOIN progress p ON p.book_id = b.id")
        args: tuple = ()
        if status:
            sql += " WHERE b.status=?"
            args = (status,)
        sql += " ORDER BY COALESCE(p.updated_at, b.added_at) DESC"
        with self._conn() as c:
            return [dict(r) for r in c.execute(sql, args).fetchall()]

    def delete(self, book_id: str) -> None:
        self._write("DELETE FROM books WHERE id=?", (book_id,))

    # progress
    def set_progress(self, book_id: str, percent: float, position: str | None) -> None:
        self._write("INSERT INTO progress (book_id, percent, position, updated_at) VALUES (?,?,?,?) "
                    "ON CONFLICT(book_id) DO UPDATE SET percent=excluded.percent, "
                    "position=excluded.position, updated_at=excluded.updated_at",
                    (book_id, percent, position, now()))

    # device bookkeeping (last time the reader checked in)
    def set_device(self, key: str, value: str) -> None:
        self._write("INSERT INTO device (key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))

    def get_device(self, key: str) -> str | None:
        with self._conn() as c:
            row = c.execute("SELECT value FROM device WHERE key=?", (key,)).fetchone()
        return row["value"] if row else None
