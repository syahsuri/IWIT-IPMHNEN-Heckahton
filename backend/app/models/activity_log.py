from __future__ import annotations

from pydantic import Field

from app.models.common import CSVModel, Timestamp, now


class ActivityLog(CSVModel):
    """Append-only audit trail entry."""

    id: str = ""
    timestamp: Timestamp = Field(default_factory=now)
    actor: str = Field(default="", max_length=100)
    action: str = Field(min_length=1, max_length=100)
    entity_type: str = Field(default="", max_length=50)
    entity_id: str = Field(default="", max_length=50)
    details: str = Field(default="", max_length=10000)
