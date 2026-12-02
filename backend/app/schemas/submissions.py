from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from app.models.common import Timestamp
from app.models.enums import OfficialStatus
from app.models.submission import Submission
from app.schemas.common import InputModel, check_competition_url

SubmissionSortField = Literal["submitted_at", "created_at", "official_status", "submitted_by", "normalized_url", "id"]


class SubmissionCreate(InputModel):
    """Record a submission a human already made through the official form."""

    candidate_id: str = Field(default="", max_length=64)
    submitted_url: str = Field(min_length=1, max_length=2000)
    submitted_by: str = Field(min_length=1, max_length=100)
    submitted_at: Timestamp | None = Field(
        default=None, description="When the official form was submitted. Defaults to now."
    )
    official_status: OfficialStatus = OfficialStatus.PENDING
    rejection_reason: str = Field(default="", max_length=2000)
    official_notes: str = Field(default="", max_length=10000)

    _check_url = field_validator("submitted_url")(check_competition_url)


class SubmissionUpdate(InputModel):
    candidate_id: str | None = Field(default=None, max_length=64)
    submitted_url: str | None = Field(default=None, min_length=1, max_length=2000)
    submitted_by: str | None = Field(default=None, min_length=1, max_length=100)
    submitted_at: Timestamp | None = None
    official_status: OfficialStatus | None = None
    rejection_reason: str | None = Field(default=None, max_length=2000)
    official_notes: str | None = Field(default=None, max_length=10000)
    status_updated_at: Timestamp | None = None

    _check_url = field_validator("submitted_url")(check_competition_url)


class SubmissionStatusUpdate(InputModel):
    """Record an official decision received from the competition platform."""

    official_status: OfficialStatus
    rejection_reason: str | None = Field(default=None, max_length=2000)
    official_notes: str | None = Field(default=None, max_length=10000)
    status_updated_at: Timestamp | None = Field(default=None, description="When the decision was received. Defaults to now.")


class SubmissionSummary(BaseModel):
    id: str
    candidate_id: str
    submitted_url: str
    normalized_url: str
    submitted_by: str
    submitted_at: datetime
    official_status: OfficialStatus

    @classmethod
    def of(cls, submission: Submission) -> SubmissionSummary:
        return cls(**{name: getattr(submission, name) for name in cls.model_fields})


class SubmissionBulkCreate(InputModel):
    """Several URLs a member just submitted on the official form."""

    urls: list[str] = Field(min_length=1, max_length=500)
    submitted_by: str = Field(min_length=1, max_length=100)
    submitted_at: Timestamp | None = Field(default=None, description="Shared submission time. Defaults to now.")
    allow_duplicate: bool = False


class SubmissionBulkStatus(InputModel):
    """One official decision for several URLs (applied to the latest submission of each)."""

    urls: list[str] = Field(min_length=1, max_length=500)
    official_status: OfficialStatus
    rejection_reason: str = Field(default="", max_length=2000)


class BulkSkipped(BaseModel):
    url: str
    normalized_url: str | None = None
    code: str
    reason: str
    existing_id: str | None = None


class SubmissionBulkResult(BaseModel):
    items: list[Submission]
    skipped: list[BulkSkipped]
