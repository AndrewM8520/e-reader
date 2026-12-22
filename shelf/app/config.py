"""All settings come from environment variables (set them in the TrueNAS app / compose file)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _float(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name, default))
    except ValueError:
        return default


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


def _image_mode() -> str:
    """"gray" (or "grey") for a greyscale panel; anything else is "bw"."""
    mode = os.environ.get("SHELF_IMAGE_MODE", "bw").strip().lower()
    return "gray" if mode in ("gray", "grey") else "bw"


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("SHELF_DATA_DIR", "/data")))
    # Token the reader sends as "Authorization: Bearer <token>". Empty = API open on the LAN.
    device_token: str = field(default_factory=lambda: os.environ.get("SHELF_DEVICE_TOKEN", ""))
    max_upload_mb: int = field(default_factory=lambda: _int("SHELF_MAX_UPLOAD_MB", 200))
    # Reader screen in portrait. The Good Display 5.76" panel is 920x680 and black-and-white,
    # so images are dithered to 1-bit PNGs ("bw"). Use "gray" for a greyscale panel.
    image_max_w: int = field(default_factory=lambda: _int("SHELF_IMAGE_MAX_W", 680))
    image_max_h: int = field(default_factory=lambda: _int("SHELF_IMAGE_MAX_H", 920))
    image_mode: str = field(default_factory=_image_mode)

    # news brief: daily JSON files written by a scheduled Claude task to a GitHub branch
    news_repo: str = field(default_factory=lambda: os.environ.get("SHELF_NEWS_REPO", ""))
    news_branch: str = field(default_factory=lambda: os.environ.get("SHELF_NEWS_BRANCH", "news"))
    github_token: str = field(default_factory=lambda: os.environ.get("SHELF_GITHUB_TOKEN", ""))
    news_sync_minutes: int = field(default_factory=lambda: _int("SHELF_NEWS_SYNC_MINUTES", 30))
    news_catchup_min_importance: int = field(
        default_factory=lambda: _int("SHELF_NEWS_CATCHUP_MIN_IMPORTANCE", 4))
    news_catchup_max: int = field(default_factory=lambda: _int("SHELF_NEWS_CATCHUP_MAX", 12))

    # football: ESPN team id (Aston Villa = 362) and league for the table. Empty id = off.
    football_team_id: str = field(default_factory=lambda: os.environ.get("SHELF_FOOTBALL_TEAM_ID", "362"))
    football_league: str = field(default_factory=lambda: os.environ.get("SHELF_FOOTBALL_LEAGUE", "eng.1"))
    football_poll_minutes: int = field(default_factory=lambda: _int("SHELF_FOOTBALL_POLL_MINUTES", 60))

    # dashboard
    timezone: str = field(default_factory=lambda: os.environ.get("SHELF_TIMEZONE", "Australia/Sydney"))
    latitude: float = field(default_factory=lambda: _float("SHELF_LATITUDE", -33.87))
    longitude: float = field(default_factory=lambda: _float("SHELF_LONGITUDE", 151.21))
    ical_url: str = field(default_factory=lambda: os.environ.get("SHELF_ICAL_URL", ""))
    truenas_host: str = field(default_factory=lambda: os.environ.get("SHELF_TRUENAS_HOST", ""))
    truenas_api_key: str = field(default_factory=lambda: os.environ.get("SHELF_TRUENAS_API_KEY", ""))
    truenas_verify_tls: bool = field(
        default_factory=lambda: os.environ.get("SHELF_TRUENAS_VERIFY_TLS", "false").lower() == "true")
    dashboard_cache_seconds: int = field(default_factory=lambda: _int("SHELF_DASHBOARD_CACHE_SECONDS", 300))

    @property
    def books_dir(self) -> Path:
        return self.data_dir / "books"

    @property
    def incoming_dir(self) -> Path:
        return self.data_dir / "incoming"

    @property
    def firmware_dir(self) -> Path:
        return self.data_dir / "firmware"

    @property
    def news_dir(self) -> Path:
        return self.data_dir / "news"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "shelf.db"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.books_dir, self.incoming_dir, self.firmware_dir,
                  self.news_dir):
            d.mkdir(parents=True, exist_ok=True)
