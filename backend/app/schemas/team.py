from __future__ import annotations

from pydantic import BaseModel, Field

from app.models.team import TeamMember
from app.schemas.common import InputModel


class TeamMemberCreate(InputModel):
    name: str = Field(min_length=1, max_length=100)
    role: str = Field(default="Researcher", max_length=100)
    assigned_category: str = Field(default="", max_length=100)
    active: bool = True


class TeamMemberUpdate(InputModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    role: str | None = Field(default=None, max_length=100)
    assigned_category: str | None = Field(default=None, max_length=100)
    active: bool | None = None


class MemberStats(BaseModel):
    candidates: int = 0
    submissions: int = 0
    valid: int = 0
    pending: int = 0
    rejected: int = 0
    duplicate: int = 0
    points: int = 0


class TeamMemberOut(TeamMember):
    stats: MemberStats


class PerformanceRow(BaseModel):
    name: str
    is_member: bool
    member_id: str | None
    stats: MemberStats
