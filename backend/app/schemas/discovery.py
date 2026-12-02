from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.models.enums import Priority
from app.schemas.candidates import CandidateSummary
from app.schemas.common import InputModel

DiscoveryStatus = Literal["new", "recorded", "submitted", "invalid", "ignored", "shortener"]


class ExtractRequest(InputModel):
    text: str = Field(min_length=1, max_length=300_000)
    keep_path: bool = Field(default=False, description="Keep URL paths; by default only the domain is kept.")


class CTSearchRequest(InputModel):
    keyword: str = Field(min_length=4, max_length=40)
    days: int = Field(default=30, ge=1, le=365, description="Only certificates issued in the last N days.")


class ClassifyRequest(InputModel):
    urls: list[str] = Field(min_length=1, max_length=2000)
    keep_path: bool = False


class RelatedOut(BaseModel):
    relation: Literal["path_variant", "subdomain_variant"]
    kind: Literal["candidate", "submission"]
    id: str
    normalized_url: str
    status: str


class DiscoveryRowOut(BaseModel):
    original: str
    status: DiscoveryStatus
    normalized: str | None = None
    domain: str | None = None
    base_domain: str | None = None
    reason: str = ""
    existing_id: str | None = None
    related: list[RelatedOut] = []
    seen_at: str | None = None


class DiscoveryResultOut(BaseModel):
    rows: list[DiscoveryRowOut]
    counts: dict[str, int]
    found: int


class QueryRequest(InputModel):
    category: str = Field(default="", max_length=100)
    keywords: str = Field(default="", max_length=300)
    count: int = Field(default=10, ge=1, le=25)
    use_ai: bool = True


class SearchQueryOut(BaseModel):
    query: str
    note: str = ""


class QueriesOut(BaseModel):
    source: Literal["ai", "templates"]
    queries: list[SearchQueryOut]
    notice: str = ""


class AddCandidatesRequest(InputModel):
    urls: list[str] = Field(min_length=1, max_length=1000)
    category: str = Field(default="Uncategorized", max_length=100)
    discovery_source: str = Field(default="", max_length=500)
    researcher: str = Field(default="", max_length=100)
    priority: Priority = Priority.MEDIUM
    discovery_date: date | None = None


class SkippedOut(BaseModel):
    url: str
    reason: str
    existing_id: str | None = None


class AddCandidatesOut(BaseModel):
    created: list[CandidateSummary]
    skipped: list[SkippedOut]
