"""Downloadable reports (CSV and XLSX). All data comes from the CSV tables."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Literal

from app.models.candidate import Candidate
from app.models.common import now
from app.models.enums import OfficialStatus
from app.models.submission import Submission
from app.services import candidate_service
from app.services.csv_storage import Storage
from app.services.duplicate_detector import duplicate_groups
from app.services.errors import AppError, RecordNotFoundError
from app.services.excel_service import Column, Sheet, Typed, csv_bytes, workbook_bytes
from app.services.scoring_engine import ScoreSummary, compute_score
from app.services.team_service import performance

Format = Literal["csv", "xlsx"]
XLSX_MEDIA = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
CSV_MEDIA = "text/csv; charset=utf-8"

# Candidate columns in export order: (field, header). Headers double as import aliases.
CANDIDATE_COLUMNS: list[tuple[str, str]] = [
    ("id", "ID"),
    ("original_url", "Original URL"),
    ("normalized_url", "Normalized URL"),
    ("domain", "Domain"),
    ("category", "Category"),
    ("discovery_source", "Discovery source"),
    ("discovery_date", "Discovery date"),
    ("researcher", "Researcher"),
    ("evidence_url", "Evidence URL"),
    ("evidence_notes", "Evidence notes"),
    ("evidence_quality", "Evidence quality"),
    ("internal_status", "Internal review status"),
    ("priority", "Priority"),
    ("submission_status", "Submission status"),
    ("submission_timestamp", "Submission timestamp"),
    ("official_rejection_reason", "Official rejection reason"),
    ("reviewer_notes", "Reviewer notes"),
    ("site_status", "Site status"),
    ("site_checked_at", "Site checked at"),
    ("site_title", "Site title"),
    ("site_final_url", "Site final URL"),
    ("ai_category", "AI category"),
    ("ai_verdict", "AI verdict"),
    ("ai_confidence", "AI confidence"),
    ("ai_summary", "AI summary"),
    ("ai_assessed_at", "AI assessed at"),
    ("created_at", "Created at"),
    ("updated_at", "Updated at"),
]
_DATETIME_FIELDS = {"submission_timestamp", "created_at", "updated_at", "site_checked_at", "ai_assessed_at"}
_WRAP_FIELDS = {"evidence_notes", "reviewer_notes", "official_rejection_reason", "ai_summary"}


@dataclass(frozen=True, slots=True)
class ReportInfo:
    key: str
    title: str
    description: str
    group: str
    formats: tuple[Format, ...] = ("csv", "xlsx")


@dataclass(frozen=True, slots=True)
class ReportFile:
    content: bytes
    media_type: str
    filename: str


class _Context:
    """Data shared by report builders (loaded once per request)."""

    def __init__(self, storage: Storage, filters: dict[str, Any]) -> None:
        self.storage = storage
        self.tz_name = storage.settings.timezone
        self.filters = filters
        self.submissions: list[Submission] = sorted(
            storage.submissions.view().models, key=lambda s: (s.submitted_at, s.id)  # type: ignore[arg-type]
        )
        self.candidates_all: list[Candidate] = storage.candidates.view().models  # type: ignore[assignment]
        self.score: ScoreSummary = compute_score(self.submissions)

    def ts(self, label: str) -> str:
        return f"{label} ({self.tz_name})"


# ----------------------------------------------------------------- builders

def _candidates_sheet(ctx: _Context) -> Sheet:
    rows = candidate_service.filtered_candidates(ctx.storage, **ctx.filters)
    columns = [
        Column(
            ctx.ts(header) if field in _DATETIME_FIELDS else header,
            kind="datetime" if field in _DATETIME_FIELDS else "date" if field == "discovery_date" else "text",
            wrap=field in _WRAP_FIELDS,
        )
        for field, header in CANDIDATE_COLUMNS
    ]
    return Sheet("Candidates", columns, [[getattr(c, field) for field, _ in CANDIDATE_COLUMNS] for c in rows])


def _submissions_sheet(ctx: _Context, status: OfficialStatus | None, title: str) -> Sheet:
    counted = set(ctx.score.counted_submission_ids)
    rows = [s for s in ctx.submissions if status is None or s.official_status is status]
    columns = [
        Column("ID"),
        Column("Submitted URL"),
        Column("Normalized URL"),
        Column("Candidate ID"),
        Column("Submitted by"),
        Column(ctx.ts("Submitted at"), kind="datetime"),
        Column("Official status"),
        Column(ctx.ts("Status updated at"), kind="datetime"),
        Column("Rejection reason", wrap=True),
        Column("Official notes", wrap=True),
        Column("Points awarded", kind="int"),
    ]
    return Sheet(
        title,
        columns,
        [
            [
                s.id,
                s.submitted_url,
                s.normalized_url,
                s.candidate_id,
                s.submitted_by,
                s.submitted_at,
                s.official_status.value,
                s.status_updated_at,
                s.rejection_reason,
                s.official_notes,
                1 if s.id in counted else 0,
            ]
            for s in rows
        ],
    )


def _internal_duplicates_sheet(ctx: _Context) -> Sheet:
    columns = [
        Column("Normalized URL"),
        Column("Group size", kind="int"),
        Column("Record ID"),
        Column("First recorded"),
        Column("Original URL"),
        Column("Researcher"),
        Column("Category"),
        Column("Internal review status"),
        Column("Submission status"),
        Column(ctx.ts("Created at"), kind="datetime"),
    ]
    rows: list[list[Any]] = []
    for group in duplicate_groups(ctx.candidates_all):
        for record in group.records:
            rows.append(
                [
                    group.normalized_url,
                    len(group.records),
                    record.id,
                    "Yes" if record.id == group.first_record_id else "No",
                    record.original_url,
                    record.researcher,
                    record.category,
                    record.internal_status.value,
                    record.submission_status.value,
                    record.created_at,
                ]
            )
    return Sheet("Internal duplicates", columns, rows)


def _performance_sheet(ctx: _Context, title: str = "Performance") -> Sheet:
    members = {m.id: m for m in ctx.storage.team_members.view().models}
    columns = [
        Column("Name"),
        Column("Team member"),
        Column("Role"),
        Column("Assigned category"),
        Column("Candidates", kind="int"),
        Column("Submissions", kind="int"),
        Column("Valid", kind="int"),
        Column("Pending", kind="int"),
        Column("Rejected", kind="int"),
        Column("External duplicate", kind="int"),
        Column("Points", kind="int"),
    ]
    rows = []
    for row in performance(ctx.storage, ctx.candidates_all, ctx.submissions, ctx.score):
        member = members.get(row.member_id or "")
        s = row.stats
        rows.append(
            [
                row.name,
                "Yes" if row.is_member else "No",
                member.role if member else "",
                member.assigned_category if member else "",
                s.candidates,
                s.submissions,
                s.valid,
                s.pending,
                s.rejected,
                s.duplicate,
                s.points,
            ]
        )
    return Sheet(title, columns, rows)


def _summary_sheet(ctx: _Context) -> Sheet:
    score, last = ctx.score, ctx.score.last_valid_submission
    rows: list[list[Any]] = [
        ["Confirmed points", Typed(score.total_points, "int")],
        ["Valid entries", Typed(score.valid, "int")],
        ["Pending", Typed(score.pending, "int")],
        ["Rejected", Typed(score.rejected, "int")],
        ["External duplicate", Typed(score.duplicate, "int")],
        ["Total submissions", Typed(score.total_submissions, "int")],
        ["Validation success rate", Typed(score.validation_success_rate, "percent")],
        ["Valid records not counted (URL already scored)", Typed(score.duplicate_valid_records, "int")],
        ["Final point submission ID", last.id if last else ""],
        ["Final point URL", last.normalized_url if last else ""],
        ["Final point submitted at", Typed(last.submitted_at if last else None, "datetime")],
        ["Final point submitted by", last.submitted_by if last else ""],
        ["Timezone", ctx.tz_name],
        ["Generated at", Typed(now(), "datetime")],
        [
            "Scoring rule",
            "Only officially Valid entries score (one point per normalized URL). Tie-break reference is the "
            "submission time of the entry that produced the final point, not the review time.",
        ],
    ]
    return Sheet("Summary", [Column("Metric"), Column("Value", wrap=True)], rows)


def _chronology_sheet(ctx: _Context) -> Sheet:
    final_id = ctx.score.last_valid_submission.id if ctx.score.last_valid_submission else None
    columns = [
        Column("#", kind="int"),
        Column("Submission ID"),
        Column(ctx.ts("Submitted at"), kind="datetime"),
        Column("Normalized URL"),
        Column("Submitted by"),
        Column("Official status"),
        Column(ctx.ts("Status updated at"), kind="datetime"),
        Column("Points awarded", kind="int"),
        Column("Cumulative points", kind="int"),
        Column("Final point"),
    ]
    rows = [
        [
            i,
            e.id,
            e.submitted_at,
            e.normalized_url,
            e.submitted_by,
            e.official_status.value,
            e.status_updated_at,
            e.points_awarded,
            e.cumulative_points,
            "Yes" if e.id == final_id else "",
        ]
        for i, e in enumerate(ctx.score.chronology, start=1)
    ]
    return Sheet("Chronology", columns, rows)


Builder = Callable[[_Context], list[Sheet]]

_BUILDERS: dict[str, tuple[ReportInfo, Builder]] = {
    "candidates": (
        ReportInfo("candidates", "Full candidate dataset", "Every candidate with all fields (respects list filters).", "Candidates"),
        lambda c: [_candidates_sheet(c)],
    ),
    "internal-duplicates": (
        ReportInfo("internal-duplicates", "Internal duplicates", "Normalized URLs recorded more than once by the team; first record marked.", "Candidates"),
        lambda c: [_internal_duplicates_sheet(c)],
    ),
    "submissions": (
        ReportInfo("submissions", "All submissions", "Every recorded submission in submission-time order.", "Submissions"),
        lambda c: [_submissions_sheet(c, None, "Submissions")],
    ),
    "submissions-valid": (
        ReportInfo("submissions-valid", "Valid submissions", "Entries accepted by the organizers (these score).", "Submissions"),
        lambda c: [_submissions_sheet(c, OfficialStatus.VALID, "Valid")],
    ),
    "submissions-pending": (
        ReportInfo("submissions-pending", "Pending submissions", "Entries still awaiting an official decision.", "Submissions"),
        lambda c: [_submissions_sheet(c, OfficialStatus.PENDING, "Pending")],
    ),
    "submissions-rejected": (
        ReportInfo("submissions-rejected", "Rejected submissions", "Entries rejected by the organizers, with reasons.", "Submissions"),
        lambda c: [_submissions_sheet(c, OfficialStatus.REJECTED, "Rejected")],
    ),
    "submissions-duplicate": (
        ReportInfo("submissions-duplicate", "External duplicate submissions", "Entries the official platform marked as already claimed.", "Submissions"),
        lambda c: [_submissions_sheet(c, OfficialStatus.DUPLICATE, "External duplicate")],
    ),
    "performance": (
        ReportInfo("performance", "Researcher performance", "Candidates, submissions, outcomes and points per person.", "Team & scoring"),
        lambda c: [_performance_sheet(c)],
    ),
    "scoring": (
        ReportInfo("scoring", "Competition scoring summary", "Points, outcome counts, final-point reference, chronology and per-member points.", "Team & scoring"),
        lambda c: [_summary_sheet(c), _chronology_sheet(c), _performance_sheet(c, "By member")],
    ),
    "workbook": (
        ReportInfo("workbook", "Complete workbook", "All of the above in one Excel file, one sheet each.", "Team & scoring", ("xlsx",)),
        lambda c: [
            _candidates_sheet(c),
            _submissions_sheet(c, None, "Submissions"),
            _internal_duplicates_sheet(c),
            _performance_sheet(c),
            _summary_sheet(c),
            _chronology_sheet(c),
        ],
    ),
}


def catalog() -> list[ReportInfo]:
    return [info for info, _ in _BUILDERS.values()]


def build_report(storage: Storage, key: str, fmt: Format, filters: dict[str, Any] | None = None) -> ReportFile:
    entry = _BUILDERS.get(key)
    if entry is None:
        raise RecordNotFoundError(f"Unknown report '{key}'.")
    info, builder = entry
    if fmt not in info.formats:
        raise AppError(
            f"'{info.title}' is available as {', '.join(info.formats).upper()} only.", code="unsupported_format", status_code=422
        )
    sheets = builder(_Context(storage, {k: v for k, v in (filters or {}).items() if v not in (None, [], "", False)}))
    stamp = now().strftime("%Y%m%d-%H%M")
    tz = storage.settings.tz
    if fmt == "xlsx":
        return ReportFile(workbook_bytes(sheets, tz), XLSX_MEDIA, f"iwit-{key}-{stamp}.xlsx")
    return ReportFile(csv_bytes(sheets[0], tz), CSV_MEDIA, f"iwit-{key}-{stamp}.csv")

