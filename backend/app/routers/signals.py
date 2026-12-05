"""Passive signals of a candidate: page extractors on the archived raw response + public lookups."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict

from app.dependencies import ActorDep, StorageDep
from app.services import intel_service, signals_service
from app.services.activity_service import log_activity
from app.services.candidate_service import get_candidate
from app.services.errors import RecordNotFoundError

router = APIRouter(prefix="/api/candidates", tags=["signals"])


class SignalsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    favicon: bool = True
    dns: bool = True
    rdap: bool = True
    certs: bool = True


@router.post("/{candidate_id}/signals")
def collect_signals(candidate_id: str, body: SignalsRequest, storage: StorageDep, actor: ActorDep) -> dict[str, Any]:
    """Extract trackers, payments, legal claims, apps, fingerprint, link-alternatif... from the latest
    archived response, then run the chosen public lookups (favicon, DoH DNS, RDAP, crt.sh)."""
    candidate = get_candidate(storage, candidate_id)
    snapshot = intel_service.load_intel(storage, candidate_id)["site"]
    data = signals_service.collect(
        storage.settings, candidate_id, candidate.normalized_url, snapshot,  # type: ignore[arg-type]
        favicon=body.favicon, dns=body.dns, rdap=body.rdap, certs=body.certs,
    )
    log_activity(storage, actor, "candidate.signals", "candidate", candidate_id,
                 f"signals collected; hints: {', '.join(h['code'] for h in data['item_hints']) or 'none'}")
    return data


@router.get("/{candidate_id}/signals")
def get_signals(candidate_id: str, storage: StorageDep) -> dict[str, Any]:
    get_candidate(storage, candidate_id)
    data = signals_service.load(storage.settings, candidate_id)
    if data is None:
        raise RecordNotFoundError("No signals collected yet for this candidate.")
    return data
