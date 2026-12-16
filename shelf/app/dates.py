"""Day and time labels for the reader and the web page: "Mon 2 Nov", "Monday 2 November", "1:05".

Built from the date's fields rather than strftime's "%-d" / "%-I", which only glibc understands:
they work in the Docker image but raise ValueError on Windows, where the tests also run.
"""

from __future__ import annotations

from datetime import date, datetime


def short_day(d: date) -> str:
    return f"{d:%a} {d.day} {d:%b}"


def long_day(d: date) -> str:
    return f"{d:%A} {d.day} {d:%B}"


def clock(t: datetime) -> str:
    """12-hour clock with no leading zero and no am/pm, as the dashboard draws it."""
    return f"{t.hour % 12 or 12}:{t:%M}"
