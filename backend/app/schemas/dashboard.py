from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel

from app.schemas.team import PerformanceRow


class LastValidSubmission(BaseModel):
    id: str
    candidate_id: str
    normalized_url: str
    submitted_by: str
    submitted_at: datetime


class CandidateCounts(BaseModel):
    total: int
    internally_approved: int
    ready_to_submit: int
    submitted: int
    internal_duplicate_records: int
    internal_duplicate_groups: int
    invalid_rows: int


class OfficialCounts(BaseModel):
    points: int
    total_submissions: int
    valid: int
    pending: int
    rejected: int
    duplicate: int
    duplicate_valid_records: int
    validation_success_rate: float | None
    last_valid_submission: LastValidSubmission | None


class CategoryCount(BaseModel):
    category: str
    count: int


class TimelinePointOut(BaseModel):
    date: date
    submitted: int
    valid: int
    pending: int
    rejected: int
    duplicate: int
    points: int
    cumulative_points: int


class Dashboard(BaseModel):
    generated_at: datetime
    candidates: CandidateCounts
    official: OfficialCounts
    by_category: list[CategoryCount]
    by_internal_status: dict[str, int]
    by_priority: dict[str, int]
    timeline: list[TimelinePointOut]
    team_performance: list[PerformanceRow]
