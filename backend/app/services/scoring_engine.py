"""Official competition scoring.

* Valid = +1 point; Pending, Rejected and Duplicate = 0.
* A normalized URL earns at most one point: if the same URL is recorded as
  Valid more than once (a data-entry mistake), only the earliest counts.
* The tie-break reference ("final point") is the counted Valid entry with the
  latest *submission* timestamp - never the organizers' review timestamp.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, tzinfo

from app.models.enums import OfficialStatus
from app.models.submission import Submission


@dataclass(frozen=True, slots=True)
class SubmissionRef:
    id: str
    candidate_id: str
    normalized_url: str
    submitted_by: str
    submitted_at: datetime


@dataclass(frozen=True, slots=True)
class ChronologyEntry:
    id: str
    candidate_id: str
    normalized_url: str
    submitted_by: str
    submitted_at: datetime
    official_status: OfficialStatus
    status_updated_at: datetime | None
    points_awarded: int
    cumulative_points: int


@dataclass(slots=True)
class ScoreSummary:
    total_points: int = 0
    total_submissions: int = 0
    valid: int = 0
    pending: int = 0
    rejected: int = 0
    duplicate: int = 0
    duplicate_valid_records: int = 0
    validation_success_rate: float | None = None
    counted_submission_ids: list[str] = field(default_factory=list)
    last_valid_submission: SubmissionRef | None = None
    chronology: list[ChronologyEntry] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class TimelinePoint:
    date: date
    submitted: int
    valid: int
    pending: int
    rejected: int
    duplicate: int
    points: int
    cumulative_points: int


def compute_score(submissions: Iterable[Submission]) -> ScoreSummary:
    ordered = sorted(submissions, key=lambda s: (s.submitted_at, s.id))
    summary = ScoreSummary(total_submissions=len(ordered))
    counts = Counter(s.official_status for s in ordered)
    summary.valid = counts[OfficialStatus.VALID]
    summary.pending = counts[OfficialStatus.PENDING]
    summary.rejected = counts[OfficialStatus.REJECTED]
    summary.duplicate = counts[OfficialStatus.DUPLICATE]

    counted_urls: set[str] = set()
    cumulative = 0
    for sub in ordered:
        awarded = 0
        if sub.official_status is OfficialStatus.VALID:
            if sub.normalized_url in counted_urls:
                summary.duplicate_valid_records += 1
            else:
                counted_urls.add(sub.normalized_url)
                summary.counted_submission_ids.append(sub.id)
                awarded = 1
                summary.last_valid_submission = SubmissionRef(
                    id=sub.id,
                    candidate_id=sub.candidate_id,
                    normalized_url=sub.normalized_url,
                    submitted_by=sub.submitted_by,
                    submitted_at=sub.submitted_at,
                )
        cumulative += awarded
        summary.chronology.append(
            ChronologyEntry(
                id=sub.id,
                candidate_id=sub.candidate_id,
                normalized_url=sub.normalized_url,
                submitted_by=sub.submitted_by,
                submitted_at=sub.submitted_at,
                official_status=sub.official_status,
                status_updated_at=sub.status_updated_at,
                points_awarded=awarded,
                cumulative_points=cumulative,
            )
        )
    summary.total_points = cumulative

    decided = summary.valid + summary.rejected + summary.duplicate
    summary.validation_success_rate = round(summary.valid / decided, 4) if decided else None
    return summary


def daily_timeline(chronology: Iterable[ChronologyEntry], tz: tzinfo) -> list[TimelinePoint]:
    """Per-day submission counts (local dates) with running confirmed points."""
    days: dict[date, Counter] = {}
    for entry in chronology:
        day = entry.submitted_at.astimezone(tz).date()
        bucket = days.setdefault(day, Counter())
        bucket["submitted"] += 1
        bucket[entry.official_status.value] += 1
        bucket["points"] += entry.points_awarded
    points: list[TimelinePoint] = []
    cumulative = 0
    for day in sorted(days):
        bucket = days[day]
        cumulative += bucket["points"]
        points.append(
            TimelinePoint(
                date=day,
                submitted=bucket["submitted"],
                valid=bucket[OfficialStatus.VALID.value],
                pending=bucket[OfficialStatus.PENDING.value],
                rejected=bucket[OfficialStatus.REJECTED.value],
                duplicate=bucket[OfficialStatus.DUPLICATE.value],
                points=bucket["points"],
                cumulative_points=cumulative,
            )
        )
    return points
