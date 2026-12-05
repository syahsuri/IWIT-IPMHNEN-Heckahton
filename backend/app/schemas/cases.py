from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.models.case import Case, CaseClaim, CaseMember, CaseStatus, CategoryClaim


class CaseCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    seed: str = Field(min_length=3, max_length=300, description="A URL or domain; stored as its eTLD+1.")
    category_claim: CategoryClaim | None = None
    found_at: datetime | None = None
    summary: str = Field(default="", max_length=4000)


class CaseUpdate(BaseModel):
    """Partial update; ``version`` is the version you edited (optimistic locking)."""

    model_config = ConfigDict(extra="forbid")
    version: int | None = None
    seed_domain: str | None = Field(default=None, max_length=300)
    category_claim: CategoryClaim | None = None
    found_at: datetime | None = None
    summary: str | None = Field(default=None, max_length=4000)
    members: list[CaseMember] | None = None
    claims: list[CaseClaim] | None = None
    status: CaseStatus | None = None
    notes: str | None = Field(default=None, max_length=10000)


class Readiness(BaseModel):
    ready: bool
    missing: list[str]
    warnings: list[str]


class CaseOut(Case):
    readiness: Readiness


class CaseListItem(BaseModel):
    id: str
    seed_domain: str
    category_claim: CategoryClaim
    status: CaseStatus
    members: int
    claims: list[str]
    screenshots: int
    found_at: datetime | None
    updated_at: datetime
    updated_by: str
    readiness: Readiness


class ItemCodeOut(BaseModel):
    code: str
    points: int
    cls: str
    group: str
    basis: str
    allowed: bool
    milestone: bool
    needs_ref_id: bool


class CaseHistoryItem(BaseModel):
    version: int | None
    updated_at: Any = None
    updated_by: str | None = None
    status: str | None = None
    claims: int = 0
