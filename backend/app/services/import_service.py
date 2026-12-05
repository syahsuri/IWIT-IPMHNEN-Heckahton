"""Candidate import from CSV/XLSX with a preview step.

``preview`` parses and validates every row with the same rules as the API and
classifies it; nothing is written to the tables. The parsed rows are staged in
``data/.imports/<token>.json``. ``commit`` re-checks duplicates against the
current data and writes all accepted rows in one all-or-nothing bulk insert
(with a backup taken first).

**Merging a teammate's export.** Each team member runs IWIT on their own
laptop; they exchange the *Full candidate dataset* export and import each
other's file. For a URL both already have, :func:`merge_changes` brings over
what is new instead of skipping the row:

* empty fields are filled; when both sides have a different value, the side
  edited more recently (``Updated at``) wins;
* a decided review status is never replaced by ``New``; between two decisions
  the more recent edit wins (and Approved / Ready still need evidence);
* the latest site check and AI assessment are taken by their own timestamps.

``updated_at`` keeps the original edit time, so the same files can be
exchanged again and again in both directions without ping-pong.
"""

from __future__ import annotations

import json
import re
import secrets
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import ValidationError

from app.models.candidate import Candidate
from app.models.common import now
from app.models.enums import AIVerdict, EvidenceQuality, InternalStatus, Priority, SiteStatus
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

RowStatus = Literal["new", "update", "duplicate_existing", "duplicate_in_file", "invalid"]
STATUSES: tuple[RowStatus, ...] = ("new", "update", "duplicate_existing", "duplicate_in_file", "invalid")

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
# Columns of IWIT exports used only to merge a teammate's data: the latest site
# check / AI assessment and the time of the last edit.
_SYSTEM_ALIASES: dict[str, list[str]] = {
    "site_status": ["sitestatus"],
    "site_checked_at": ["sitecheckedat"],
    "site_title": ["sitetitle"],
    "site_final_url": ["sitefinalurl"],
    "ai_category": ["aicategory"],
    "ai_verdict": ["aiverdict"],
    "ai_confidence": ["aiconfidence"],
    "ai_summary": ["aisummary"],
    "ai_assessed_at": ["aiassessedat"],
    "updated_at": ["updatedat", "lastupdated"],
}
_FIELD_BY_ALIAS = {alias: f for f, aliases in (_ALIASES | _SYSTEM_ALIASES).items() for alias in aliases}
# Columns that appear in IWIT exports but are recalculated, never imported.
_DERIVED = {
    "id",
    "normalizedurl",
    "domain",
    "submissionstatus",
    "submissiontimestamp",
    "officialrejectionreason",
    "createdat",
}

HUMAN_FIELDS = (
    "category", "discovery_source", "discovery_date", "researcher", "evidence_url",
    "evidence_notes", "evidence_quality", "priority", "reviewer_notes",
)
SITE_FIELDS = ("site_status", "site_checked_at", "site_title", "site_final_url")
AI_FIELDS = ("ai_category", "ai_verdict", "ai_confidence", "ai_summary", "ai_assessed_at")
_TEXT_LIMITS = {"site_title": 300, "site_final_url": 2000, "ai_category": 100, "ai_summary": 2000}
_DATETIME_FORMATS = ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M")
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
    changes: list[dict[str, str]] = field(default_factory=list)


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
    updated: int = 0
    unchanged: int = 0
    updated_ids: list[str] = field(default_factory=list)


def _norm(header: str) -> str:
    # Export headers carry the timezone: "Updated at (Asia/Jakarta)".
    return re.sub(r"[^a-z0-9]", "", re.sub(r"\([^)]*\)\s*$", "", header).lower())


def _map_columns(headers: list[str]) -> tuple[list[ColumnMapping], dict[str, int]]:
    mapping: list[ColumnMapping] = []
    index: dict[str, int] = {}
    for i, header in enumerate(headers):
        key = _norm(header)
        target = _FIELD_BY_ALIAS.get(key)
        if target and target not in index:
            index[target] = i
            mapping.append(ColumnMapping(header, target, "used to merge" if target in _SYSTEM_ALIASES else "imported"))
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


def _parse_datetime(text: str) -> datetime | None:
    text = text.strip()
    try:
        value = datetime.fromisoformat(text)
    except ValueError:
        value = None
        for fmt in _DATETIME_FORMATS:
            try:
                value = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if value is None:
        return None
    if value.tzinfo is None:
        from app.config import get_settings

        value = value.replace(tzinfo=get_settings().tz)
    return value


def _parse_system(raw: dict[str, str]) -> tuple[dict[str, Any], list[str]]:
    """Site check / AI / last-edit columns of an IWIT export. Bad values are dropped with a warning."""
    extras: dict[str, Any] = {}
    warnings: list[str] = []
    for name, value in raw.items():
        value = value.strip()
        if not value:
            continue
        if name == "site_status":
            match = next((s.value for s in SiteStatus if s.value.lower() == value.lower()), None)
        elif name == "ai_verdict":
            match = next((v.value for v in AIVerdict if v.value.lower() == value.lower()), None)
        elif name == "ai_confidence":
            match = int(float(value)) if re.fullmatch(r"\d{1,3}(\.\d+)?", value) and float(value) <= 100 else None
        elif name.endswith("_at"):
            parsed = _parse_datetime(value)
            match = parsed.isoformat() if parsed else None
        else:
            match = value[: _TEXT_LIMITS.get(name, 2000)]
        if match is None:
            warnings.append(f"Ignored {name.replace('_', ' ')} '{value}'.")
        else:
            extras[name] = match
    return extras, warnings


def _dt(value: Any) -> datetime | None:
    if value in (None, ""):
        return None
    return value if isinstance(value, datetime) else datetime.fromisoformat(str(value))


def _blank(name: str, value: Any) -> bool:
    return value in (None, "") or (name == "category" and value == "Uncategorized")


def merge_changes(
    local: Candidate, payload: dict[str, Any], provided: set[str], extras: dict[str, Any], evidence_records: int = 0
) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """What a file row adds to an existing candidate (see the module docstring).

    ``payload`` is the row's validated ``CandidateCreate`` (JSON mode), ``provided``
    the fields that had a value in the file, ``extras`` its site / AI / updated_at
    columns. Returns the storage changes and a readable diff.
    """
    current = local.model_dump(mode="json")
    file_updated = _dt(extras.get("updated_at"))
    file_newer = file_updated is not None and file_updated > local.updated_at
    changes: dict[str, Any] = {}
    diff: list[dict[str, str]] = []

    def take(name: str, value: Any) -> None:
        changes[name] = value
        diff.append({"field": name, "old": "" if current.get(name) is None else str(current.get(name)), "new": "" if value is None else str(value)})

    for name in HUMAN_FIELDS:
        new, old = payload.get(name), current.get(name)
        if name not in provided or _blank(name, new) or new == old:
            continue
        if _blank(name, old) or file_newer:
            take(name, new)

    status_new, status_old = payload.get("internal_status"), current.get("internal_status")
    if "internal_status" in provided and status_new and status_new != status_old:
        if status_old == InternalStatus.NEW.value or (status_new != InternalStatus.NEW.value and file_newer):
            merged = {**current, **changes}
            try:
                require_evidence(status_new, merged.get("evidence_url") or "", merged.get("evidence_notes") or "", evidence_records)
            except BusinessRuleError:
                pass  # no evidence on either side: keep the local status
            else:
                take("internal_status", status_new)
    human_changed = bool(changes)

    for stamp, group, label in (("site_checked_at", SITE_FIELDS, "site_status"), ("ai_assessed_at", AI_FIELDS, "ai_verdict")):
        theirs, ours = _dt(extras.get(stamp)), getattr(local, stamp)
        if theirs is None or not extras.get(label) or (ours is not None and theirs <= ours):
            continue
        for name in group:
            changes[name] = extras.get(name, None if name in ("ai_confidence", "site_status", "ai_verdict") else "")
        diff.append({"field": label, "old": str(current.get(label) or ""), "new": str(extras[label])})

    if changes:
        if human_changed:
            changes["updated_at"] = max(local.updated_at, file_updated) if file_updated else now()
        else:
            changes["updated_at"] = local.updated_at  # only advisory data arrived: not an edit
    return changes, diff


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

    existing: dict[str, Candidate] = {}
    for candidate in sorted(storage.candidates.view().models, key=creation_order):
        existing.setdefault(candidate.normalized_url, candidate)  # type: ignore[arg-type]
    evidence_counts = _evidence_counts(storage)
    team = {m.name.strip().casefold() for m in storage.team_members.view().models}

    seen: dict[str, int] = {}
    rows: list[ImportRow] = []
    staged: list[dict[str, Any]] = []
    for row_number, cells in table.rows:
        cells_by_field = {name: (cells[i] if i < len(cells) else "") for name, i in index.items()}
        raw = {name: value for name, value in cells_by_field.items() if name not in _SYSTEM_ALIASES}
        extras, system_warnings = _parse_system({n: v for n, v in cells_by_field.items() if n in _SYSTEM_ALIASES})
        provided = sorted(name for name, value in raw.items() if value.strip() and name != "original_url")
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
        warnings: list[str] = list(system_warnings)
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
            local = existing[normalized]
            result.status, result.existing_id = "duplicate_existing", local.id
            _, result.changes = merge_changes(local, model.model_dump(mode="json"), set(provided), extras, evidence_counts[local.id])  # type: ignore[union-attr]
            if result.changes:
                result.status = "update"
        if result.status != "invalid":
            seen.setdefault(normalized, row_number)  # type: ignore[arg-type]
            staged.append({
                "row": row_number, "status": result.status, "normalized_url": normalized,
                "payload": model.model_dump(mode="json"), "extras": extras, "provided": provided,  # type: ignore[union-attr]
            })
        rows.append(result)

    _cleanup_staging(storage)
    token = secrets.token_hex(16)
    atomic_write_text(
        _staging_dir(storage) / f"{token}.json",
        json.dumps({"token": token, "file_name": file_name, "created_at": now().isoformat(), "rows": staged, "invalid": sum(r.status == "invalid" for r in rows)}),
    )
    counts = {status: sum(r.status == status for r in rows) for status in STATUSES}
    return ImportPreview(token, file_name, table.sheet, len(rows), counts, columns, rows)


def _evidence_counts(storage: Storage) -> Counter[str]:
    return Counter(e.candidate_id for e in storage.evidence.view().models)  # type: ignore[attr-defined]


def _new_record(row: dict[str, Any]) -> dict[str, Any]:
    """Payload of a created candidate: the row plus its site / AI data and original edit time."""
    extras = dict(row.get("extras") or {})
    record = {**row["payload"], **{k: v for k, v in extras.items() if k != "updated_at"}}
    if extras.get("updated_at"):
        record["updated_at"] = extras["updated_at"]
    return record


def commit(storage: Storage, token: str, include_duplicates: bool, actor: str, update_existing: bool = False) -> ImportResult:
    missing = AppError("This import preview has expired or was already used. Upload the file again.", code="import_not_found", status_code=404)
    if not _TOKEN_RE.match(token or ""):
        raise missing
    path = _staging_dir(storage) / f"{token}.json"
    if not path.is_file():
        raise missing
    staged = json.loads(path.read_text(encoding="utf-8"))

    with storage.candidates.locked():
        current: dict[str, Candidate] = {}
        for candidate in sorted(storage.candidates.view().models, key=creation_order):
            current.setdefault(candidate.normalized_url, candidate)  # type: ignore[arg-type]
        evidence_counts = _evidence_counts(storage)
        accepted: list[dict[str, Any]] = []
        updates: dict[str, dict[str, Any]] = {}
        skipped_duplicates = unchanged = 0
        for row in staged["rows"]:
            status = row["status"]
            local = current.get(row["normalized_url"])
            if status == "new" and local is not None:
                status = "duplicate_existing"  # recorded by someone after the preview
            if status == "new":
                accepted.append(_new_record(row))
            elif status in ("update", "duplicate_existing") and local is not None and update_existing:
                changes, _ = merge_changes(
                    local, row["payload"], set(row.get("provided") or ()), row.get("extras") or {}, evidence_counts[local.id]
                )
                if changes and local.id not in updates:
                    updates[local.id] = changes
                else:
                    unchanged += 1
            elif include_duplicates:
                accepted.append(_new_record(row))
            else:
                skipped_duplicates += 1
        updated = storage.candidates.update_rows(updates, reason="import-merge") if updates else []
        created = storage.candidates.bulk_create(accepted, reason="import") if accepted else []
    path.unlink(missing_ok=True)

    log_activity(
        storage,
        actor,
        "candidate.imported",
        "candidate",
        "",
        f"{len(created)} created, {len(updated)} updated from {staged['file_name']}; "
        f"{unchanged} already up to date; {skipped_duplicates} duplicates skipped; {staged['invalid']} invalid rows skipped",
    )
    return ImportResult(
        created=len(created),
        skipped_duplicates=skipped_duplicates,
        skipped_invalid=staged["invalid"],
        created_ids=[c.id for c in created][:200],
        file_name=staged["file_name"],
        updated=len(updated),
        unchanged=unchanged,
        updated_ids=[c.id for c in updated][:200],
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
