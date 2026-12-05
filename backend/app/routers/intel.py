"""Passive site checks and AI assessments of candidates (advisory only)."""

from __future__ import annotations

from fastapi import APIRouter

from app.dependencies import ActorDep, StorageDep
from app.schemas.intel import (
    AIAssessmentOut,
    AIStatusOut,
    AssessOut,
    IntelOut,
    SiteCheckOut,
    SiteCheckRequest,
    SiteSnapshotOut,
    TriageItemOut,
    TriageOut,
    TriageRequest,
)
from app.services import ai_service, candidate_service, intel_service

router = APIRouter(prefix="/api", tags=["intel"])


@router.get("/ai/status", response_model=AIStatusOut)
def ai_status(storage: StorageDep):
    """Whether the AI assistant is configured (never returns the key)."""
    return ai_service.status(storage.settings)


@router.get("/ai/usage")
def ai_usage(storage: StorageDep, recent: int = 50):
    """Log of AI calls (task, model, time, ok) - proof of AI use for the dossier; never prompts or the key."""
    return ai_service.usage_summary(storage.settings, max(0, min(recent, 500)))


@router.get("/candidates/{candidate_id}/intel", response_model=IntelOut)
def get_intel(candidate_id: str, storage: StorageDep):
    """Latest site snapshot and AI assessment of a candidate."""
    candidate_service.get_candidate(storage, candidate_id)
    intel = intel_service.load_intel(storage, candidate_id)
    return IntelOut(
        site=SiteSnapshotOut.of(intel["site"]) if intel["site"] else None,
        ai=AIAssessmentOut.of(intel["ai"]) if intel["ai"] else None,
    )


@router.post("/candidates/{candidate_id}/site-check", response_model=SiteCheckOut)
def site_check(candidate_id: str, storage: StorageDep, actor: ActorDep, body: SiteCheckRequest | None = None):
    """Open the candidate's front page once (passive) and record what it shows."""
    save = body.save_evidence if body else True
    candidate, snapshot, evidence_id = intel_service.check_candidate(storage, candidate_id, actor, save)
    return SiteCheckOut(
        candidate=candidate_service.candidate_out(storage, candidate),
        site=SiteSnapshotOut.of(snapshot),
        evidence_id=evidence_id,
    )


@router.post("/candidates/{candidate_id}/ai-assess", response_model=AssessOut)
def ai_assess(candidate_id: str, storage: StorageDep, actor: ActorDep):
    """Ask the AI assistant for a category, a likelihood and draft evidence notes."""
    candidate, assessment = intel_service.assess_candidate(storage, candidate_id, actor)
    return AssessOut(candidate=candidate_service.candidate_out(storage, candidate), ai=AIAssessmentOut.of(assessment))


@router.post("/triage", response_model=TriageOut)
def triage(body: TriageRequest, storage: StorageDep, actor: ActorDep):
    """Site-check and/or AI-assess up to 50 candidates concurrently."""
    result = intel_service.triage(
        storage, body.ids, actor, check_site=body.check_site, assess=body.assess, save_evidence=body.save_evidence
    )
    return TriageOut(
        items=[TriageItemOut(**{name: getattr(item, name) for name in TriageItemOut.model_fields}) for item in result.items],
        checked=result.checked,
        assessed=result.assessed,
        failed=result.failed,
    )
