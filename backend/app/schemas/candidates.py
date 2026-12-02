from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from app.models.candidate import Candidate
from app.models.common import PublicURL
from app.models.enums import EvidenceQuality, InternalStatus, Priority, SubmissionStatus
from app.models.evidence import Evidence
from app.models.submission import Submission
from app.schemas.common import InputModel, check_competition_url

CandidateSortField = Literal[
    "created_at",
    "updated_at",
    "discovery_date",
    "priority",
    "domain",
    "category",
    "researcher",
    "internal_status",
    "submission_status",
    "site_status",
    "ai_verdict",
    "ai_confidence",
    "ai_assessed_at",
    "id",
]


class CandidateCreate(InputModel):
    original_url: str = Field(min_length=1, max_length=2000)
    category: str = Field(default="Uncategorized", max_length=100)
    discovery_source: str = Field(default="", max_length=500)
    discovery_date: date | None = None
    researcher: str = Field(default="", max_length=100)
    evidence_url: PublicURL = Field(default="", max_length=2000)
    evidence_notes: str = Field(default="", max_length=10000)
    evidence_quality: EvidenceQuality | None = None
    internal_status: InternalStatus = InternalStatus.NEW
    priority: Priority = Priority.MEDIUM
    reviewer_notes: str = Field(default="", max_length=10000)

    _check_url = field_validator("original_url")(check_competition_url)

    @field_validator("category")
    @classmethod
    def _default_category(cls, value: str) -> str:
        return value or "Uncategorized"


class CandidateUpdate(InputModel):
    """Editable candidate fields. Submission fields are derived from submissions."""

    original_url: str | None = Field(default=None, min_length=1, max_length=2000)
    category: str | None = Field(default=None, max_length=100)
    discovery_source: str | None = Field(default=None, max_length=500)
    discovery_date: date | None = None
    researcher: str | None = Field(default=None, max_length=100)
    evidence_url: PublicURL | None = Field(default=None, max_length=2000)
    evidence_notes: str | None = Field(default=None, max_length=10000)
    evidence_quality: EvidenceQuality | None = None
    internal_status: InternalStatus | None = None
    priority: Priority | None = None
    reviewer_notes: str | None = Field(default=None, max_length=10000)

    _check_url = field_validator("original_url")(check_competition_url)


class CandidateBulkChanges(InputModel):
    category: str | None = Field(default=None, min_length=1, max_length=100)
    researcher: str | None = Field(default=None, max_length=100)
    priority: Priority | None = None
    internal_status: InternalStatus | None = None

    @model_validator(mode="after")
    def _not_empty(self) -> CandidateBulkChanges:
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to change.")
        return self


class CandidateBulkUpdate(InputModel):
    ids: list[str] = Field(min_length=1, max_length=1000)
    changes: CandidateBulkChanges


class DuplicateInfoOut(BaseModel):
    is_duplicate: bool
    group_size: int
    first_record_id: str | None
    is_first: bool


class CandidateOut(Candidate):
    duplicate: DuplicateInfoOut


class CandidateSummary(BaseModel):
    id: str
    original_url: str
    normalized_url: str
    category: str
    researcher: str
    internal_status: InternalStatus
    submission_status: SubmissionStatus
    created_at: datetime

    @classmethod
    def of(cls, candidate: Candidate) -> CandidateSummary:
        return cls(**{name: getattr(candidate, name) for name in cls.model_fields})


class CandidateDetail(CandidateOut):
    evidence: list[Evidence]
    submissions: list[Submission]
    duplicate_records: list[CandidateSummary]


class DuplicateGroupOut(BaseModel):
    normalized_url: str
    first_record_id: str
    records: list[CandidateSummary]


class CandidateFacets(BaseModel):
    categories: list[str]
    researchers: list[str]
    discovery_sources: list[str]


class BulkUpdateResult(BaseModel):
    updated: int
    items: list[CandidateOut]
