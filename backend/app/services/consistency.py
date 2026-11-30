"""Data consistency checker across all CSV tables."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from app.config import MAX_TEAM_MEMBERS
from app.models.common import now
from app.services.csv_storage import Storage
from app.services.submission_service import derive_candidate_submission
from app.services.url_normalizer import validate_url

Severity = Literal["error", "warning", "info"]

_READ_ISSUE_SEVERITY: dict[str, Severity] = {
    "malformed_row": "error",
    "csv_error": "error",
    "duplicate_id": "error",
    "missing_id": "error",
    "unrecognized_header": "error",
    "duplicate_header": "error",
    "encoding_fallback": "warning",
    "nul_bytes": "warning",
    "short_row": "warning",
    "missing_header": "warning",
    "missing_columns": "info",
}


@dataclass(frozen=True, slots=True)
class ConsistencyIssue:
    severity: Severity
    table: str
    code: str
    message: str
    record_id: str | None = None
    line: int | None = None


@dataclass(slots=True)
class ConsistencyReport:
    checked_at: datetime
    tables: dict[str, int]
    issues: list[ConsistencyIssue] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(issue.severity == "error" for issue in self.issues)

    def counts(self) -> dict[str, int]:
        result = {"error": 0, "warning": 0, "info": 0}
        for issue in self.issues:
            result[issue.severity] += 1
        return result


def check_consistency(storage: Storage) -> ConsistencyReport:
    issues: list[ConsistencyIssue] = []
    tables: dict[str, int] = {}
    frames = {}

    for name, store in storage.stores.items():
        snapshot = store.snapshot()
        frames[name] = snapshot.frame
        tables[name] = len(snapshot.frame)
        for read_issue in snapshot.issues:
            issues.append(
                ConsistencyIssue(
                    severity=_READ_ISSUE_SEVERITY.get(read_issue.kind, "warning"),
                    table=name,
                    code=read_issue.kind,
                    message=read_issue.message,
                    line=read_issue.line,
                )
            )
        _, row_errors = store.parse_all()
        for row_error in row_errors:
            details = "; ".join(f"{e['field']}: {e['message']}" for e in row_error["errors"])
            issues.append(
                ConsistencyIssue(
                    severity="error",
                    table=name,
                    code="invalid_row",
                    message=f"Row fails validation - {details}",
                    record_id=row_error["id"] or None,
                    line=row_error["line"],
                )
            )

    issues.extend(_normalization_issues(frames["candidates"], "candidates", "original_url"))
    issues.extend(_normalization_issues(frames["submissions"], "submissions", "submitted_url"))
    issues.extend(_internal_duplicates(frames["candidates"]))

    candidate_ids = set(frames["candidates"]["id"])
    for table in ("submissions", "evidence"):
        frame = frames[table]
        orphans = frame[(frame["candidate_id"] != "") & ~frame["candidate_id"].isin(candidate_ids)]
        for record_id, candidate_id in zip(orphans["id"], orphans["candidate_id"]):
            issues.append(
                ConsistencyIssue(
                    severity="error",
                    table=table,
                    code="orphan_reference",
                    message=f"References candidate '{candidate_id}', which does not exist.",
                    record_id=record_id or None,
                )
            )

    issues.extend(_submission_status_drift(storage))
    issues.extend(_evidence_files(storage))

    member_count = len(frames["team_members"])
    if member_count > MAX_TEAM_MEMBERS:
        issues.append(
            ConsistencyIssue(
                severity="error",
                table="team_members",
                code="team_limit_exceeded",
                message=f"{member_count} team members recorded; the limit is {MAX_TEAM_MEMBERS}.",
            )
        )

    return ConsistencyReport(checked_at=now(), tables=tables, issues=issues)


def _normalization_issues(frame, table: str, url_column: str) -> list[ConsistencyIssue]:
    issues: list[ConsistencyIssue] = []
    for record_id, raw, stored in zip(frame["id"], frame[url_column], frame["normalized_url"]):
        check = validate_url(raw)
        if check.valid and check.normalized != stored:
            issues.append(
                ConsistencyIssue(
                    severity="warning",
                    table=table,
                    code="normalized_url_mismatch",
                    message=f"Stored normalized URL '{stored}' should be '{check.normalized}'.",
                    record_id=record_id or None,
                )
            )
    return issues


def _submission_status_drift(storage: Storage) -> list[ConsistencyIssue]:
    """Candidates whose stored submission fields disagree with their submissions."""
    by_candidate: dict[str, list] = {}
    for submission in storage.submissions.view().models:
        if submission.candidate_id:
            by_candidate.setdefault(submission.candidate_id, []).append(submission)
    issues: list[ConsistencyIssue] = []
    for candidate in storage.candidates.view().models:
        desired = derive_candidate_submission(by_candidate.get(candidate.id, []))
        if candidate.submission_status != desired["submission_status"] or candidate.submission_timestamp != desired["submission_timestamp"]:
            issues.append(
                ConsistencyIssue(
                    severity="warning",
                    table="candidates",
                    code="submission_status_mismatch",
                    message=(
                        f"Stored submission status '{candidate.submission_status.value}' should be "
                        f"'{desired['submission_status'].value}' according to the submissions table."
                    ),
                    record_id=candidate.id,
                )
            )
    return issues


def _evidence_files(storage: Storage) -> list[ConsistencyIssue]:
    """Stored evidence files that are missing, and folders whose evidence record is gone."""
    issues: list[ConsistencyIssue] = []
    root = storage.settings.data_dir / "evidence_files"
    frame = storage.evidence.view().frame
    for record_id, reference in zip(frame["id"], frame["file_reference"]):
        if reference.startswith("evidence_files/") and not (storage.settings.data_dir / reference).is_file():
            issues.append(
                ConsistencyIssue(
                    severity="warning",
                    table="evidence",
                    code="missing_evidence_file",
                    message=f"Attached file '{reference}' is missing from the data folder.",
                    record_id=record_id or None,
                )
            )
    if root.is_dir():
        known = set(frame["id"])
        orphans = sorted(p.name for p in root.iterdir() if p.is_dir() and p.name not in known and any(p.iterdir()))
        if orphans:
            issues.append(
                ConsistencyIssue(
                    severity="info",
                    table="evidence",
                    code="orphan_evidence_files",
                    message=(
                        f"{len(orphans)} evidence folder(s) have no evidence record (kept on disk after deletion): "
                        + ", ".join(orphans[:20])
                        + ("…" if len(orphans) > 20 else "")
                    ),
                )
            )
    return issues


def _internal_duplicates(frame) -> list[ConsistencyIssue]:
    keys = [validate_url(raw).normalized for raw in frame["original_url"]]
    groups: dict[str, list[str]] = {}
    for record_id, key in zip(frame["id"], keys):
        if key:
            groups.setdefault(key, []).append(record_id)
    return [
        ConsistencyIssue(
            severity="warning",
            table="candidates",
            code="internal_duplicate",
            message=f"'{key}' is recorded {len(ids)} times: {', '.join(ids)} (first: {ids[0]}).",
            record_id=ids[0],
        )
        for key, ids in groups.items()
        if len(ids) > 1
    ]
