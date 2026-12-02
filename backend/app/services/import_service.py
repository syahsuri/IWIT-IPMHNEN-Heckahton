"""Candidate import from CSV/XLSX with a preview step.

``preview`` parses and validates every row with the same rules as the API and
classifies it; nothing is written to the tables. The parsed rows are staged in
``data/.imports/<token>.json``. ``commit`` re-checks duplicates against the
current data and writes all accepted rows in one all-or-nothing bulk insert
(with a backup taken first).
"""

from __future__ import annotations

import json
import re
import secrets
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from app.models.common import now
from app.models.enums import EvidenceQuality, InternalStatus, Priority
from app.schemas.candidates import CandidateCreate
from app.services.activity_service import log_activity
from app.services.candidate_service import require_evidence
from app.services.csv_storage import Storage
from app.services.duplicate_detector import creation_order
from app.services.errors import AppError, BusinessRuleError
from app.services.excel_service import Column, Sheet, csv_bytes, read_table, workbook_bytes
from app.services.url_normalizer import validate_url
from app.utils.atomic import atomic_write_text

MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_IMPORT_ROWS = 5000
STAGING_DIR = ".imports"
STAGING_TTL = timedelta(hours=24)
_TOKEN_RE = re.compile(r"^[0-9a-f]{32}$")

RowStatus = Literal["new", "duplicate_existing", "duplicate_in_file", "invalid"]
STATUSES: tuple[RowStatus, ...] = ("new", "duplicate_existing", "duplicate_in_file", "invalid")

# Header aliases (compared after lowercasing and removing non-alphanumerics).
_ALIASES: dict[str, list[str]] = {
    "original_url": ["originalurl", "url", "website", "websiteurl", "site", "link", "candidateurl", "domain", "address"],
    "category": ["category", "kategori"],
    "discovery_source": ["discoverysource", "source", "foundvia", "sumber"],
    "discovery_date": ["discoverydate", "date", "discovered", "founddate", "tanggal"],
    "researcher": ["researcher", "assignee", "assignedto", "owner", "peneliti"],
    "evidence_url": ["evidenceurl", "sourceurl", "proofurl"],
    "evidence_notes": ["evidencenotes", "evidence"],
    "evidence_quality": ["evidencequality", "quality"],
    "internal_status": ["internalreviewstatus", "internalstatus", "reviewstatus", "status"],
    "priority": ["priority", "prioritas"],
    "reviewer_notes": ["reviewernotes", "notes", "comments", "catatan"],
}
_FIELD_BY_ALIAS = {alias: f for f, aliases in _ALIASES.items() for alias in aliases}
# Columns that appear in IWIT exports but are recalculated, never imported.
_DERIVED = {
    "id",
    "normalizedurl",
    "submissionstatus",
    "submissiontimestamp",
    "officialrejectionreason",
    "createdat",
    "updatedat",
    # written by site checks / the AI assistant, never imported
    "sitestatus",
    "sitecheckedat",
    "sitetitle",
    "sitefinalurl",
    "aicategory",
    "aiverdict",
    "aiconfidence",
    "aisummary",
    "aiassessedat",
}
_ENUMS: dict[str, dict[str, str]] = {
    "internal_status": {s.value.lower(): s.value for s in InternalStatus} | {"ready": "Ready to Submit"},
    "priority": {p.value.lower(): p.value for p in Priority},
    "evidence_quality": {q.value.lower(): q.value for q in EvidenceQuality},
}
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d.%m.%Y")

TEMPLATE_HEADERS = [
    ("Original URL", "Yes", "http(s) URL or bare domain; normalized with the competition rules"),
    ("Category", "No", "Free text, e.g. Gambling"),
    ("Discovery source", "No", "Search engine, advisory, news…"),
    ("Discovery date", "No", "YYYY-MM-DD or DD/MM/YYYY"),
    ("Researcher", "No", "Team member name"),
    ("Evidence URL", "No", "Public source page (http/https)"),
    ("Evidence notes", "No", "What was observed"),
    ("Evidence quality", "No", "Weak, Moderate or Strong"),
    ("Internal review status", "No", "New, Investigating, Needs Evidence, Approved, Ready to Submit or Discarded (Approved/Ready need evidence)"),
    ("Priority", "No", "Low, Medium or High"),
    ("Reviewer notes", "No", "Free text"),
]


@dataclass(slots=True)
class ColumnMapping:
    column: str
    field: str | None
    note: str


@dataclass(slots=True)
class ImportRow:
    row: int
    status: RowStatus
    original_url: str
    normalized_url: str | None
    values: dict[str, str | None]
    errors: list[dict[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    existing_id: str | None = None
    first_row: int | None = None


@dataclass(slots=True)
class ImportPreview:
    token: str
    file_name: str
    sheet: str | None
    total_rows: int
    counts: dict[str, int]
    columns: list[ColumnMapping]
    rows: list[ImportRow]


@dataclass(slots=True)
class ImportResult:
    created: int
    skipped_duplicates: int
    skipped_invalid: int
    created_ids: list[str]
    file_name: str


def _norm(header: str) -> str:
    return re.sub(r"[^a-z0-9]", "", header.lower())


def _map_columns(headers: list[str]) -> tuple[list[ColumnMapping], dict[str, int]]:
    mapping: list[ColumnMapping] = []
    index: dict[str, int] = {}
    for i, header in enumerate(headers):
        key = _norm(header)
        target = _FIELD_BY_ALIAS.get(key)
        if target and target not in index:
            index[target] = i
            mapping.append(ColumnMapping(header, target, "imported"))
        elif target:
            mapping.append(ColumnMapping(header, None, f"ignored: another column already maps to {target}"))
        elif key in _DERIVED:
            mapping.append(ColumnMapping(header, None, "ignored: derived — recalculated by IWIT"))
        else:
            mapping.append(ColumnMapping(header, None, "ignored: unknown column"))
    return mapping, index


def _parse_date(text: str) -> str | None:
    candidate = text.strip().split(" ")[0].split("T")[0]
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(candidate, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def _parse_row(raw: dict[str, str]) -> tuple[dict[str, Any], list[dict[str, str]]]:
    payload: dict[str, Any] = {}
    errors: list[dict[str, str]] = []
    for name, value in raw.items():
        value = value.strip()
        if not value:
            continue
        if name in _ENUMS:
            match = _ENUMS[name].get(value.lower())
            if match is None:
                allowed = ", ".join(sorted(set(_ENUMS[name].values())))
                errors.append({"field": name, "message": f"'{value}' is not allowed. Use one of: {allowed}."})
            else:
                payload[name] = match
        elif name == "discovery_date":
            parsed = _parse_date(value)
            if parsed is None:
                errors.append({"field": name, "message": f"Unrecognized date '{value}'. Use YYYY-MM-DD or DD/MM/YYYY."})
            else:
                payload[name] = parsed
        else:
            payload[name] = value
    if "original_url" not in payload:
        errors.append({"field": "original_url", "message": "URL is required."})
    return payload, errors


def _staging_dir(storage: Storage) -> Path:
    return storage.settings.data_dir / STAGING_DIR


def _cleanup_staging(storage: Storage) -> None:
    folder = _staging_dir(storage)
    if not folder.exists():
        return
    cutoff = datetime.now().timestamp() - STAGING_TTL.total_seconds()
    for path in folder.glob("*.json"):
        if path.stat().st_mtime < cutoff:
            path.unlink(missing_ok=True)


def preview(storage: Storage, file_name: str, content: bytes) -> ImportPreview:
    if len(content) > MAX_IMPORT_BYTES:
        raise AppError(f"Import files are limited to {MAX_IMPORT_BYTES // (1024 * 1024)} MB.", code="file_too_large", status_code=413)
    table = read_table(file_name, content, max_rows=MAX_IMPORT_ROWS)
    columns, index = _map_columns(table.headers)
    if "original_url" not in index:
        raise AppError(
            "No URL column found. Name it 'Original URL', 'URL' or 'Website' (download the template for all columns).",
            code="missing_url_column",
            status_code=422,
        )

    existing: dict[str, str] = {}
    for candidate in sorted(storage.candidates.view().models, key=creation_order):
        existing.setdefault(candidate.normalized_url, candidate.id)
    team = {m.name.strip().casefold() for m in storage.team_members.view().models}

    seen: dict[str, int] = {}
    rows: list[ImportRow] = []
    staged: list[dict[str, Any]] = []
    for row_number, cells in table.rows:
        raw = {name: (cells[i] if i < len(cells) else "") for name, i in index.items()}
        payload, errors = _parse_row(raw)
        model: CandidateCreate | None = None
        try:
            model = CandidateCreate.model_validate(payload)
        except ValidationError as exc:
            reported = {e["field"] for e in errors}
            for err in exc.errors():
                name = str(err["loc"][0]) if err["loc"] else "row"
                if name not in reported:
                    errors.append({"field": name, "message": str(err["msg"]).removeprefix("Value error, ")})
        if model is not None:
            try:
                require_evidence(model.internal_status, model.evidence_url, model.evidence_notes, 0)
            except BusinessRuleError as exc:
                errors.append({"field": "internal_status", "message": exc.message})

        check = validate_url(raw.get("original_url", ""))
        normalized = check.normalized
        warnings: list[str] = []
        researcher = payload.get("researcher", "")
        if researcher and researcher.casefold() not in team:
            warnings.append(f"Researcher '{researcher}' is not a registered team member.")

        result = ImportRow(
            row=row_number,
            status="new",
            original_url=raw.get("original_url", "").strip(),
            normalized_url=normalized,
            values={
                key: (model.model_dump(mode="json").get(key) if model else payload.get(key))
                for key in ("category", "researcher", "internal_status", "priority", "evidence_quality", "discovery_date")
            },
            errors=errors,
            warnings=warnings,
        )
        if errors or model is None or normalized is None:
            result.status = "invalid"
        elif normalized in seen:
            result.status, result.first_row = "duplicate_in_file", seen[normalized]
        elif normalized in existing:
            result.status, result.existing_id = "duplicate_existing", existing[normalized]
        if result.status != "invalid":
            seen.setdefault(normalized, row_number)  # type: ignore[arg-type]
            staged.append({"row": row_number, "status": result.status, "normalized_url": normalized, "payload": model.model_dump(mode="json")})  # type: ignore[union-attr]
        rows.append(result)

    _cleanup_staging(storage)
    token = secrets.token_hex(16)
    atomic_write_text(
        _staging_dir(storage) / f"{token}.json",
        json.dumps({"token": token, "file_name": file_name, "created_at": now().isoformat(), "rows": staged, "invalid": sum(r.status == "invalid" for r in rows)}),
    )
    counts = {status: sum(r.status == status for r in rows) for status in STATUSES}
    return ImportPreview(token, file_name, table.sheet, len(rows), counts, columns, rows)


def commit(storage: Storage, token: str, include_duplicates: bool, actor: str) -> ImportResult:
    missing = AppError("This import preview has expired or was already used. Upload the file again.", code="import_not_found", status_code=404)
    if not _TOKEN_RE.match(token or ""):
        raise missing
    path = _staging_dir(storage) / f"{token}.json"
    if not path.is_file():
        raise missing
    staged = json.loads(path.read_text(encoding="utf-8"))

    with storage.candidates.locked():
        current = {c.normalized_url for c in storage.candidates.view().models}
        accepted: list[dict[str, Any]] = []
        skipped_duplicates = 0
        for row in staged["rows"]:
            status = row["status"]
            if status == "new" and row["normalized_url"] in current:
                status = "duplicate_existing"  # recorded by someone after the preview
            if status == "new" or include_duplicates:
                accepted.append(row["payload"])
            else:
                skipped_duplicates += 1
        created = storage.candidates.bulk_create(accepted, reason="import") if accepted else []
    path.unlink(missing_ok=True)

    log_activity(
        storage,
        actor,
        "candidate.imported",
        "candidate",
        "",
        f"{len(created)} created from {staged['file_name']}; {skipped_duplicates} duplicates skipped; "
        f"{staged['invalid']} invalid rows skipped",
    )
    return ImportResult(
        created=len(created),
        skipped_duplicates=skipped_duplicates,
        skipped_invalid=staged["invalid"],
        created_ids=[c.id for c in created][:200],
        file_name=staged["file_name"],
    )


def template(storage: Storage, fmt: Literal["csv", "xlsx"]) -> bytes:
    sheet = Sheet("Candidates", [Column(h, wrap=h.endswith("notes")) for h, _, _ in TEMPLATE_HEADERS], [])
    if fmt == "csv":
        return csv_bytes(sheet, storage.settings.tz)
    instructions = Sheet(
        "Instructions",
        [Column("Column"), Column("Required"), Column("Format / allowed values", wrap=True)],
        [list(row) for row in TEMPLATE_HEADERS],
    )
    return workbook_bytes([sheet, instructions], storage.settings.tz)
