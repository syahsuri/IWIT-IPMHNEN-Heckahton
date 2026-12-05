"""Cases ("Kasus"): one seed domain per official submission, with members, claims and screenshots."""

from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from typing import Any

from fastapi import APIRouter, File, Form, Response, UploadFile, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field

from app.dependencies import ActorDep, StorageDep
from app.models.case import Case
from app.schemas.cases import CaseCreate, CaseHistoryItem, CaseListItem, CaseOut, CaseUpdate, ItemCodeOut
from app.services import case_service, claims_service, cluster_service, dossier_service, item_codes, presubmit_service, score_service
from app.services.activity_service import log_activity
from app.services.errors import BusinessRuleError

router = APIRouter(prefix="/api/cases", tags=["cases"])


def _out(storage, case: Case) -> CaseOut:
    return CaseOut(**case.model_dump(), readiness=case_service.readiness(storage, case))


@router.get("/item-codes", response_model=list[ItemCodeOut])
def list_item_codes():
    """The official item-code catalog (Lampiran A). allowed=false codes are never accepted."""
    return [asdict(item) for item in item_codes.catalog().values()]


class ProfileIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    team: str = Field(default="", max_length=100)
    contact: str = Field(default="", max_length=200)
    extra_tools: list[str] = Field(default=[], max_length=30)


@router.get("/profile")
def get_profile(storage: StorageDep):
    """Team name, leader contact e-mail and extra tools used in claims.json (stored locally, never hard-coded)."""
    return claims_service.load_profile(storage.settings)


@router.put("/profile")
def put_profile(body: ProfileIn, storage: StorageDep, actor: ActorDep):
    data = claims_service.save_profile(storage.settings, body.team, body.contact, body.extra_tools)
    log_activity(storage, actor, "profile.updated", "profile", "team", f"team {data['team']}")
    return data


class ClaimsValidateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    claims_json: Any
    page_count: int | None = Field(default=None, ge=1, le=1000)
    submitted_at: datetime | None = None


@router.post("/validate-claims")
def validate_claims(body: ClaimsValidateIn):
    """Check any claims.json (text or object) against the handbook rules and the item-code catalog."""
    data = body.claims_json
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError as exc:
            return {"errors": [f"Not valid JSON: {exc}"], "warnings": []}
    return claims_service.validate(data, body.page_count, body.submitted_at)


@router.get("/team-score")
def team_score(storage: StorageDep):
    """Team estimate over all cases (4 full clusters, later x0.5; submissions after #60 x0.5)."""
    return score_service.team_score(storage, case_service.list_cases(storage))


@router.get("", response_model=list[CaseListItem])
def list_cases(storage: StorageDep):
    items = []
    for case in case_service.list_cases(storage):
        items.append(CaseListItem(
            id=case.id, seed_domain=case.seed_domain, category_claim=case.category_claim, status=case.status,
            members=len(case.members), claims=[c.item_code for c in case.claims], screenshots=len(case.screenshots),
            found_at=case.found_at, updated_at=case.updated_at, updated_by=case.updated_by,
            readiness=case_service.readiness(storage, case),
        ))
    return items


@router.post("", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_case(body: CaseCreate, storage: StorageDep, actor: ActorDep):
    case = case_service.create_case(
        storage, actor, seed=body.seed, category_claim=body.category_claim, found_at=body.found_at, summary=body.summary,
    )
    log_activity(storage, actor, "case.created", "case", case.id, f"seed {case.seed_domain}")
    return _out(storage, case)


@router.post("/from-candidate/{candidate_id}", response_model=CaseOut, status_code=status.HTTP_201_CREATED)
def create_from_candidate(candidate_id: str, storage: StorageDep, actor: ActorDep):
    """Start a case from a candidate: seed = its eTLD+1, category mapped, found_at = when it was recorded."""
    case = case_service.create_from_candidate(storage, candidate_id, actor)
    log_activity(storage, actor, "case.created", "case", case.id, f"seed {case.seed_domain} from candidate {candidate_id}")
    return _out(storage, case)


@router.get("/{case_id}", response_model=CaseOut)
def get_case(case_id: str, storage: StorageDep):
    return _out(storage, case_service.get_case(storage, case_id))


@router.patch("/{case_id}", response_model=CaseOut)
def update_case(case_id: str, body: CaseUpdate, storage: StorageDep, actor: ActorDep):
    changes = body.model_dump(exclude_unset=True, exclude={"version"})
    if "members" in changes:
        changes["members"] = body.members
    if "claims" in changes:
        changes["claims"] = body.claims
    case = case_service.update_case(storage, case_id, changes, actor, body.version)
    log_activity(storage, actor, "case.updated", "case", case.id, f"v{case.version}: {', '.join(sorted(changes)) or 'no change'}")
    return _out(storage, case)


@router.delete("/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_case(case_id: str, storage: StorageDep, actor: ActorDep):
    case_service.delete_case(storage, case_id)
    log_activity(storage, actor, "case.deleted", "case", case_id, "")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{case_id}/cluster")
def case_cluster(case_id: str, storage: StorageDep):
    """Shared signals per class and domain, which KLASTER_* items they support, warnings and suggestions."""
    case = case_service.get_case(storage, case_id)
    result = cluster_service.evaluate(storage, case)
    result["suggestions"] = cluster_service.suggest_members(storage, case)
    return result


@router.get("/{case_id}/score")
def case_score(case_id: str, storage: StorageDep):
    """Deterministic estimate of the claimed items, the safest suggested set and evidenced-but-unclaimed items."""
    return score_service.case_score(storage, case_service.get_case(storage, case_id))


@router.get("/{case_id}/claims-preview")
def claims_preview(case_id: str, storage: StorageDep):
    """claims.json as it would be generated now (evidence_page is filled when the dossier is generated)."""
    case = case_service.get_case(storage, case_id)
    data = claims_service.build(storage, case)
    return {"claims_json": data, "validation": claims_service.validate(data)}


@router.post("/{case_id}/dossier")
def generate_dossier(case_id: str, storage: StorageDep, actor: ActorDep, submission_id: str | None = None):
    """Generate the dossier PDF + claims.json (evidence pages from the real layout) and archive both."""
    case = case_service.get_case(storage, case_id)
    result = dossier_service.generate(storage, case, actor, submission_id)
    log_activity(storage, actor, "case.dossier_generated", "case", case_id,
                 f"{result['id']}: {result['pages']} pages, {result['size']} bytes, errors {len(result['validation']['errors'])}")
    return result


@router.get("/{case_id}/dossiers")
def list_dossiers(case_id: str, storage: StorageDep):
    case_service.get_case(storage, case_id)
    return dossier_service.list_versions(storage, case_id)


@router.get("/{case_id}/dossiers/{version_id}/pdf")
def dossier_pdf(case_id: str, version_id: str, storage: StorageDep):
    path = dossier_service.version_file(storage, case_id, version_id, "pdf")
    return FileResponse(path, media_type="application/pdf", filename=f"dossier-{case_id}-{version_id}.pdf")


@router.get("/{case_id}/dossiers/{version_id}/claims.json")
def dossier_claims(case_id: str, version_id: str, storage: StorageDep):
    path = dossier_service.version_file(storage, case_id, version_id, "claims.json")
    return FileResponse(path, media_type="application/json", filename=f"claims-{case_id}-{version_id}.json")


class PresubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    planned_submit_at: datetime | None = None
    recheck_site: bool = False


@router.post("/{case_id}/presubmit")
def presubmit(case_id: str, body: PresubmitIn, storage: StorageDep, actor: ActorDep):
    """Lampiran C checklist + integrity checks. recheck_site does one passive GET of the seed."""
    case = case_service.get_case(storage, case_id)
    return presubmit_service.run(storage, case, body.planned_submit_at, body.recheck_site, actor)


@router.get("/{case_id}/history", response_model=list[CaseHistoryItem])
def case_history(case_id: str, storage: StorageDep):
    return case_service.history(storage, case_id)


@router.post("/{case_id}/screenshots", response_model=CaseOut)
def upload_screenshot(
    case_id: str,
    storage: StorageDep,
    actor: ActorDep,
    file: UploadFile = File(...),
    domain: str = Form(""),
    url_shown: str = Form(""),
    taken_at: str = Form(""),
    caption: str = Form(""),
):
    """A browser screenshot with the URL bar and the time visible (one per domain; never reused)."""
    taken = None
    if taken_at.strip():
        try:
            taken = datetime.fromisoformat(taken_at.strip())
        except ValueError as exc:
            raise BusinessRuleError("taken_at must be an ISO date-time, e.g. 2026-12-05T01:23:00+07:00.", code="bad_taken_at") from exc
    content = file.file.read(case_service.MAX_SCREENSHOT_BYTES + 1)
    case = case_service.add_screenshot(
        storage, case_id, actor, content=content, filename=file.filename or "", content_type=file.content_type or "",
        domain=domain, url_shown=url_shown, taken_at=taken, caption=caption,
    )
    log_activity(storage, actor, "case.screenshot_added", "case", case_id, case.screenshots[-1].sha256)
    return _out(storage, case)


@router.get("/{case_id}/screenshots/{sha}")
def get_screenshot(case_id: str, sha: str, storage: StorageDep):
    path, media_type = case_service.screenshot_path(storage, case_id, sha)
    return FileResponse(path, media_type=media_type, headers={"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "default-src 'none'; sandbox"})


@router.delete("/{case_id}/screenshots/{sha}", response_model=CaseOut)
def delete_screenshot(case_id: str, sha: str, storage: StorageDep, actor: ActorDep):
    case = case_service.remove_screenshot(storage, case_id, sha, actor)
    log_activity(storage, actor, "case.screenshot_removed", "case", case_id, sha)
    return _out(storage, case)
