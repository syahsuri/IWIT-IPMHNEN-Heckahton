from __future__ import annotations

from pydantic import Field

from app.models.common import PublicURL, Timestamp
from app.models.enums import EvidenceQuality
from app.schemas.common import InputModel


class EvidenceCreate(InputModel):
    source_url: PublicURL = Field(default="", max_length=2000)
    description: str = Field(min_length=1, max_length=10000)
    discovered_at: Timestamp | None = None
    quality: EvidenceQuality = EvidenceQuality.WEAK
    researcher: str = Field(default="", max_length=100)
    investigation_notes: str = Field(default="", max_length=10000)
    file_reference: str = Field(default="", max_length=500)


class EvidenceUpdate(InputModel):
    source_url: PublicURL | None = Field(default=None, max_length=2000)
    description: str | None = Field(default=None, min_length=1, max_length=10000)
    discovered_at: Timestamp | None = None
    quality: EvidenceQuality | None = None
    researcher: str | None = Field(default=None, max_length=100)
    investigation_notes: str | None = Field(default=None, max_length=10000)
    file_reference: str | None = Field(default=None, max_length=500)
