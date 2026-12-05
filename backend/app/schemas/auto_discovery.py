from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from app.models.enums import AIVerdict, InternalStatus, SiteStatus, SubmissionStatus
from app.schemas.common import InputModel


class CrtshJobRequest(InputModel):
    keywords: list[str] = Field(min_length=1, max_length=30)
    days: int = Field(default=30, ge=1, le=365)
    max_per_keyword: int = Field(default=100, ge=1, le=500)
    category: str = Field(default="Judi Online", max_length=100)
    assess: bool = Field(default=True, description="AI-assess new candidates (when the AI is configured).")

    @field_validator("keywords")
    @classmethod
    def _clean(cls, values: list[str]) -> list[str]:
        cleaned = list(dict.fromkeys(v.strip().lower() for v in values if v.strip()))
        bad = [v for v in cleaned if not re.fullmatch(r"[a-z0-9\-]{4,40}", v)]
        if bad:
            raise ValueError(f"Keywords must be 4-40 letters, digits or hyphens: {', '.join(bad)}")
        if not cleaned:
            raise ValueError("Give at least one keyword.")
        return cleaned


class SnowballJobRequest(InputModel):
    seed_ids: list[str] = Field(default=[], max_length=100, description="Empty: use the suggested seeds.")
    depth: int = Field(default=2, ge=1, le=3)
    max_domains: int = Field(default=100, ge=1, le=500)
    max_seeds: int = Field(default=30, ge=1, le=100)
    assess: bool = True


class JobProgressOut(BaseModel):
    found: int
    added: int
    skipped: int
    checked: int
    reachable: int
    assessed: int
    likely_illegal: int
    errors: int
    rejected: int = 0


class RejectedHostOut(BaseModel):
    host: str
    reason: str
    source: str


class KeywordHintsOut(BaseModel):
    defaults: list[str]
    generic: list[str]


class JobOut(BaseModel):
    id: str
    kind: Literal["crtsh", "snowball"]
    status: Literal["running", "stopping", "done", "stopped", "failed"]
    params: dict[str, Any]
    actor: str
    started_at: datetime
    finished_at: datetime | None
    message: str
    progress: JobProgressOut
    log: list[str]
    created_ids: list[str]
    rejected: list[RejectedHostOut] = []
    warnings: list[str] = []


class SeedOut(BaseModel):
    id: str
    normalized_url: str
    category: str
    site_status: SiteStatus | None
    internal_status: InternalStatus
    submission_status: SubmissionStatus
    ai_verdict: AIVerdict | None
    ai_confidence: int | None
    reason: str


class SourceStatOut(BaseModel):
    source: str
    candidates: int
    reachable: int
    likely_illegal: int
    submitted: int
    valid: int
