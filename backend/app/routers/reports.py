from __future__ import annotations

from dataclasses import asdict
from typing import Literal

from fastapi import APIRouter, File, Query, Response, UploadFile

from app.dependencies import ActorDep, StorageDep
from app.models.enums import EvidenceQuality, InternalStatus, Priority, SubmissionStatus
from app.schemas.imports import ImportCommitIn, ImportPreviewOut, ImportResultOut, ReportOut
from app.services import import_service, report_service, writeup_service

router = APIRouter(tags=["reports"])

FormatQuery = Query("xlsx", description="csv or xlsx")


def _download(content: bytes, media_type: str, filename: str) -> Response:
    return Response(
        content=content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"', "X-Content-Type-Options": "nosniff"},
    )


@router.get("/api/reports", response_model=list[ReportOut])
def list_reports():
    return [ReportOut(**{**asdict(r), "formats": list(r.formats)}) for r in report_service.catalog()]


@router.get("/api/writeup")
def download_writeup(storage: StorageDep, team_name: str = Query("", max_length=100)):
    """Markdown draft of the competition write-up (Indonesian), built from the team's data."""
    content = writeup_service.build_markdown(storage, team_name.strip()).encode("utf-8")
    return _download(content, "text/markdown; charset=utf-8", "iwit-writeup.md")


@router.get("/api/reports/{key}")
def download_report(
    key: str,
    storage: StorageDep,
    format: Literal["csv", "xlsx"] = FormatQuery,
    search: str | None = Query(None, max_length=300),
    category: list[str] | None = Query(None),
    researcher: list[str] | None = Query(None),
    internal_status: list[InternalStatus] | None = Query(None),
    submission_status: list[SubmissionStatus] | None = Query(None),
    priority: list[Priority] | None = Query(None),
    evidence_quality: list[EvidenceQuality] | None = Query(None),
    duplicates_only: bool = False,
):
    """Download a report. Candidate filters apply to the candidate dataset report."""
    filters = {
        "search": search,
        "category": category,
        "researcher": researcher,
        "internal_status": internal_status,
        "submission_status": submission_status,
        "priority": priority,
        "evidence_quality": evidence_quality,
        "duplicates_only": duplicates_only,
    }
    file = report_service.build_report(storage, key, format, filters)
    return _download(file.content, file.media_type, file.filename)


@router.post("/api/import/candidates/preview", response_model=ImportPreviewOut, tags=["import"])
def preview_import(storage: StorageDep, file: UploadFile = File(...)):
    """Validate a CSV/XLSX file and show what would be imported. Writes nothing."""
    content = file.file.read(import_service.MAX_IMPORT_BYTES + 1)
    return import_service.preview(storage, file.filename or "", content)


@router.post("/api/import/candidates/commit", response_model=ImportResultOut, tags=["import"])
def commit_import(body: ImportCommitIn, storage: StorageDep, actor: ActorDep):
    """Write the rows of a previewed import (backup first, all-or-nothing)."""
    return import_service.commit(storage, body.token, body.include_duplicates, actor, update_existing=body.update_existing)


@router.get("/api/import/candidates/template", tags=["import"])
def import_template(storage: StorageDep, format: Literal["csv", "xlsx"] = FormatQuery):
    content = import_service.template(storage, format)
    media = report_service.XLSX_MEDIA if format == "xlsx" else report_service.CSV_MEDIA
    return _download(content, media, f"iwit-candidate-import-template.{format}")
