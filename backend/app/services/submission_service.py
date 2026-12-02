"""Official submission records and the candidate status derived from them.

Submissions are recorded manually after a human submits through the official
competition form; nothing here talks to the competition website.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from app.models.common import now
from app.models.enums import OfficialStatus, SubmissionStatus
from app.models.submission import Submission
from app.schemas.common import Page, partial_changes
from app.schemas.submissions import SubmissionCreate, SubmissionStatusUpdate, SubmissionSummary, SubmissionUpdate
from app.services.activity_service import log_activity
from app.services.csv_storage import Storage
from app.services.duplicate_detector import find_matches
from app.services.errors import BusinessRuleError, ConflictError, RecordNotFoundError, ensure_unchanged
from app.services.query import filter_frame, page_slice, sort_frame
from app.services.scoring_engine import ScoreSummary, compute_score
from app.services.url_normalizer import normalize_url

SEARCH_COLUMNS = ("normalized_url", "submitted_url")


def submission_order(submission: Submission) -> tuple:
    return (submission.submitted_at, submission.id)


# ------------------------------------------------------------------- queries

def list_submissions(
    storage: Storage,
    *,
    page: int = 1,
    page_size: int = 25,
    search: str | None = None,
    official_status: Iterable[OfficialStatus] | None = None,
    submitted_by: Iterable[str] | None = None,
    candidate_id: str | None = None,
    sort: str = "submitted_at",
    order: str = "desc",
) -> Page[Submission]:
    view = storage.submissions.view()
    frame = filter_frame(
        view.frame,
        {
            "official_status": official_status,
            "submitted_by": submitted_by,
            "candidate_id": [candidate_id] if candidate_id else None,
        },
        search=search,
        search_columns=SEARCH_COLUMNS,
    )
    frame = sort_frame(frame, sort, order)
    items = [view.models[i] for i in page_slice(frame, page, page_size).index]
    return Page[Submission].build(items, len(frame), page, page_size)


def get_submission(storage: Storage, submission_id: str) -> Submission:
    submission = storage.submissions.get(submission_id)
    if submission is None:
        raise RecordNotFoundError(f"No submission with id '{submission_id}'.")
    return submission  # type: ignore[return-value]


def score(storage: Storage) -> ScoreSummary:
    return compute_score(storage.submissions.view().models)  # type: ignore[arg-type]


# -------------------------------------------------------------------- writes

def create_submission(storage: Storage, data: SubmissionCreate, actor: str, allow_duplicate: bool = False) -> Submission:
    payload = data.model_dump()
    if payload["submitted_at"] is None:
        payload["submitted_at"] = now()
    normalized = normalize_url(payload["submitted_url"]).normalized
    payload["candidate_id"] = _resolve_candidate(storage, payload["candidate_id"], normalized)
    if payload["official_status"] is not OfficialStatus.PENDING:
        payload["status_updated_at"] = now()
    with storage.submissions.locked():
        if not allow_duplicate:
            matches = find_matches(storage.submissions.view().models, normalized, order=submission_order)
            if matches:
                first = matches[0]
                raise ConflictError(
                    f"'{normalized}' was already submitted by the team ({first.id}, {first.official_status.value}). "
                    "Use allow_duplicate=true to record another submission.",
                    code="already_submitted",
                    normalized_url=normalized,
                    matches=[SubmissionSummary.of(m) for m in matches],
                )
        submission: Submission = storage.submissions.create(payload)  # type: ignore[assignment]
    if submission.candidate_id:
        sync_candidate(storage, submission.candidate_id)
    log_activity(
        storage,
        actor,
        "submission.created",
        "submission",
        submission.id,
        f"{submission.normalized_url} by {submission.submitted_by} at {submission.submitted_at.isoformat()}",
    )
    return submission


def update_submission(
    storage: Storage, submission_id: str, data: SubmissionUpdate, actor: str, expected_updated_at: datetime | None = None
) -> Submission:
    current = get_submission(storage, submission_id)
    return _apply(storage, current, partial_changes(data, Submission), actor, expected_updated_at)


def update_status(storage: Storage, submission_id: str, data: SubmissionStatusUpdate, actor: str) -> Submission:
    current = get_submission(storage, submission_id)
    changes: dict[str, Any] = {
        "official_status": data.official_status,
        "status_updated_at": data.status_updated_at or now(),
    }
    if data.rejection_reason is not None:
        changes["rejection_reason"] = data.rejection_reason
    if data.official_notes is not None:
        changes["official_notes"] = data.official_notes
    return _apply(storage, current, changes, actor)


def delete_submission(storage: Storage, submission_id: str, actor: str) -> None:
    submission = get_submission(storage, submission_id)
    storage.submissions.delete(submission_id)
    if submission.candidate_id:
        sync_candidate(storage, submission.candidate_id)
    log_activity(storage, actor, "submission.deleted", "submission", submission_id, submission.normalized_url)


def sync_candidate(storage: Storage, candidate_id: str) -> None:
    """Derive a candidate's submission fields from its submissions.

    Any Valid submission makes the candidate Valid (earliest Valid timestamp);
    otherwise the latest submission's status applies.
    """
    candidate = storage.candidates.get(candidate_id)
    if candidate is None:
        return
    linked = [s for s in storage.submissions.view().models if s.candidate_id == candidate_id]
    desired = derive_candidate_submission(linked)  # type: ignore[arg-type]
    if any(getattr(candidate, key) != value for key, value in desired.items()):
        storage.candidates.update(candidate_id, desired)


def derive_candidate_submission(linked: Iterable[Submission]) -> dict[str, Any]:
    """The submission fields a candidate should carry, given its linked submissions."""
    linked = list(linked)
    if not linked:
        return {
            "submission_status": SubmissionStatus.NOT_SUBMITTED,
            "submission_timestamp": None,
            "official_rejection_reason": "",
        }
    valid = [s for s in linked if s.official_status is OfficialStatus.VALID]
    chosen = min(valid, key=submission_order) if valid else max(linked, key=submission_order)
    return {
        "submission_status": SubmissionStatus(chosen.official_status.value),
        "submission_timestamp": chosen.submitted_at,
        "official_rejection_reason": chosen.rejection_reason if chosen.official_status is OfficialStatus.REJECTED else "",
    }


# ------------------------------------------------------------------- helpers

def _apply(
    storage: Storage, current: Submission, changes: dict[str, Any], actor: str, expected_updated_at: datetime | None = None
) -> Submission:
    if not changes:
        ensure_unchanged(current.updated_at, expected_updated_at, current)
        return current
    normalized = normalize_url(changes.get("submitted_url", current.submitted_url)).normalized
    if "candidate_id" in changes:
        if changes["candidate_id"]:
            _resolve_candidate(storage, changes["candidate_id"], normalized)
    elif "submitted_url" in changes and normalized != current.normalized_url:
        changes["candidate_id"] = _resolve_candidate(storage, "", normalized)
    status_changed = "official_status" in changes and changes["official_status"] != current.official_status
    if status_changed:
        changes.setdefault("status_updated_at", now())

    with storage.submissions.locked():
        if expected_updated_at is not None:
            fresh = get_submission(storage, current.id)  # check and write under one lock
            ensure_unchanged(fresh.updated_at, expected_updated_at, fresh)
        updated: Submission = storage.submissions.update(current.id, changes)  # type: ignore[assignment]
    for candidate_id in {current.candidate_id, updated.candidate_id} - {""}:
        sync_candidate(storage, candidate_id)

    if status_changed:
        detail = f"{current.official_status.value} -> {updated.official_status.value}"
        if updated.rejection_reason:
            detail += f" ({updated.rejection_reason})"
        log_activity(storage, actor, "submission.status_changed", "submission", updated.id, detail)
    else:
        changed = sorted(k for k in changes if k not in {"updated_at"})
        log_activity(storage, actor, "submission.updated", "submission", updated.id, "Changed: " + ", ".join(changed))
    return updated


def _resolve_candidate(storage: Storage, candidate_id: str, normalized: str) -> str:
    """Validate an explicit candidate link, or auto-link to the first candidate
    with the same normalized URL (empty string when there is none)."""
    if candidate_id:
        candidate = storage.candidates.get(candidate_id)
        if candidate is None:
            raise BusinessRuleError(f"Candidate '{candidate_id}' does not exist.", code="candidate_not_found")
        if candidate.normalized_url != normalized:
            raise BusinessRuleError(
                f"Submitted URL normalizes to '{normalized}' but candidate {candidate_id} is "
                f"'{candidate.normalized_url}'.",
                code="url_mismatch",
            )
        return candidate_id
    matches = find_matches(storage.candidates.view().models, normalized)
    return matches[0].id if matches else ""


# ---------------------------------------------------------------- bulk tools

def bulk_create_submissions(
    storage: Storage,
    urls: list[str],
    submitted_by: str,
    actor: str,
    submitted_at: datetime | None = None,
    allow_duplicate: bool = False,
) -> tuple[list[Submission], list[dict[str, Any]]]:
    """Record many submissions made on the official form in one step.

    Every URL gets the same ``submitted_at`` (default: now). URLs the team
    already submitted are skipped unless ``allow_duplicate``; repeated lines and
    invalid URLs are skipped with a reason. Candidates are auto-linked by
    normalized URL and their submission status is re-derived.
    """
    stamp = submitted_at or now()
    skipped: list[dict[str, Any]] = []
    payloads: list[dict[str, Any]] = []
    candidates = storage.candidates.view().models
    first_candidate: dict[str, str] = {}
    for candidate in sorted(candidates, key=lambda c: (c.created_at, c.id)):
        first_candidate.setdefault(candidate.normalized_url, candidate.id)
    with storage.submissions.locked():
        already: dict[str, Submission] = {}
        for submission in sorted(storage.submissions.view().models, key=submission_order):
            already.setdefault(submission.normalized_url, submission)  # type: ignore[arg-type]
        batch: set[str] = set()
        for url in urls:
            url = url.strip()
            if not url:
                continue
            try:
                normalized = normalize_url(url).normalized
            except ValueError as exc:
                skipped.append({"url": url, "normalized_url": None, "code": "invalid_url", "reason": str(exc), "existing_id": None})
                continue
            if normalized in batch:
                skipped.append({"url": url, "normalized_url": normalized, "code": "repeated", "reason": "Repeated in this list", "existing_id": None})
                continue
            if normalized in already and not allow_duplicate:
                first = already[normalized]
                skipped.append(
                    {
                        "url": url,
                        "normalized_url": normalized,
                        "code": "already_submitted",
                        "reason": f"Already submitted by the team ({first.official_status.value})",
                        "existing_id": first.id,
                    }
                )
                continue
            batch.add(normalized)
            payloads.append(
                {
                    "candidate_id": first_candidate.get(normalized, ""),
                    "submitted_url": url,
                    "submitted_by": submitted_by,
                    "submitted_at": stamp,
                }
            )
        created: list[Submission] = storage.submissions.bulk_create(payloads, reason="bulk-submit") if payloads else []  # type: ignore[assignment]
    sync_candidates(storage, {s.candidate_id for s in created})
    if created:
        log_activity(
            storage, actor, "submission.bulk_created", "submission", created[0].id,
            f"{len(created)} submissions by {submitted_by} at {stamp.isoformat()}: "
            + ", ".join(s.normalized_url for s in created)[:9000],
        )
    return created, skipped


def bulk_set_status(
    storage: Storage,
    urls: list[str],
    official_status: OfficialStatus,
    actor: str,
    rejection_reason: str = "",
) -> tuple[list[Submission], list[dict[str, Any]]]:
    """Apply one official decision to the team's latest submission of each URL."""
    skipped: list[dict[str, Any]] = []
    latest: dict[str, Submission] = {}
    for submission in sorted(storage.submissions.view().models, key=submission_order):
        latest[submission.normalized_url] = submission  # type: ignore[assignment]
    stamp = now()
    changes: dict[str, dict[str, Any]] = {}
    for url in urls:
        url = url.strip()
        if not url:
            continue
        try:
            normalized = normalize_url(url).normalized
        except ValueError as exc:
            skipped.append({"url": url, "normalized_url": None, "code": "invalid_url", "reason": str(exc), "existing_id": None})
            continue
        target = latest.get(normalized)
        if target is None:
            skipped.append({"url": url, "normalized_url": normalized, "code": "not_submitted", "reason": "No recorded submission for this URL", "existing_id": None})
            continue
        if target.id in changes:
            continue
        change: dict[str, Any] = {"official_status": official_status, "status_updated_at": stamp}
        if official_status is OfficialStatus.REJECTED:
            change["rejection_reason"] = rejection_reason
        changes[target.id] = change
    updated: list[Submission] = storage.submissions.update_rows(changes, reason="bulk-status") if changes else []  # type: ignore[assignment]
    sync_candidates(storage, {s.candidate_id for s in updated})
    if updated:
        log_activity(
            storage, actor, "submission.bulk_status", "submission", updated[0].id,
            f"{len(updated)} submissions -> {official_status.value}"
            + (f" ({rejection_reason})" if rejection_reason else "")
            + ": " + ", ".join(s.id for s in updated),
        )
    return updated, skipped


def sync_candidates(storage: Storage, candidate_ids: Iterable[str]) -> None:
    """Re-derive the submission fields of several candidates in one write."""
    ids = {i for i in candidate_ids if i}
    if not ids:
        return
    linked: dict[str, list[Submission]] = {i: [] for i in ids}
    for submission in storage.submissions.view().models:
        if submission.candidate_id in linked:
            linked[submission.candidate_id].append(submission)  # type: ignore[arg-type]
    by_id = {c.id: c for c in storage.candidates.view().models if c.id in ids}
    changes: dict[str, dict[str, Any]] = {}
    for candidate_id, candidate in by_id.items():
        desired = derive_candidate_submission(linked[candidate_id])
        if any(getattr(candidate, key) != value for key, value in desired.items()):
            changes[candidate_id] = desired
    if changes:
        storage.candidates.update_rows(changes, reason="")
