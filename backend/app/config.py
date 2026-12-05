"""Application settings, read from environment variables with safe defaults.

Variables may also be put in ``backend/.env`` (``KEY=value`` lines). Real
environment variables always win over the file; the file is git-ignored so an
AI API key never ends up in the repository.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
ENV_FILE = BACKEND_DIR / ".env"

APP_NAME = "IWIT - Illegal Web Intelligence Tracker"
APP_VERSION = "0.3.0"

MAX_TEAM_MEMBERS = 4

DEFAULT_CORS_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173")
# Hackathon 303 (Handbook 4.1): DeepSeek Uncensored via Netra Runtime, 30 requests/minute per key.
DEFAULT_AI_BASE_URL = "https://api.netra.sh/v1"
DEFAULT_AI_MODEL = "deepseek/deepseek-v4.1-flash:uncensored"
DEFAULT_AI_RPM = 28  # a little under the 30 RPM limit


@dataclass(frozen=True)
class Settings:
    data_dir: Path = PROJECT_DIR / "data"
    timezone: str = "Asia/Jakarta"
    backup_retention: int = 50
    lock_timeout_seconds: float = 10.0
    cors_origins: tuple[str, ...] = field(default=DEFAULT_CORS_ORIGINS)
    # AI assistant (any OpenAI-compatible chat-completions endpoint, e.g. DeepSeek)
    ai_base_url: str = DEFAULT_AI_BASE_URL
    ai_api_key: str = field(default="", repr=False)
    ai_model: str = DEFAULT_AI_MODEL
    ai_timeout_seconds: float = 60.0
    ai_workers: int = 4
    ai_rpm: int = DEFAULT_AI_RPM
    ai_max_retries: int = 3
    # Passive site check (one request per site, never a scan)
    site_check_timeout_seconds: float = 15.0
    site_check_workers: int = 6

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def locks_dir(self) -> Path:
        return self.data_dir / ".locks"

    @property
    def intel_dir(self) -> Path:
        """Latest site snapshot and AI assessment per candidate (regenerable, not backed up)."""
        return self.data_dir / "intel"

    @property
    def raw_dir(self) -> Path:
        """Raw responses of site checks, by sha256 (the quote test runs against these)."""
        return self.data_dir / "raw"

    @property
    def signals_dir(self) -> Path:
        """Extracted passive signals per candidate (regenerable from data/raw + public lookups)."""
        return self.data_dir / "signals"

    @property
    def tz(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def ai_configured(self) -> bool:
        return bool(self.ai_api_key and self.ai_base_url and self.ai_model)


def load_env_file(path: Path = ENV_FILE) -> dict[str, str]:
    """Parse simple ``KEY=value`` lines (``#`` comments, optional quotes)."""
    values: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8-sig")
    except OSError:
        return values
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip().removeprefix("export ").strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key:
            values[key] = value
    return values


def _env(name: str, default: str, file_values: dict[str, str]) -> str:
    value = os.environ.get(name)
    if value is None:
        value = file_values.get(name)
    return default if value is None or value == "" else value


@lru_cache
def get_settings() -> Settings:
    file_values = load_env_file() if os.environ.get("IWIT_IGNORE_ENV_FILE") != "1" else {}
    cors = _env("IWIT_CORS_ORIGINS", "", file_values)
    return Settings(
        data_dir=Path(_env("IWIT_DATA_DIR", str(PROJECT_DIR / "data"), file_values)).resolve(),
        timezone=_env("IWIT_TIMEZONE", "Asia/Jakarta", file_values),
        backup_retention=int(_env("IWIT_BACKUP_RETENTION", "50", file_values)),
        lock_timeout_seconds=float(_env("IWIT_LOCK_TIMEOUT", "10", file_values)),
        cors_origins=tuple(o.strip() for o in cors.split(",") if o.strip()) if cors else DEFAULT_CORS_ORIGINS,
        ai_base_url=_env("IWIT_AI_BASE_URL", DEFAULT_AI_BASE_URL, file_values).rstrip("/"),
        ai_api_key=_env("IWIT_AI_API_KEY", "", file_values),
        ai_model=_env("IWIT_AI_MODEL", DEFAULT_AI_MODEL, file_values),
        ai_timeout_seconds=float(_env("IWIT_AI_TIMEOUT", "60", file_values)),
        ai_workers=max(1, int(_env("IWIT_AI_WORKERS", "4", file_values))),
        ai_rpm=max(1, int(_env("IWIT_AI_RPM", str(DEFAULT_AI_RPM), file_values))),
        ai_max_retries=max(0, int(_env("IWIT_AI_MAX_RETRIES", "3", file_values))),
        site_check_timeout_seconds=float(_env("IWIT_SITE_CHECK_TIMEOUT", "15", file_values)),
        site_check_workers=max(1, int(_env("IWIT_SITE_CHECK_WORKERS", "6", file_values))),
    )
