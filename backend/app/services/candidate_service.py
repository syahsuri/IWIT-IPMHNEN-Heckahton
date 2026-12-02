"""Candidate workflows: listing, CRUD, duplicate guarding and evidence gating."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from datetime import datetime

from app.models.candidate import Candidate
from app.models.enums import AIVerdict, EvidenceQuality, InternalStatus, Priority, SiteStatus, SubmissionStatus
from app.schemas.candidates import (
    BulkUpdateResult,
    CandidateBulkChanges,
    CandidateCreate,
    CandidateDetail,
    CandidateFacets,
    CandidateOut,
    CandidateSummary,
    CandidateUpdate,
    DuplicateGroupOut,
    DuplicateInfoOut,
)
from app.schemas.common import Page, partial_changes
from app.services.activity_service import log_activity
from app.services.csv_storage import Storage
from app.services.duplicate_detector import (
    SINGLE,
    DuplicateInfo,
    duplicate_annotations,
    duplicate_groups,
    find_matches,
)
from app.services.errors import BusinessRuleError, ConflictError, RecordNotFoundError, ensure_unchanged
from app.services.query import filter_frame, page_slice, sort_frame
from app.services.url_normalizer import normalize_url

EVIDENCE_GATED = frozenset({InternalStatus.APPROVED, InternalStatus.READY_TO_SUBMIT})
SEARCH_COLUMNS = ("domain", "normalized_url", "original_url")


# ------------------------------------------------------------------- queries

def list_candidates(
    storage: Storage,
    *,
    page: int = 1,
    page_size: int = 25,
    search: str | None = None,
    category: Iterable[str] | None = None,
    researcher: Iterable[str] | None = None,
    internal_status: Iterable[InternalStatus] | None = None,
    submission_status: Iterable[SubmissionStatus] | None = None,
    priority: Iterable[Priority] | None = None,
    evidence_quality: Iterable[EvidenceQuality] | None = None,
    site_status: Iterable[SiteStatus] | None = None,
    ai_verdict: Iterable[AIVerdict] | None = None,
    duplicates_only: bool = False,
    sort: str = "created_at",
    order: str = "desc",
) -> Page[CandidateOut]:
    view = storage.candidates.view()
    annotations = duplicate_annotations(view.models)
    frame = _select(
        view.frame,
        annotations,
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
    )
    frame = sort_frame(frame, sort, order)
    items = [_out(view.models[i], annotations) for i in page_slice(frame, page, page_size).index]
    return Page[CandidateOut].build(items, len(frame), page, page_size)


def filtered_candidates(storage: Storage, **filters) -> list[Candidate]:
    """All candidates matching the list filters, oldest first (for exports)."""
    view = storage.candidates.view()
    frame = _select(view.frame, duplicate_annotations(view.models), **filters)
    frame = sort_frame(frame, "created_at", "asc")
    return [view.models[i] for i in frame.index]  # type: ignore[misc]


def _select(
    frame,
    annotations: dict[str, DuplicateInfo],
    *,
    search: str | None = None,
    category: Iterable[str] | None = None,
    researcher: Iterable[str] | None = None,
    internal_status: Iterable[InternalStatus] | None = None,
    submission_status: Iterable[SubmissionStatus] | None = None,
    priority: Iterable[Priority] | None = None,
    evidence_quality: Iterable[EvidenceQuality] | None = None,
    site_status: Iterable[SiteStatus] | None = None,
    ai_verdict: Iterable[AIVerdict] | None = None,
    duplicates_only: bool = False,
):
    frame = filter_frame(
        frame,
        {
            "category": category,
            "researcher": researcher,
            "internal_status": internal_status,
            "submission_status": submission_status,
            "priority": priority,
            "evidence_quality": evidence_quality,
            "site_status": site_status,
            "ai_verdict": ai_verdict,
        },
        search=search,
        search_columns=SEARCH_COLUMNS,
    )
    if duplicates_only:
        frame = frame[frame["id"].isin([i for i, info in annotations.items() if info.is_duplicate])]
    return frame


def get_candidate(storage: Storage, candidate_id: str) -> Candidate:
    candidate = storage.candidates.get(candidate_id)
    if candidate is None:
        raise RecordNotFoundError(f"No candidate with id '{candidate_id}'.")
    return candidate  # type: ignore[return-value]


def candidate_detail(storage: Storage, candidate_id: str) -> CandidateDetail:
    candidate = get_candidate(storage, candidate_id)
    models = storage.candidates.view().models
    duplicates = find_matches(models, candidate.normalized_url, exclude_id=candidate.id)
    evidence = sorted(
        (e for e in storage.evidence.view().models if e.candidate_id == candidate.id),
        key=lambda e: (e.discovered_at, e.id),
    )
    submissions = sorted(
        (s for s in storage.submissions.view().models if s.candidate_id == candidate.id),
        key=lambda s: (s.submitted_at, s.id),
    )
    return CandidateDetail.model_construct(
        **_fields(candidate),
        duplicate=_info_out(duplicate_annotations(models).get(candidate.id, SINGLE)),
        evidence=evidence,
        submissions=submissions,
        duplicate_records=[CandidateSummary.of(d) for d in duplicates],
    )


def candidate_out(storage: Storage, candidate: Candidate) -> CandidateOut:
    return _out(candidate, duplicate_annotations(storage.candidates.view().models))


def facets(storage: Storage) -> CandidateFacets:
    frame = storage.candidates.view().frame
    members = [m.name for m in storage.team_members.view().models]
    return CandidateFacets(
        categories=_distinct(frame["category"]),
        researchers=_distinct([*frame["researcher"], *members]),
        discovery_sources=_distinct(frame["discovery_source"]),
    )


def list_duplicate_groups(storage: Storage) -> list[DuplicateGroupOut]:
    return [
        DuplicateGroupOut(
            normalized_url=group.normalized_url,
            first_record_id=group.first_record_id,
            records=[CandidateSummary.of(r) for r in group.records],
        )
        for group in duplicate_groups(storage.candidates.view().models)
    ]


# -------------------------------------------------------------------- writes

def create_candidate(storage: Storage, data: CandidateCreate, actor: str, allow_duplicate: bool = False) -> CandidateOut:
    payload = data.model_dump()
    require_evidence(payload["internal_status"], payload["evidence_url"], payload["evidence_notes"], 0)
    normalized = normalize_url(payload["original_url"]).normalized
    with storage.candidates.locked():
        if not allow_duplicate:
            _ensure_not_recorded(storage, normalized)
        candidate = storage.candidates.create(payload)
    log_activity(storage, actor, "candidate.created", "candidate", candidate.id, candidate.normalized_url)
    return candidate_out(storage, candidate)  # type: ignore[arg-type]


def update_candidate(
    storage: Storage,
    candidate_id: str,
    data: CandidateUpdate,
    actor: str,
    allow_duplicate: bool = False,
    expected_updated_at: datetime | None = None,
) -> CandidateOut:
    current = get_candidate(storage, candidate_id)
    changes = partial_changes(data, Candidate)
    if not changes:
        ensure_unchanged(current.updated_at, expected_updated_at, candidate_out(storage, current))
        return candidate_out(storage, current)
    if "internal_status" in changes:
        require_evidence(
            changes["internal_status"],
            changes.get("evidence_url", current.evidence_url),
            changes.get("evidence_notes", current.evidence_notes),
            _evidence_counts(storage)[candidate_id],
        )
    with storage.candidates.locked():
        if expected_updated_at is not None:
            fresh = get_candidate(storage, candidate_id)  # re-read under the lock: check and write are atomic
            ensure_unchanged(fresh.updated_at, expected_updated_at, candidate_out(storage, fresh))
        if "original_url" in changes and not allow_duplicate:
            normalized = normalize_url(changes["original_url"]).normalized
            if normalized != current.normalized_url:
                _ensure_not_recorded(storage, normalized, exclude_id=candidate_id)
        updated = storage.candidates.update(candidate_id, changes)
    log_activity(storage, actor, "candidate.updated", "candidate", candidate_id, "Changed: " + ", ".join(sorted(changes)))
    return candidate_out(storage, updated)  # type: ignore[arg-type]


def bulk_update(storage: Storage, ids: list[str], data: CandidateBulkChanges, actor: str) -> BulkUpdateResult:
    changes = partial_changes(data, Candidate)
    status = changes.get("internal_status")
    if status in EVIDENCE_GATED:
        by_id = {c.id: c for c in storage.candidates.view().models}
        counts = _evidence_counts(storage)
        for candidate_id in ids:
            candidate = by_id.get(candidate_id)
            if candidate is None:
                raise RecordNotFoundError(f"No candidate with id '{candidate_id}'.")
            require_evidence(status, candidate.evidence_url, candidate.evidence_notes, counts[candidate_id], candidate_id)
    updated = storage.candidates.update_many(ids, changes)
    log_activity(
        storage,
        actor,
        "candidate.bulk_updated",
        "candidate",
        ",".join(ids)[:50],
        f"{len(updated)} candidates; changed: {', '.join(sorted(changes))}; ids: {', '.join(ids)}",
    )
    annotations = duplicate_annotations(storage.candidates.view().models)
    return BulkUpdateResult(updated=len(updated), items=[_out(c, annotations) for c in updated])  # type: ignore[arg-type]


def delete_candidate(storage: Storage, candidate_id: str, actor: str) -> None:
    candidate = get_candidate(storage, candidate_id)
    linked = [s.id for s in storage.submissions.view().models if s.candidate_id == candidate_id]
    if linked:
        raise ConflictError(
            f"Candidate {candidate_id} has {len(linked)} recorded official submission(s). "
            "Delete or relink those submissions first.",
            code="has_submissions",
            submission_ids=linked,
        )
    removed_evidence = storage.evidence.delete_where("candidate_id", candidate_id, reason="delete-candidate")
    storage.candidates.delete(candidate_id)
    (storage.settings.intel_dir / f"{candidate_id}.json").unlink(missing_ok=True)
    log_activity(
        storage,
        actor,
        "candidate.deleted",
        "candidate",
        candidate_id,
        f"{candidate.normalized_url}; {removed_evidence} evidence record(s) removed",
    )


# ------------------------------------------------------------------- helpers

def require_evidence(
    status: InternalStatus | str,
    evidence_url: str,
    evidence_notes: str,
    evidence_records: int,
    candidate_id: str | None = None,
) -> None:
    """Approval must rest on documented evidence, never on a domain name alone."""
    if InternalStatus(status) not in EVIDENCE_GATED:
        return
    if (evidence_url or "").strip() or (evidence_notes or "").strip() or evidence_records > 0:
        return
    subject = f"Candidate {candidate_id}" if candidate_id else "A candidate"
    raise BusinessRuleError(
        f"{subject} can only be marked '{InternalStatus(status).value}' after evidence is documented "
        "(an evidence URL, evidence notes, or an evidence record).",
        code="evidence_required",
        candidate_id=candidate_id,
    )


def _ensure_not_recorded(storage: Storage, normalized: str, exclude_id: str | None = None) -> None:
    matches = find_matches(storage.candidates.view().models, normalized, exclude_id=exclude_id)
    if matches:
        raise ConflictError(
            f"'{normalized}' is already recorded internally as {matches[0].id}. "
            "Use allow_duplicate=true to record it anyway.",
            code="internal_duplicate",
            normalized_url=normalized,
            matches=[CandidateSummary.of(m) for m in matches],
        )


def _evidence_counts(storage: Storage) -> Counter:
    return Counter(storage.evidence.view().frame["candidate_id"])


def _fields(candidate: Candidate) -> dict:
    return {name: getattr(candidate, name) for name in Candidate.model_fields}


def _info_out(info: DuplicateInfo) -> DuplicateInfoOut:
    return DuplicateInfoOut(
        is_duplicate=info.is_duplicate,
        group_size=info.group_size,
        first_record_id=info.first_record_id,
        is_first=info.is_first,
    )


def _out(candidate: Candidate, annotations: dict[str, DuplicateInfo]) -> CandidateOut:
    return CandidateOut.model_construct(
        **_fields(candidate), duplicate=_info_out(annotations.get(candidate.id, SINGLE))
    )


def _distinct(values: Iterable[str]) -> list[str]:
    seen: dict[str, str] = {}
    for value in values:
        text = (value or "").strip()
        if text:
            seen.setdefault(text.casefold(), text)
    return sorted(seen.values(), key=str.casefold)
