from __future__ import annotations

from fastapi import APIRouter, Query, Response, status

from app.dependencies import ActorDep, ExpectedVersionDep, StorageDep
from app.models.enums import AIVerdict, EvidenceQuality, InternalStatus, Priority, SiteStatus, SubmissionStatus
from app.models.evidence import Evidence
from app.schemas.candidates import (
    BulkUpdateResult,
    CandidateBulkUpdate,
    CandidateCreate,
    CandidateDetail,
    CandidateFacets,
    CandidateOut,
    CandidateSortField,
    CandidateUpdate,
    DuplicateGroupOut,
)
from app.schemas.common import Page, SortOrder
from app.schemas.evidence import EvidenceCreate
from app.services import candidate_service, evidence_service

router = APIRouter(prefix="/api/candidates", tags=["candidates"])

ALLOW_DUPLICATE = Query(False, description="Save even if the normalized URL is already recorded internally.")


@router.get("", response_model=Page[CandidateOut])
def list_candidates(
    storage: StorageDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(25, ge=1, le=200),
    search: str | None = Query(None, max_length=300, description="Substring of domain / URL (case-insensitive)"),
    category: list[str] | None = Query(None),
    researcher: list[str] | None = Query(None),
    internal_status: list[InternalStatus] | None = Query(None),
    submission_status: list[SubmissionStatus] | None = Query(None),
    priority: list[Priority] | None = Query(None),
    evidence_quality: list[EvidenceQuality] | None = Query(None),
    site_status: list[SiteStatus] | None = Query(None),
    ai_verdict: list[AIVerdict] | None = Query(None),
    duplicates_only: bool = False,
    sort: CandidateSortField = "created_at",
    order: SortOrder = "desc",
):
    return candidate_service.list_candidates(
        storage,
        page=page,
        page_size=page_size,
        search=search,
        category=category,
        researcher=researcher,
        internal_status=internal_status,
        submission_status=submission_status,
        priority=priority,
        evidence_quality=evidence_quality,
        site_status=site_status,
        ai_verdict=ai_verdict,
        duplicates_only=duplicates_only,
        sort=sort,
        order=order,
    )


@router.post("", response_model=CandidateOut, status_code=status.HTTP_201_CREATED)
def create_candidate(body: CandidateCreate, storage: StorageDep, actor: ActorDep, allow_duplicate: bool = ALLOW_DUPLICATE):
    return candidate_service.create_candidate(storage, body, actor, allow_duplicate)


@router.get("/facets", response_model=CandidateFacets)
def candidate_facets(storage: StorageDep):
    return candidate_service.facets(storage)


@router.get("/duplicates", response_model=list[DuplicateGroupOut])
def duplicate_groups(storage: StorageDep):
    """Internal duplicate groups (same normalized URL), earliest record first."""
    return candidate_service.list_duplicate_groups(storage)


@router.patch("/bulk", response_model=BulkUpdateResult)
def bulk_update(body: CandidateBulkUpdate, storage: StorageDep, actor: ActorDep):
    """Assign researcher / category / priority / internal status to many candidates at once."""
    return candidate_service.bulk_update(storage, body.ids, body.changes, actor)


@router.get("/{candidate_id}", response_model=CandidateDetail)
def get_candidate(candidate_id: str, storage: StorageDep):
    return candidate_service.candidate_detail(storage, candidate_id)


@router.patch("/{candidate_id}", response_model=CandidateOut)
def update_candidate(
    candidate_id: str,
    body: CandidateUpdate,
    storage: StorageDep,
    actor: ActorDep,
    expected: ExpectedVersionDep,
    allow_duplicate: bool = ALLOW_DUPLICATE,
):
    return candidate_service.update_candidate(storage, candidate_id, body, actor, allow_duplicate, expected)


@router.delete("/{candidate_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_candidate(candidate_id: str, storage: StorageDep, actor: ActorDep):
    candidate_service.delete_candidate(storage, candidate_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{candidate_id}/evidence", response_model=list[Evidence])
def list_evidence(candidate_id: str, storage: StorageDep):
    return evidence_service.list_for_candidate(storage, candidate_id)


@router.post("/{candidate_id}/evidence", response_model=Evidence, status_code=status.HTTP_201_CREATED)
def add_evidence(candidate_id: str, body: EvidenceCreate, storage: StorageDep, actor: ActorDep):
    return evidence_service.create_evidence(storage, candidate_id, body, actor)
