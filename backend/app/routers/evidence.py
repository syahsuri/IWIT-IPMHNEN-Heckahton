from __future__ import annotations

from fastapi import APIRouter, File, Response, UploadFile, status
from fastapi.responses import FileResponse

from app.dependencies import ActorDep, StorageDep
from app.models.evidence import Evidence
from app.schemas.evidence import EvidenceUpdate
from app.services import evidence_service

router = APIRouter(prefix="/api/evidence", tags=["evidence"])


@router.patch("/{evidence_id}", response_model=Evidence)
def update_evidence(evidence_id: str, body: EvidenceUpdate, storage: StorageDep, actor: ActorDep):
    return evidence_service.update_evidence(storage, evidence_id, body, actor)


@router.delete("/{evidence_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_evidence(evidence_id: str, storage: StorageDep, actor: ActorDep):
    evidence_service.delete_evidence(storage, evidence_id, actor)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{evidence_id}/file", response_model=Evidence)
def upload_file(evidence_id: str, storage: StorageDep, actor: ActorDep, file: UploadFile = File(...)):
    """Attach a screenshot / PDF / text capture (max 10 MB)."""
    content = file.file.read(evidence_service.MAX_UPLOAD_BYTES + 1)
    return evidence_service.store_file(storage, evidence_id, file.filename or "", content, actor)


@router.get("/{evidence_id}/file")
def download_file(evidence_id: str, storage: StorageDep):
    stored = evidence_service.stored_file(storage, evidence_id)
    return FileResponse(
        stored.path,
        media_type=stored.media_type,
        filename=stored.download_name,
        content_disposition_type="inline" if stored.inline else "attachment",
        headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"},
    )
