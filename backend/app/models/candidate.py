from __future__ import annotations

from datetime import date

from pydantic import Field, field_validator, model_validator

from app.models.common import CSVModel, PublicURL, Timestamp, now
from app.models.enums import AIVerdict, EvidenceQuality, InternalStatus, Priority, SiteStatus, SubmissionStatus
from app.services.url_normalizer import normalize_url


class Candidate(CSVModel):
    """A website the team is investigating.

    ``normalized_url`` and ``domain`` are always derived from ``original_url``
    using the competition rules; client-supplied values are ignored.

    ``site_*`` fields hold the latest passive site check and ``ai_*`` fields the
    latest AI assessment. Both are written by the system only and are advisory:
    they never change the internal review status or the official status.
    """

    id: str = ""
    original_url: str = Field(min_length=1)
    normalized_url: str = ""
    domain: str = ""
    category: str = Field(default="Uncategorized", max_length=100)
    discovery_source: str = Field(default="", max_length=500)
    discovery_date: date | None = None
    researcher: str = Field(default="", max_length=100)
    evidence_url: PublicURL = Field(default="", max_length=2000)
    evidence_notes: str = Field(default="", max_length=10000)
    evidence_quality: EvidenceQuality | None = None
    internal_status: InternalStatus = InternalStatus.NEW
    priority: Priority = Priority.MEDIUM
    submission_status: SubmissionStatus = SubmissionStatus.NOT_SUBMITTED
    submission_timestamp: Timestamp | None = None
    official_rejection_reason: str = Field(default="", max_length=2000)
    reviewer_notes: str = Field(default="", max_length=10000)
    site_status: SiteStatus | None = None
    site_checked_at: Timestamp | None = None
    site_title: str = Field(default="", max_length=300)
    site_final_url: str = Field(default="", max_length=2000)
    ai_category: str = Field(default="", max_length=100)
    ai_verdict: AIVerdict | None = None
    ai_confidence: int | None = Field(default=None, ge=0, le=100)
    ai_summary: str = Field(default="", max_length=2000)
    ai_assessed_at: Timestamp | None = None
    created_at: Timestamp = Field(default_factory=now)
    updated_at: Timestamp = Field(default_factory=now)

    @field_validator("original_url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        normalize_url(value)  # raises InvalidURLError (a ValueError) with a clear message
        return value

    @model_validator(mode="after")
    def _derive_normalized_url(self) -> Candidate:
        result = normalize_url(self.original_url)
        self.normalized_url = result.normalized
        self.domain = result.host
        return self
