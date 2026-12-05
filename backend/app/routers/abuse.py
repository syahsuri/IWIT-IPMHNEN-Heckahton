"""Abuse reports (T2.1): suggested recipients, drafts, and the log of reports people sent."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, File, Form, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import ActorDep, StorageDep
from app.services import abuse_service, case_service
from app.services.activity_service import log_activity
from app.services.errors import BusinessRuleError

router = APIRouter(prefix="/api", tags=["abuse"])

Kind = Literal["registrar", "hosting", "cdn", "ads", "store", "komdigi", "payment", "other"]
Channel = Literal["email", "form", "portal", "in_app", "phone", "other"]
Status = Literal["draft", "sent", "acknowledged", "actioned", "rejected", "no_reply"]


class DraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Kind
    provider: str = Field(min_length=1, max_length=120)
    recipient: str = Field(default="", max_length=300)


class ReportIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    kind: Kind
    provider: str = Field(min_length=1, max_length=120)
    channel: Channel = "other"
    recipient: str = Field(default="", max_length=300)
    subject: str = Field(default="", max_length=300)
    body: str = Field(default="", max_length=20000)
    sent_at: datetime | None = None
    note: str = Field(default="", max_length=2000)


class ReportPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    status: Status | None = None
    channel: Channel | None = None
    recipient: str | None = Field(default=None, max_length=300)
    subject: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=20000)
    sent_at: datetime | None = None
    ticket_number: str | None = Field(default=None, max_length=200)
    note: str | None = Field(default=None, max_length=2000)


class ReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    received_at: datetime
    summary: str = Field(min_length=1, max_length=2000)
    official: bool = True


@router.get("/cases/{case_id}/abuse/targets")
def abuse_targets(case_id: str, storage: StorageDep):
    """Where to report, from the case's own passive data (RDAP, CDN headers, ads, stores, payments) + Komdigi."""
    return abuse_service.targets(storage, case_service.get_case(storage, case_id))


@router.post("/cases/{case_id}/abuse/draft")
def abuse_draft(case_id: str, body: DraftIn, storage: StorageDep):
    """A report text to review and send yourself. The app never sends it."""
    return abuse_service.draft(storage, case_service.get_case(storage, case_id), body.kind, body.provider, body.recipient)


@router.get("/cases/{case_id}/abuse")
def list_abuse(case_id: str, storage: StorageDep):
    return abuse_service.list_reports(storage, case_id)


@router.post("/cases/{case_id}/abuse", status_code=status.HTTP_201_CREATED)
def create_abuse(case_id: str, body: ReportIn, storage: StorageDep, actor: ActorDep):
    report = abuse_service.create(storage, case_id, actor, body.model_dump())
    log_activity(storage, actor, "abuse.recorded", "case", case_id, f"{report['id']} {report['kind']} {report['provider']} ({report['status']})")
    return report


@router.patch("/abuse/{report_id}")
def update_abuse(report_id: str, body: ReportPatch, storage: StorageDep, actor: ActorDep):
    changes = body.model_dump(exclude_unset=True)
    report = abuse_service.update(storage, report_id, actor, changes)
    log_activity(storage, actor, "abuse.updated", "case", report["case_id"], f"{report_id}: {', '.join(sorted(changes))}")
    return report


@router.post("/abuse/{report_id}/replies", status_code=status.HTTP_201_CREATED)
def add_reply(report_id: str, body: ReplyIn, storage: StorageDep, actor: ActorDep):
    report = abuse_service.add_reply(storage, report_id, actor, body.received_at, body.summary, body.official)
    log_activity(storage, actor, "abuse.reply", "case", report["case_id"], f"{report_id}: reply recorded")
    return report


@router.post("/abuse/{report_id}/screenshots", status_code=status.HTTP_201_CREATED)
def upload_abuse_screenshot(
    report_id: str,
    storage: StorageDep,
    actor: ActorDep,
    file: UploadFile = File(...),
    url_shown: str = Form(""),
    taken_at: str = Form(""),
    caption: str = Form(""),
):
    """Proof of a sent report / ticket / reply, with the URL (or mail header) and the time visible."""
    taken = None
    if taken_at.strip():
        try:
            taken = datetime.fromisoformat(taken_at.strip())
        except ValueError as exc:
            raise BusinessRuleError("taken_at must be an ISO date-time, e.g. 2026-12-05T01:23:00+07:00.", code="bad_taken_at") from exc
    content = file.file.read(case_service.MAX_SCREENSHOT_BYTES + 1)
    report = abuse_service.add_screenshot(storage, report_id, actor, content=content, filename=file.filename or "",
                                          content_type=file.content_type or "", url_shown=url_shown, taken_at=taken, caption=caption)
    log_activity(storage, actor, "abuse.screenshot_added", "case", report["case_id"], f"{report_id}: {report['screenshots'][-1]['sha256']}")
    return report


@router.get("/abuse/{report_id}/screenshots/{sha}")
def get_abuse_screenshot(report_id: str, sha: str, storage: StorageDep):
    path, media_type = abuse_service.screenshot_path(storage, report_id, sha)
    return FileResponse(path, media_type=media_type, headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.delete("/abuse/{report_id}/screenshots/{sha}")
def delete_abuse_screenshot(report_id: str, sha: str, storage: StorageDep, actor: ActorDep):
    report = abuse_service.remove_screenshot(storage, report_id, sha, actor)
    log_activity(storage, actor, "abuse.screenshot_removed", "case", report["case_id"], f"{report_id}: {sha}")
    return report
