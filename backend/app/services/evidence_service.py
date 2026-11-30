"""Evidence records and locally stored evidence files (screenshots, PDFs, notes).

Files are kept under ``data/evidence_files/<evidence id>/`` and only served
from there; a manually typed ``file_reference`` is never resolved elsewhere.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from app.models.common import now
from app.models.evidence import Evidence
from app.schemas.common import partial_changes
from app.schemas.evidence import EvidenceCreate, EvidenceUpdate
from app.services.activity_service import log_activity
from app.services.csv_storage import Storage
from app.services.errors import AppError, BusinessRuleError, RecordNotFoundError, StorageError
from app.utils.atomic import atomic_write_bytes

EVIDENCE_DIR = "evidence_files"
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
ALLOWED_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    ".txt": "text/plain; charset=utf-8",
}
INLINE_TYPES = {".png", ".jpg", ".jpeg", ".webp", ".gif"}


@dataclass(frozen=True, slots=True)
class StoredFile:
    path: Path
    media_type: str
    download_name: str
    inline: bool


def _require_candidate(storage: Storage, candidate_id: str) -> None:
    if storage.candidates.get_row(candidate_id) is None:
        raise RecordNotFoundError(f"No candidate with id '{candidate_id}'.")


def get_evidence(storage: Storage, evidence_id: str) -> Evidence:
    evidence = storage.evidence.get(evidence_id)
    if evidence is None:
        raise RecordNotFoundError(f"No evidence with id '{evidence_id}'.")
    return evidence  # type: ignore[return-value]


def list_for_candidate(storage: Storage, candidate_id: str) -> list[Evidence]:
    _require_candidate(storage, candidate_id)
    items = [e for e in storage.evidence.view().models if e.candidate_id == candidate_id]
    return sorted(items, key=lambda e: (e.discovered_at, e.id))  # type: ignore[arg-type, return-value]


def create_evidence(storage: Storage, candidate_id: str, data: EvidenceCreate, actor: str) -> Evidence:
    _require_candidate(storage, candidate_id)
    payload = data.model_dump()
    payload["candidate_id"] = candidate_id
    if payload["discovered_at"] is None:
        payload.pop("discovered_at")
    evidence: Evidence = storage.evidence.create(payload)  # type: ignore[assignment]
    log_activity(storage, actor, "evidence.created", "evidence", evidence.id, f"For {candidate_id}: {evidence.description[:200]}")
    return evidence


def update_evidence(storage: Storage, evidence_id: str, data: EvidenceUpdate, actor: str) -> Evidence:
    get_evidence(storage, evidence_id)
    changes = partial_changes(data, Evidence)
    evidence: Evidence = storage.evidence.update(evidence_id, changes)  # type: ignore[assignment]
    log_activity(storage, actor, "evidence.updated", "evidence", evidence_id, "Changed: " + ", ".join(sorted(changes)))
    return evidence


def delete_evidence(storage: Storage, evidence_id: str, actor: str) -> None:
    evidence = get_evidence(storage, evidence_id)
    storage.evidence.delete(evidence_id)
    log_activity(storage, actor, "evidence.deleted", "evidence", evidence_id, f"For {evidence.candidate_id}")


def store_file(storage: Storage, evidence_id: str, filename: str, content: bytes, actor: str) -> Evidence:
    evidence = get_evidence(storage, evidence_id)
    suffix = Path(filename or "").suffix.lower()
    if suffix not in ALLOWED_TYPES:
        raise BusinessRuleError(
            f"Unsupported file type '{suffix or filename}'. Allowed: {', '.join(sorted(ALLOWED_TYPES))}.",
            code="unsupported_file_type",
        )
    if len(content) > MAX_UPLOAD_BYTES:
        raise AppError(
            f"File is larger than {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.", code="file_too_large", status_code=413
        )
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(filename).stem).strip("-.")[:80] or "file"
    reference = f"{EVIDENCE_DIR}/{evidence.id}/{now().strftime('%Y%m%dT%H%M%S')}_{stem}{suffix}"
    try:
        atomic_write_bytes(storage.settings.data_dir / reference, content)
    except OSError as exc:
        raise StorageError(f"Could not save evidence file: {exc}") from exc
    updated: Evidence = storage.evidence.update(evidence_id, {"file_reference": reference})  # type: ignore[assignment]
    log_activity(storage, actor, "evidence.file_uploaded", "evidence", evidence_id, reference)
    return updated


def stored_file(storage: Storage, evidence_id: str) -> StoredFile:
    evidence = get_evidence(storage, evidence_id)
    reference = evidence.file_reference
    missing = RecordNotFoundError(f"Evidence {evidence_id} has no stored file.")
    if not reference.startswith(f"{EVIDENCE_DIR}/"):
        raise missing
    root = (storage.settings.data_dir / EVIDENCE_DIR).resolve()
    path = (storage.settings.data_dir / reference).resolve()
    if not path.is_relative_to(root) or not path.is_file() or path.suffix.lower() not in ALLOWED_TYPES:
        raise missing
    suffix = path.suffix.lower()
    return StoredFile(path, ALLOWED_TYPES[suffix], path.name, suffix in INLINE_TYPES)
