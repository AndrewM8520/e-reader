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


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("SHELF_DATA_DIR", "/data")))
    # Token the reader sends as "Authorization: Bearer <token>". Empty = API open on the LAN.
    device_token: str = field(default_factory=lambda: os.environ.get("SHELF_DEVICE_TOKEN", ""))
    max_upload_mb: int = field(default_factory=lambda: _int("SHELF_MAX_UPLOAD_MB", 200))
    image_max_w: int = 540
    image_max_h: int = 960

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
    def db_path(self) -> Path:
        return self.data_dir / "shelf.db"

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.books_dir, self.incoming_dir, self.firmware_dir):
            d.mkdir(parents=True, exist_ok=True)
