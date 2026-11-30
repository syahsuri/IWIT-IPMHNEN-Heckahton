"""Base model for records persisted as CSV rows."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated, Any

from pydantic import AfterValidator, BaseModel, ConfigDict, model_validator

from app.config import get_settings


def now() -> datetime:
    """Current time, timezone-aware, in the configured local timezone."""
    return datetime.now(timezone.utc).astimezone(get_settings().tz)


def _ensure_aware(value: datetime) -> datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=get_settings().tz)
    return value


def _check_public_url(value: str) -> str:
    if value and not value.lower().startswith(("http://", "https://")):
        raise ValueError("must be an http:// or https:// URL")
    if value and any(ch.isspace() for ch in value):
        raise ValueError("must not contain whitespace")
    return value


Timestamp = Annotated[datetime, AfterValidator(_ensure_aware)]
"""A datetime that is always timezone-aware (naive input = configured timezone)."""

PublicURL = Annotated[str, AfterValidator(_check_public_url)]
"""A reference URL to a public source (evidence page, advisory, news article)."""


class CSVModel(BaseModel):
    """A record stored as one CSV row.

    * Every value is serialized to a string (``None`` -> ``""``).
    * Blank cells for non-text fields fall back to the field default (or ``None``).
    * Unknown keys are ignored, so extra CSV columns never break validation.
    """

    model_config = ConfigDict(str_strip_whitespace=True, extra="ignore")

    id: str = ""

    @model_validator(mode="before")
    @classmethod
    def _blank_cells(cls, data: Any) -> Any:
        if not isinstance(data, dict):
            return data
        cleaned = dict(data)
        for name, field in cls.model_fields.items():
            value = cleaned.get(name)
            if isinstance(value, str) and value.strip() == "" and field.annotation is not str:
                if field.is_required():
                    cleaned[name] = None
                else:
                    cleaned.pop(name)
        return cleaned

    @classmethod
    def csv_columns(cls) -> list[str]:
        return list(cls.model_fields)

    def to_row(self) -> dict[str, str]:
        dumped = self.model_dump(mode="json")
        return {name: _cell(dumped[name]) for name in self.csv_columns()}


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)
