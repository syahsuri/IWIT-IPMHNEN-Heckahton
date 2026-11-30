from __future__ import annotations

from pydantic import Field

from app.models.common import CSVModel, Timestamp, now


class TeamMember(CSVModel):
    """A team member. Candidate/submission counts are derived, never stored."""

    id: str = ""
    name: str = Field(min_length=1, max_length=100)
    role: str = Field(default="Researcher", max_length=100)
    assigned_category: str = Field(default="", max_length=100)
    active: bool = True
    created_at: Timestamp = Field(default_factory=now)
