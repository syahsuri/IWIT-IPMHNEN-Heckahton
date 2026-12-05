"""Background auto-discovery jobs (crt.sh batch, snowball) and per-source results."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, status

from app.dependencies import ActorDep, StorageDep
from app.schemas.auto_discovery import CrtshJobRequest, JobOut, KeywordHintsOut, SeedOut, SnowballJobRequest, SourceStatOut
from app.services import auto_discovery_service as auto

router = APIRouter(prefix="/api/auto", tags=["auto-discovery"])


def _out(job: auto.Job) -> JobOut:
    return JobOut(
        id=job.id,
        kind=job.kind,  # type: ignore[arg-type]
        status=job.status,  # type: ignore[arg-type]
        params=job.params,
        actor=job.actor,
        started_at=job.started_at,
        finished_at=job.finished_at,
        message=job.message,
        progress=asdict(job.progress),  # type: ignore[arg-type]
        log=list(job.log),
        created_ids=list(job.created_ids),
        rejected=list(job.rejected),  # type: ignore[arg-type]
        warnings=list(job.warnings),
    )


@router.get("/keywords", response_model=KeywordHintsOut)
def keyword_hints():
    """Suggested crt.sh keywords and the generic words that bring mostly noise."""
    return KeywordHintsOut(defaults=list(auto.DEFAULT_KEYWORDS), generic=sorted(auto.GENERIC_KEYWORDS))


@router.get("/jobs", response_model=list[JobOut])
def list_jobs(storage: StorageDep):
    return [_out(j) for j in auto.manager_for(storage).list()]


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(job_id: str, storage: StorageDep):
    return _out(auto.manager_for(storage).get(job_id))


@router.post("/crtsh", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def start_crtsh(body: CrtshJobRequest, storage: StorageDep, actor: ActorDep):
    """Look every keyword up in Certificate Transparency logs, add new domains, check them (+ AI)."""
    params = {**body.model_dump(), "researcher": actor}
    return _out(auto.manager_for(storage).start(storage, "crtsh", params, actor))


@router.post("/snowball", response_model=JobOut, status_code=status.HTTP_202_ACCEPTED)
def start_snowball(body: SnowballJobRequest, storage: StorageDep, actor: ActorDep):
    """Follow redirects and links from sites that look illegal, depth by depth."""
    return _out(auto.manager_for(storage).start(storage, "snowball", body.model_dump(), actor))


@router.post("/jobs/{job_id}/stop", response_model=JobOut)
def stop_job(job_id: str, storage: StorageDep):
    return _out(auto.manager_for(storage).stop(job_id))


@router.get("/seeds", response_model=list[SeedOut])
def seeds(storage: StorageDep, limit: int = 30):
    """Reachable candidates that look illegal: the default starting points of a snowball run."""
    return [
        SeedOut(
            id=c.id, normalized_url=c.normalized_url, category=c.category, site_status=c.site_status,
            internal_status=c.internal_status, submission_status=c.submission_status,
            ai_verdict=c.ai_verdict, ai_confidence=c.ai_confidence, reason=reason,
        )
        for c, reason in auto.suggest_seeds(storage, max(1, min(limit, 100)))
    ]


@router.get("/sources", response_model=list[SourceStatOut])
def sources(storage: StorageDep):
    """Per discovery source: candidates, reachable, likely illegal, submitted, valid."""
    return auto.source_stats(storage)
