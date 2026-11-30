"""Data repairs for issues reported by the consistency checker.

Each repair touches only the records that need it, takes a backup first (reason
``repair``) and writes each table once (all-or-nothing). Nothing is deleted.
"""

from __future__ import annotations

from typing import Literal

from app.services.activity_service import log_activity
from app.services.csv_storage import Storage
from app.services.submission_service import derive_candidate_submission
from app.services.url_normalizer import validate_url

RepairAction = Literal["normalized_urls", "submission_status"]

REPAIRS: dict[str, str] = {
    "normalized_urls": "Recalculate normalized URLs and domains from the original URLs (fixes hand edits).",
    "submission_status": "Re-derive each candidate's submission status from the submissions table.",
}


def _normalized_urls(storage: Storage) -> int:
    changed = 0
    for store, url_field, extra in (
        (storage.candidates, "original_url", "domain"),
        (storage.submissions, "submitted_url", None),
    ):
        frame = store.view().frame
        stale: dict[str, dict] = {}
        for _, row in frame.iterrows():
            check = validate_url(row[url_field])
            if not check.valid:
                continue
            if row["normalized_url"] != check.normalized or (extra and row[extra] != check.domain):
                stale[row["id"]] = {}  # re-validating recomputes the derived fields
        if stale:
            store.update_rows(stale, reason="repair")
            changed += len(stale)
    return changed


def _submission_status(storage: Storage) -> int:
    by_candidate: dict[str, list] = {}
    for submission in storage.submissions.view().models:
        if submission.candidate_id:
            by_candidate.setdefault(submission.candidate_id, []).append(submission)
    changes: dict[str, dict] = {}
    for candidate in storage.candidates.view().models:
        desired = derive_candidate_submission(by_candidate.get(candidate.id, []))
        if any(getattr(candidate, key) != value for key, value in desired.items()):
            changes[candidate.id] = desired
    if changes:
        storage.candidates.update_rows(changes, reason="repair")
    return len(changes)


_HANDLERS = {"normalized_urls": _normalized_urls, "submission_status": _submission_status}


def run_repairs(storage: Storage, actions: list[RepairAction], actor: str) -> dict[str, int]:
    results = {action: _HANDLERS[action](storage) for action in dict.fromkeys(actions)}
    if any(results.values()):
        details = ", ".join(f"{action}: {count} record(s)" for action, count in results.items())
        log_activity(storage, actor, "system.repair", "system", "", details)
    return results
