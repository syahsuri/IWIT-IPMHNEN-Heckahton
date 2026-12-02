from __future__ import annotations

from dataclasses import asdict
from datetime import datetime

from pydantic import BaseModel, Field

from app.models.enums import AIVerdict, SiteStatus
from app.schemas.candidates import CandidateOut
from app.schemas.common import InputModel
from app.services.ai_service import AIAssessment
from app.services.site_check_service import SiteSnapshot


class AIStatusOut(BaseModel):
    configured: bool
    model: str
    provider: str


class SiteCheckRequest(InputModel):
    save_evidence: bool = Field(default=True, description="Save the snapshot as an evidence record (reachable sites only).")


class SiteSnapshotOut(BaseModel):
    requested_url: str
    status: SiteStatus
    checked_at: datetime
    final_url: str = ""
    http_status: int | None = None
    title: str = ""
    description: str = ""
    text_excerpt: str = ""
    redirect_chain: list[str] = []
    js_redirect: str = ""
    outbound_domains: list[str] = []
    keyword_hits: dict[str, list[str]] = {}
    likely_category: str = ""
    content_type: str = ""
    bytes_read: int = 0
    note: str = ""
    error: str = ""

    @classmethod
    def of(cls, snapshot: SiteSnapshot) -> SiteSnapshotOut:
        return cls(**asdict(snapshot))


class AIAssessmentOut(BaseModel):
    category: str
    verdict: AIVerdict
    confidence: int
    summary: str
    indicators: list[str] = []
    evidence_notes: str = ""
    model: str = ""
    assessed_at: datetime
    used_site_snapshot: bool = False

    @classmethod
    def of(cls, assessment: AIAssessment) -> AIAssessmentOut:
        return cls(**asdict(assessment))


class IntelOut(BaseModel):
    site: SiteSnapshotOut | None = None
    ai: AIAssessmentOut | None = None


class SiteCheckOut(BaseModel):
    candidate: CandidateOut
    site: SiteSnapshotOut
    evidence_id: str | None = None


class AssessOut(BaseModel):
    candidate: CandidateOut
    ai: AIAssessmentOut


class TriageRequest(InputModel):
    ids: list[str] = Field(min_length=1, max_length=50)
    check_site: bool = True
    assess: bool = True
    save_evidence: bool = True


class TriageItemOut(BaseModel):
    id: str
    normalized_url: str = ""
    site_status: SiteStatus | None = None
    site_note: str = ""
    final_url: str = ""
    evidence_id: str | None = None
    ai_category: str = ""
    ai_verdict: AIVerdict | None = None
    ai_confidence: int | None = None
    ai_summary: str = ""
    error: str = ""


class TriageOut(BaseModel):
    items: list[TriageItemOut]
    checked: int
    assessed: int
    failed: int
