from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from app.dependencies import ActorDep, ExpectedVersionDep, StorageDep
from app.models.enums import OfficialStatus
from app.models.submission import Submission
from app.schemas.common import Page, SortOrder
from app.schemas.submissions import (
    BulkSkipped,
    SubmissionBulkCreate,
    SubmissionBulkResult,
    SubmissionBulkStatus,
    SubmissionCreate,
    SubmissionSortField,
    SubmissionStatusUpdate,
    SubmissionUpdate,
)
from app.services import submission_service
from app.services.scoring_engine import ScoreSummary

router = APIRouter(prefix="/api/submissions", tags=["submissions"])


@router.get("", response_model=Page[Submission])
def list_submissions(
    storage: StorageDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    search: str | None = Query(None, max_length=300),
    official_status: list[OfficialStatus] | None = Query(None),
    submitted_by: list[str] | None = Query(None),
    candidate_id: str | None = None,
    sort: SubmissionSortField = "submitted_at",
    order: SortOrder = "desc",
):
    return submission_service.list_submissions(
        storage,
        page=page,
        page_size=page_size,
        search=search,
        official_status=official_status,
        submitted_by=submitted_by,
        candidate_id=candidate_id,
        sort=sort,
        order=order,
    )


@router.post("", response_model=Submission, status_code=status.HTTP_201_CREATED)
def record_submission(
    body: SubmissionCreate,
    storage: StorageDep,
    actor: ActorDep,
    allow_duplicate: bool = Query(False, description="Record even if the team already submitted this normalized URL."),
):
    """Record a submission a team member already made through the official competition form."""
    return submission_service.create_submission(storage, body, actor, allow_duplicate)


@router.post("/bulk", response_model=SubmissionBulkResult, status_code=status.HTTP_201_CREATED)
def record_bulk(body: SubmissionBulkCreate, storage: StorageDep, actor: ActorDep):
    """Record several URLs just submitted on the official form (one shared submission time)."""
    items, skipped = submission_service.bulk_create_submissions(
        storage, body.urls, body.submitted_by, actor, body.submitted_at, body.allow_duplicate
    )
    return SubmissionBulkResult(items=items, skipped=[BulkSkipped(**s) for s in skipped])


@router.post("/bulk-status", response_model=SubmissionBulkResult)
def bulk_status(body: SubmissionBulkStatus, storage: StorageDep, actor: ActorDep):
    """Apply one official decision to the latest submission of each listed URL."""
    items, skipped = submission_service.bulk_set_status(
        storage, body.urls, body.official_status, actor, body.rejection_reason
    )
    return SubmissionBulkResult(items=items, skipped=[BulkSkipped(**s) for s in skipped])


@router.get("/score", response_model=ScoreSummary)
def score(storage: StorageDep):
    """Confirmed points (Valid only), status counts, chronology and the final-point entry."""
    return submission_service.score(storage)


@router.get("/{submission_id}", response_model=Submission)
def get_submission(submission_id: str, storage: StorageDep):
    return submission_service.get_submission(storage, submission_id)


@router.patch("/{submission_id}", response_model=Submission)
def update_submission(
    submission_id: str, body: SubmissionUpdate, storage: StorageDep, actor: ActorDep, expected: ExpectedVersionDep
):
    return submission_service.update_submission(storage, submission_id, body, actor, expected)


@router.patch("/{submission_id}/status", response_model=Submission)
def update_status(submission_id: str, body: SubmissionStatusUpdate, storage: StorageDep, actor: ActorDep):
    """Record the official decision as shown on the competition platform."""
    return submission_service.update_status(storage, submission_id, body, actor)


@router.delete("/{submission_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_submission(submission_id: str, storage: StorageDep, actor: ActorDep):
    submission_service.delete_submission(storage, submission_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
