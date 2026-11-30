from __future__ import annotations

from pydantic import Field

from app.models.common import CSVModel, PublicURL, Timestamp, now
from app.models.enums import EvidenceQuality


class Evidence(CSVModel):
    """A traceable piece of evidence gathered from a lawful public source."""

    id: str = ""
    candidate_id: str = Field(min_length=1)
    source_url: PublicURL = Field(default="", max_length=2000)
    description: str = Field(min_length=1, max_length=10000)
    discovered_at: Timestamp = Field(default_factory=now)
    quality: EvidenceQuality = EvidenceQuality.WEAK
    researcher: str = Field(default="", max_length=100)
    investigation_notes: str = Field(default="", max_length=10000)
    file_reference: str = Field(default="", max_length=500)
    created_at: Timestamp = Field(default_factory=now)
