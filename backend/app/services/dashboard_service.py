"""Dashboard aggregates. Points come only from officially Valid submissions."""

from __future__ import annotations

from collections import Counter

from app.models.enums import InternalStatus, Priority, SubmissionStatus
from app.models.common import now
from app.schemas.dashboard import (
    CandidateCounts,
    CategoryCount,
    Dashboard,
    LastValidSubmission,
    OfficialCounts,
    TimelinePointOut,
)
from app.services.csv_storage import Storage
from app.services.duplicate_detector import duplicate_groups
from app.services.scoring_engine import compute_score, daily_timeline
from app.services.team_service import performance

APPROVED_STATUSES = frozenset({InternalStatus.APPROVED, InternalStatus.READY_TO_SUBMIT})


def build_dashboard(storage: Storage) -> Dashboard:
    candidate_view = storage.candidates.view()
    submission_view = storage.submissions.view()
    candidates = candidate_view.models
    submissions = submission_view.models
    score = compute_score(submissions)  # type: ignore[arg-type]
    groups = duplicate_groups(candidates)  # type: ignore[arg-type]

    candidate_counts = CandidateCounts(
        total=len(candidates),
        internally_approved=sum(c.internal_status in APPROVED_STATUSES for c in candidates),
        ready_to_submit=sum(
            c.internal_status is InternalStatus.READY_TO_SUBMIT
            and c.submission_status is SubmissionStatus.NOT_SUBMITTED
            for c in candidates
        ),
        submitted=sum(c.submission_status is not SubmissionStatus.NOT_SUBMITTED for c in candidates),
        internal_duplicate_records=sum(len(g.records) - 1 for g in groups),
        internal_duplicate_groups=len(groups),
        invalid_rows=candidate_view.invalid_count + submission_view.invalid_count,
    )

    last = score.last_valid_submission
    official = OfficialCounts(
        points=score.total_points,
        total_submissions=score.total_submissions,
        valid=score.valid,
        pending=score.pending,
        rejected=score.rejected,
        duplicate=score.duplicate,
        duplicate_valid_records=score.duplicate_valid_records,
        validation_success_rate=score.validation_success_rate,
        last_valid_submission=LastValidSubmission(
            id=last.id,
            candidate_id=last.candidate_id,
            normalized_url=last.normalized_url,
            submitted_by=last.submitted_by,
            submitted_at=last.submitted_at,
        )
        if last
        else None,
    )

    categories = Counter((c.category or "Uncategorized") for c in candidates)
    by_category = [
        CategoryCount(category=name, count=count)
        for name, count in sorted(categories.items(), key=lambda kv: (-kv[1], kv[0].casefold()))
    ]
    status_counts = Counter(c.internal_status for c in candidates)
    priority_counts = Counter(c.priority for c in candidates)

    timeline = [
        TimelinePointOut(
            date=p.date,
            submitted=p.submitted,
            valid=p.valid,
            pending=p.pending,
            rejected=p.rejected,
            duplicate=p.duplicate,
            points=p.points,
            cumulative_points=p.cumulative_points,
        )
        for p in daily_timeline(score.chronology, storage.settings.tz)
    ]

    return Dashboard(
        generated_at=now(),
        candidates=candidate_counts,
        official=official,
        by_category=by_category,
        by_internal_status={s.value: status_counts[s] for s in InternalStatus},
        by_priority={p.value: priority_counts[p] for p in Priority},
        timeline=timeline,
        team_performance=performance(storage, candidates, submissions, score),  # type: ignore[arg-type]
    )
