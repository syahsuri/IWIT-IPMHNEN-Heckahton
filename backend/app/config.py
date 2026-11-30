"""Application settings, read from environment variables with safe defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent

APP_NAME = "IWIT - Illegal Web Intelligence Tracker"
APP_VERSION = "0.1.0"

MAX_TEAM_MEMBERS = 4

DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")


@dataclass(frozen=True)
class Settings:
    data_dir: Path = PROJECT_DIR / "data"
    timezone: str = "Asia/Jakarta"
    backup_retention: int = 50
    lock_timeout_seconds: float = 10.0
    cors_origins: tuple[str, ...] = field(default=DEFAULT_CORS_ORIGINS)

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def locks_dir(self) -> Path:
        return self.data_dir / ".locks"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)


@lru_cache
def get_settings() -> Settings:
    cors = os.environ.get("IWIT_CORS_ORIGINS")
    return Settings(
        data_dir=Path(os.environ.get("IWIT_DATA_DIR", PROJECT_DIR / "data")).resolve(),
        timezone=os.environ.get("IWIT_TIMEZONE", "Asia/Jakarta"),
        backup_retention=int(os.environ.get("IWIT_BACKUP_RETENTION", "50")),
        lock_timeout_seconds=float(os.environ.get("IWIT_LOCK_TIMEOUT", "10")),
        cors_origins=tuple(o.strip() for o in cors.split(",") if o.strip()) if cors else DEFAULT_CORS_ORIGINS,
    )
