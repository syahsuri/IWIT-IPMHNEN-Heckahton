"""Effect verification (T2.2): passive re-checks of a submitted seed against its baseline."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import ActorDep, StorageDep
from app.services import case_service, effect_service
from app.services.activity_service import log_activity

router = APIRouter(prefix="/api", tags=["effects"])


class RecheckIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    indonesian_network: bool = False  # the person confirms this computer is on an Indonesian connection (ACT_BLOCK)
    remark: str = Field(default="", max_length=500)


@router.get("/cases/{case_id}/effects")
def case_effects(case_id: str, storage: StorageDep):
    """Baseline at submission, every re-check, and the ACT_* effects they support."""
    return effect_service.assess(storage, case_service.get_case(storage, case_id))


@router.post("/cases/{case_id}/effects/recheck")
def recheck_case(case_id: str, body: RecheckIn, storage: StorageDep, actor: ActorDep):
    """One DoH query + one GET of the seed's front page; stored before/after."""
    check = effect_service.recheck(storage, case_id, actor, body.indonesian_network, body.remark)
    log_activity(storage, actor, "case.effect_recheck", "case", case_id, f"{check['outcome']} ({check['site_status']})")
    return effect_service.assess(storage, case_service.get_case(storage, case_id))


@router.post("/effects/recheck-submitted")
def recheck_submitted(body: RecheckIn, storage: StorageDep, actor: ActorDep):
    """Re-check every submitted seed once (run it during the audit, e.g. each morning)."""
    checks = effect_service.recheck_submitted(storage, actor, body.indonesian_network, body.remark)
    for check in checks:
        log_activity(storage, actor, "case.effect_recheck", "case", check["case_id"], f"{check['outcome']} ({check['site_status']})")
    return {"checked": len(checks), "checks": checks}
