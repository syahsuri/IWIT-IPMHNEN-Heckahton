from __future__ import annotations

from pydantic import Field

from app.models.common import CSVModel, PublicURL, Timestamp, now
from app.models.enums import SourceType


class ResearchSource(CSVModel):
    """A lawful public information source in the team's registry."""

    id: str = ""
    name: str = Field(min_length=1, max_length=200)
    url: PublicURL = Field(default="", max_length=2000)
    source_type: SourceType = SourceType.OTHER
    description: str = Field(default="", max_length=2000)
    notes: str = Field(default="", max_length=10000)
    active: bool = True
    created_at: Timestamp = Field(default_factory=now)
