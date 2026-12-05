"""Log of submissions made by people on the official platform (cooldown, 60 cap, <=5 updates, baseline)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import ActorDep, StorageDep
from app.services import submission_log_service as log
from app.services.activity_service import log_activity

router = APIRouter(prefix="/api/submission-log", tags=["submission-log"])


class RecordIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    case_id: str
    dossier_version_id: str
    kind: Literal["new", "update", "resubmit"] | None = None
    submitted_at: datetime | None = None
    platform_submission_id: str = Field(default="", max_length=100)
    note: str = Field(default="", max_length=2000)
    safe_browsing: str = Field(default="", max_length=200)
    google_site_count: int | None = Field(default=None, ge=0)
    play_store_status: str = Field(default="", max_length=200)
    override_cooldown: bool = False


class AnnotateIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    platform_submission_id: str | None = Field(default=None, max_length=100)
    note: str | None = Field(default=None, max_length=2000)


@router.get("")
def list_log(storage: StorageDep, case_id: str | None = None):
    """Entries (newest last) and the team status: cooldown, count toward 60."""
    return {"entries": log.entries(storage, case_id), "status": log.status(storage)}


@router.post("", status_code=201)
def record(body: RecordIn, storage: StorageDep, actor: ActorDep):
    """Record a submission the team made on the official platform (the app never submits by itself)."""
    entry = log.record(
        storage, body.case_id, actor, dossier_version_id=body.dossier_version_id, kind=body.kind, submitted_at=body.submitted_at,
        platform_submission_id=body.platform_submission_id, note=body.note, override_cooldown=body.override_cooldown,
        manual_baseline={"safe_browsing": body.safe_browsing, "google_site_count": body.google_site_count, "play_store_status": body.play_store_status},
    )
    log_activity(storage, actor, f"submission.{entry['kind']}", "case", body.case_id, f"{entry['seed_domain']} dossier {entry['dossier_version_id']}")
    return entry


@router.patch("/{entry_id}")
def annotate(entry_id: str, body: AnnotateIn, storage: StorageDep):
    return log.annotate(storage, entry_id, body.platform_submission_id, body.note)
