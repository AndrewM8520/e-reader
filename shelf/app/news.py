"""Daily news brief + "since you last read" catch-up.

A scheduled Claude task writes one JSON file a day to the `news` branch of the GitHub repo
(briefs/YYYY-MM-DD.json, format in news-brief/FORMAT.md). Shelf pulls those files with a read-only
token, and turns them into a "News" book for the reader:

- read it yesterday or today  -> just the latest brief
- been away a few days        -> first the big stories (importance >= 4) from the days you
                                 missed, de-duplicated, then the latest brief
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

import httpx

from . import epub
from .config import Settings
from .dates import long_day, short_day

log = logging.getLogger("shelf.news")

NEWS_BOOK_ID = "news"
TOPICS = {  # key -> heading, in the order they appear in the brief
    "tech": "Engineering, tech & AI",
    "cars": "JDM & cars",
    "world": "Australia & world",
    "sydney": "Sydney",
    "fight": "UFC & Muay Thai",
    "villa": "Aston Villa news",
}
BRIEF_NAME = re.compile(r"^(\d{4}-\d{2}-\d{2})\.json$")
KEEP_DAYS = 60


@dataclass
class Item:
    key: str
    topic: str
    headline: str
    summary: str
    why: str
    importance: int
    sources: list[dict]
    day: date | None = None


@dataclass
class Composition:
    latest_day: date
    latest: list[Item]
    catchup_since: date | None = None
    catchup: list[Item] = field(default_factory=list)
    missed_days: int = 0
    missed_total: int = 0

    @property
    def title(self) -> str:
        return f"News · {short_day(self.latest_day)}"


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "story"


# ---------------------------------------------------------------- parsing

def parse_brief(raw: dict) -> list[Item]:
    """Validate one day's JSON. Bad items are skipped; ValueError if it isn't a brief at all."""
    if not isinstance(raw, dict) or not isinstance(raw.get("items") or [], list):
        raise ValueError("a brief is an object with a list of items")
    items = []
    for it in raw.get("items") or []:
        if not isinstance(it, dict):
            continue
        headline = str(it.get("headline") or "").strip()
        if not headline:
            continue
        try:
            importance = int(it.get("importance", 3))
        except (TypeError, ValueError, OverflowError):  # Overflow: json.loads accepts Infinity
            importance = 3
        topic = str(it.get("topic") or "world").strip().lower()
        sources = it.get("sources")
        sources = [{k: str(s[k]) for k in ("name", "url") if s.get(k)}
                   for s in (sources if isinstance(sources, list) else [])
                   if isinstance(s, dict) and (s.get("name") or s.get("url"))][:4]
        items.append(Item(
            key=_slug(str(it.get("key") or headline)),
            topic=topic if topic in TOPICS else "world",
            headline=headline[:200],
            summary=str(it.get("summary") or "").strip()[:1200],
            why=str(it.get("why") or "").strip()[:300],
            importance=max(1, min(5, importance)),
            sources=sources,
        ))
    return items


def _brief_day(name: str) -> date | None:
    """The date in a brief's filename; None for any other file, or a date that doesn't exist."""
    m = BRIEF_NAME.match(name)
    try:
        return date.fromisoformat(m.group(1)) if m else None
    except ValueError:
        return None


def load_briefs(news_dir: Path) -> dict[date, list[Item]]:
    briefs: dict[date, list[Item]] = {}
    for path in news_dir.glob("*.json"):
        day = _brief_day(path.name)
        if day is None:
            continue
        try:
            items = parse_brief(json.loads(path.read_text(encoding="utf-8")))
        except ValueError:  # includes invalid JSON
            log.warning("skipping unreadable brief %s", path.name)
            continue
        for it in items:
            it.day = day
        briefs[day] = items
    return briefs


# ---------------------------------------------------------------- composing

def compose(briefs: dict[date, list[Item]], last_read: date | None, today: date,
            min_importance: int = 4, max_catchup: int = 12) -> Composition | None:
    days = sorted(d for d in briefs if d <= today)
    if not days:
        return None
    latest_day = days[-1]
    latest = sorted(briefs[latest_day], key=lambda i: -i.importance)
    comp = Composition(latest_day=latest_day, latest=latest)
    if last_read is None:
        return comp  # first time: no backlog to summarise

    missed = [d for d in days if last_read < d < latest_day]
    if not missed:
        return comp
    latest_keys = {i.key for i in latest}
    best: dict[str, Item] = {}
    total = 0
    for d in missed:
        for it in briefs[d]:
            total += 1
            if it.importance < min_importance or it.key in latest_keys:
                continue
            prev = best.get(it.key)
            # a story that ran several days: keep the newest write-up, at its highest importance
            if prev is None or (it.day or d) >= (prev.day or d):
                merged = Item(**{**it.__dict__})
                if prev is not None:
                    merged.importance = max(prev.importance, it.importance)
                best[it.key] = merged
            else:
                prev.importance = max(prev.importance, it.importance)
    ranked = sorted(best.values(), key=lambda i: (-i.importance, -(i.day or today).toordinal()))
    comp.catchup = ranked[:max_catchup]
    comp.catchup_since = last_read
    comp.missed_days = len(missed)
    comp.missed_total = total
    return comp


def _item_blocks(it: Item, show_day: bool, heading: str = "h2") -> list[tuple[str, str]]:
    meta = []
    if show_day:  # in the catch-up; the latest brief is already grouped under topic headings
        if it.day:
            meta.append(short_day(it.day))
        meta.append(TOPICS.get(it.topic, it.topic))
    if it.importance >= 5:
        meta.append("major story")
    blocks = [(heading, it.headline)]
    if meta:
        blocks.append(("small", " · ".join(meta)))
    blocks.append(("p", it.summary))
    if it.why:
        blocks.append(("em_p", f"Why it matters: {it.why}"))
    names = [s.get("name") or s.get("url") for s in it.sources]
    if names:
        blocks.append(("small", "Sources: " + ", ".join(names)))
    return blocks


def to_chapters(comp: Composition, top_blocks: list[tuple[str, str]] | None = None
                ) -> list[tuple[str, list[tuple[str, str]]]]:
    """top_blocks (e.g. the football result) become the first chapter when given."""
    chapters = []
    if top_blocks:
        chapters.append((top_blocks[0][1], top_blocks))
    if comp.catchup:
        blocks = [("h1", f"Since you last read ({short_day(comp.catchup_since)})"),
                  ("small", f"Only the big stories: {len(comp.catchup)} of {comp.missed_total} "
                            f"from {comp.missed_days} brief{'s' if comp.missed_days != 1 else ''} "
                            f"you missed.")]
        for it in comp.catchup:
            blocks += _item_blocks(it, show_day=True)
        chapters.append(("Since you last read", blocks))
    blocks = [("h1", long_day(comp.latest_day))]
    for key, heading in TOPICS.items():
        items = [i for i in comp.latest if i.topic == key]
        if not items:
            continue
        blocks.append(("h2", heading))
        for it in items:
            blocks += _item_blocks(it, show_day=False, heading="h3")
    chapters.append((short_day(comp.latest_day), blocks))
    return chapters


# ---------------------------------------------------------------- the book

def book_paths(settings: Settings) -> tuple[Path, Path]:
    return settings.news_dir / "brief.epub", settings.news_dir / "brief.key"


def build_book(settings: Settings, last_read: date | None, today: date,
               top_blocks: list[tuple[str, str]] | None = None) -> tuple[Composition, Path] | None:
    """(Re)build the News EPUB only when its inputs changed."""
    briefs = load_briefs(settings.news_dir)
    comp = compose(briefs, last_read, today, settings.news_catchup_min_importance,
                   settings.news_catchup_max)
    if comp is None:
        return None
    path, key_path = book_paths(settings)
    chapters = to_chapters(comp, top_blocks)
    key = hashlib.sha256(json.dumps([comp.title, chapters], default=str).encode()).hexdigest()
    if not path.exists() or not key_path.exists() or key_path.read_text() != key:
        tmp = path.with_suffix(".tmp")
        epub.blocks_to_epub(str(tmp), comp.title, "Daily brief", chapters,
                            identifier=f"shelf-news-{key[:16]}")
        tmp.replace(path)
        key_path.write_text(key)
    return comp, path


# ---------------------------------------------------------------- syncing from GitHub

@dataclass
class SyncResult:
    downloaded: list[str] = field(default_factory=list)
    error: str | None = None


def sync_from_github(settings: Settings, transport: httpx.BaseTransport | None = None) -> SyncResult:
    """Download new or changed briefs from <repo>@<branch>:briefs/. Never raises."""
    result = SyncResult()
    if not settings.news_repo or not settings.github_token:
        result.error = "News isn't set up (SHELF_NEWS_REPO / SHELF_GITHUB_TOKEN)"
        return result
    shas_path = settings.news_dir / "shas.json"
    try:
        shas = json.loads(shas_path.read_text()) if shas_path.exists() else {}
    except json.JSONDecodeError:
        shas = {}
    headers = {"Authorization": f"Bearer {settings.github_token}",
               "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "Shelf"}
    base = f"https://api.github.com/repos/{settings.news_repo}/contents"
    try:
        with httpx.Client(transport=transport, headers=headers, timeout=20) as client:
            resp = client.get(f"{base}/briefs", params={"ref": settings.news_branch})
            if resp.status_code == 404:
                result.error = "No briefs on GitHub yet"
                return result
            resp.raise_for_status()
            cutoff = date.today() - timedelta(days=KEEP_DAYS)
            for entry in resp.json():
                day = _brief_day(entry["name"])
                if day is None or day < cutoff:
                    continue
                if shas.get(entry["name"]) == entry.get("sha"):
                    continue
                raw = client.get(f"{base}/{entry['path']}", params={"ref": settings.news_branch},
                                 headers={"Accept": "application/vnd.github.raw+json"})
                raw.raise_for_status()
                try:
                    parse_brief(json.loads(raw.text))
                except ValueError:
                    log.warning("brief %s isn't a valid brief, skipped", entry["name"])
                    continue
                (settings.news_dir / entry["name"]).write_text(raw.text, encoding="utf-8")
                shas[entry["name"]] = entry.get("sha")
                result.downloaded.append(entry["name"])
    except httpx.HTTPStatusError as exc:
        code = exc.response.status_code
        result.error = ("GitHub rejected the token" if code in (401, 403)
                        else f"GitHub returned HTTP {code}")
    except httpx.HTTPError as exc:
        result.error = f"Couldn't reach GitHub ({exc.__class__.__name__})"
    except (ValueError, KeyError, TypeError):  # not JSON, or not a folder listing
        result.error = "GitHub sent a reply Shelf couldn't read"
    shas_path.write_text(json.dumps(shas, indent=1))
    _prune(settings.news_dir)
    return result


def _prune(news_dir: Path) -> None:
    cutoff = date.today() - timedelta(days=KEEP_DAYS)
    for path in news_dir.glob("*.json"):
        day = _brief_day(path.name)
        if day is not None and day < cutoff:
            path.unlink(missing_ok=True)


def latest_summary(settings: Settings, last_read: date | None, today: date) -> dict | None:
    """Small status for the web page."""
    comp = compose(load_briefs(settings.news_dir), last_read, today,
                   settings.news_catchup_min_importance, settings.news_catchup_max)
    if comp is None:
        return None
    return {"latest": short_day(comp.latest_day), "stories": len(comp.latest),
            "catchup": len(comp.catchup), "missed_days": comp.missed_days}


def today_in(tz_name: str) -> date:
    from zoneinfo import ZoneInfo
    return datetime.now(ZoneInfo(tz_name)).date()
