from __future__ import annotations

from pydantic import Field, field_validator, model_validator

from app.models.common import CSVModel, Timestamp, now
from app.models.enums import OfficialStatus
from app.services.url_normalizer import normalize_url


class Submission(CSVModel):
    """A submission a human made through the official competition form.

    ``submitted_at`` is the moment of submission (used for tie-breaks), not
    the moment the organizers reviewed it (``status_updated_at``).
    """

    id: str = ""
    candidate_id: str = ""
    submitted_url: str = Field(min_length=1)
    normalized_url: str = ""
    submitted_by: str = Field(min_length=1, max_length=100)
    submitted_at: Timestamp
    official_status: OfficialStatus = OfficialStatus.PENDING
    rejection_reason: str = Field(default="", max_length=2000)
    official_notes: str = Field(default="", max_length=10000)
    status_updated_at: Timestamp | None = None
    created_at: Timestamp = Field(default_factory=now)
    updated_at: Timestamp = Field(default_factory=now)

    @field_validator("submitted_url")
    @classmethod
    def _check_url(cls, value: str) -> str:
        normalize_url(value)
        return value

    @model_validator(mode="after")
    def _derive_normalized_url(self) -> Submission:
        self.normalized_url = normalize_url(self.submitted_url).normalized
        return self
