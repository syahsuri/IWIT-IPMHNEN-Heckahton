"""claims.json generator + validator (T1.10) and the team profile it needs.

Shape follows ``docs/hackathon-303/source/contoh-claims.json`` exactly (same keys, same order):
``submission_id`` (optional, Q7), ``team``, ``seed_domain``, ``category_claim``, ``found_at``,
``claims`` [{item_code, evidence_page, ref_id?}], ``cluster_claim``, ``tools_used``, ``ai_used``,
``contact``. ``evidence_page`` values come from the generated dossier layout (T1.9), never typed.
"""

from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any

from app.config import APP_VERSION, Settings
from app.models.case import Case
from app.services import ai_service, cluster_service, item_codes, signals_service
from app.services.csv_storage import Storage
from app.services.errors import BusinessRuleError, StorageError
from app.services.url_normalizer import InvalidURLError, seed_domain
from app.utils.atomic import atomic_write_bytes

PROFILE_FILE = "team_profile.json"
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
KEYS = ("submission_id", "team", "seed_domain", "category_claim", "found_at", "claims", "cluster_claim", "tools_used", "ai_used", "contact")


# ------------------------------------------------------------------ profile

def load_profile(settings: Settings) -> dict[str, Any]:
    try:
        data = json.loads((settings.data_dir / PROFILE_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    return {"team": str(data.get("team", "")), "contact": str(data.get("contact", "")), "extra_tools": list(data.get("extra_tools", []))}


def save_profile(settings: Settings, team: str, contact: str, extra_tools: list[str]) -> dict[str, Any]:
    team, contact = team.strip(), contact.strip()
    if contact and not EMAIL_RE.match(contact):
        raise BusinessRuleError("contact must be the team leader's e-mail address.", code="invalid_contact")
    tools = [t.strip()[:80] for t in extra_tools if t and t.strip()][:30]
    data = {"team": team[:100], "contact": contact[:200], "extra_tools": tools}
    try:
        atomic_write_bytes(settings.data_dir / PROFILE_FILE, json.dumps(data, ensure_ascii=False, indent=1).encode("utf-8"))
    except OSError as exc:
        raise StorageError(f"Could not save the team profile: {exc}") from exc
    return data


# ---------------------------------------------------------------- generator

def tools_used(storage: Storage, case: Case) -> list[str]:
    """Tools that actually produced this case's evidence, plus the profile's extra tools."""
    tools = [f"IWIT {APP_VERSION} (passive site check)"]
    index = cluster_service._candidate_index(storage)  # noqa: SLF001
    used: set[str] = set()
    for member in case.members:
        candidate_id = member.candidate_id or index.get(member.domain)
        data = signals_service.load(storage.settings, candidate_id) if candidate_id else None
        if not data:
            continue
        if data.get("certs"):
            used.add("crt.sh")
        if data.get("dns"):
            used.add("dns.google (DNS over HTTPS)")
        if data.get("rdap"):
            used.add("rdap.org (RDAP)")
        if (data.get("favicon") or {}).get("mmh3") is not None:
            used.add("favicon mmh3 hash")
    for candidate in storage.candidates.view().models:
        if candidate.id in {m.candidate_id for m in case.members} and "crt.sh" in candidate.discovery_source:
            used.add("crt.sh")
    tools.extend(sorted(used))
    for extra in load_profile(storage.settings)["extra_tools"]:
        if extra not in tools:
            tools.append(extra)
    return tools


def _iso(value: datetime | None, settings: Settings) -> str | None:
    if value is None:
        return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=settings.tz)
    return value.astimezone(settings.tz).isoformat(timespec="seconds")


def build(
    storage: Storage,
    case: Case,
    evidence_pages: dict[str, int] | None = None,
    submission_id: str | None = None,
) -> dict[str, Any]:
    profile = load_profile(storage.settings)
    cluster = cluster_service.evaluate(storage, case)
    claims = []
    for claim in case.claims:
        entry: dict[str, Any] = {"item_code": claim.item_code, "evidence_page": (evidence_pages or {}).get(claim.item_code)}
        if claim.ref_id.strip():
            entry["ref_id"] = claim.ref_id.strip()
        claims.append(entry)
    data: dict[str, Any] = {
        "submission_id": submission_id or None,
        "team": profile["team"],
        "seed_domain": case.seed_domain,
        "category_claim": case.category_claim,
        "found_at": _iso(case.found_at, storage.settings),
        "claims": claims,
        "cluster_claim": [d for d in cluster["cluster_claim"]],
        "tools_used": tools_used(storage, case),
        "ai_used": [ai_service.ai_used_label(storage.settings)],
        "contact": profile["contact"],
    }
    if not data["submission_id"]:
        data.pop("submission_id")  # optional until the platform gives one (Q7)
    return data


def dumps(data: dict[str, Any]) -> str:
    """Stable text form (also copied verbatim into the dossier)."""
    return json.dumps(data, ensure_ascii=False, indent=2)


# ---------------------------------------------------------------- validator

def validate(data: Any, page_count: int | None = None, submitted_at: datetime | None = None) -> dict[str, list[str]]:
    """Errors block a submission; warnings deserve a look."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(data, dict):
        return {"errors": ["claims.json must be a JSON object."], "warnings": []}
    for key in KEYS:
        if key == "submission_id":
            continue
        if key not in data:
            errors.append(f"Missing field '{key}'.")
    unknown = [k for k in data if k not in KEYS]
    if unknown:
        warnings.append(f"Fields not in the official example: {', '.join(unknown)}.")
    seed = data.get("seed_domain")
    if isinstance(seed, str):
        try:
            if seed_domain(seed) != seed:
                errors.append(f"seed_domain '{seed}' is not normalized (lowercase registrable domain, no www/path/port): use '{seed_domain(seed)}'.")
        except InvalidURLError as exc:
            errors.append(f"seed_domain is invalid: {exc}")
    elif "seed_domain" in data:
        errors.append("seed_domain must be a string.")
    if "category_claim" in data and data.get("category_claim") not in item_codes.CATEGORY_CLAIMS:
        errors.append(f"category_claim must be one of {', '.join(item_codes.CATEGORY_CLAIMS)}.")
    found_at = data.get("found_at")
    found_dt = None
    if not isinstance(found_at, str):
        errors.append("found_at must be an ISO 8601 date-time with time zone.")
    else:
        try:
            found_dt = datetime.fromisoformat(found_at)
            if found_dt.tzinfo is None:
                errors.append("found_at needs a time zone (e.g. +07:00).")
        except ValueError:
            errors.append("found_at is not ISO 8601.")
    if found_dt and found_dt.tzinfo and submitted_at:
        delta = (submitted_at - found_dt).total_seconds()
        if delta < 0:
            errors.append("found_at is after the submit time.")
        elif delta > 24 * 3600:
            errors.append("found_at is more than 24 hours before the submit time (handbook 5.1).")
    claims = data.get("claims")
    if not isinstance(claims, list) or not claims:
        errors.append("claims must be a non-empty array.")
        claims = []
    seen: set[str] = set()
    codes: list[str] = []
    for index, claim in enumerate(claims, start=1):
        if not isinstance(claim, dict):
            errors.append(f"claims[{index}] must be an object.")
            continue
        code = claim.get("item_code")
        if not isinstance(code, str):
            errors.append(f"claims[{index}] has no item_code.")
            continue
        problem = item_codes.validate_code(code)
        if problem:
            errors.append(problem)
            continue
        if code in seen:
            errors.append(f"{code} appears twice.")
        seen.add(code)
        codes.append(code)
        page = claim.get("evidence_page")
        if not isinstance(page, int) or isinstance(page, bool) or page < 1:
            errors.append(f"{code}: evidence_page must be a page number (from the generated dossier).")
        elif page_count is not None and page > page_count:
            errors.append(f"{code}: evidence_page {page} but the dossier has {page_count} page(s).")
        item = item_codes.get(code)
        if item and item.needs_ref_id and not str(claim.get("ref_id", "")).strip():
            errors.append(f"{code} needs ref_id: the ticket / aduan number exactly as received.")
        extra = [k for k in claim if k not in ("item_code", "evidence_page", "ref_id")]
        if extra:
            warnings.append(f"{code}: extra fields {', '.join(extra)}.")
    cluster_claim = data.get("cluster_claim")
    if not isinstance(cluster_claim, list):
        errors.append("cluster_claim must be an array of domains.")
    else:
        normalized = []
        for domain in cluster_claim:
            try:
                value = seed_domain(str(domain))
            except InvalidURLError:
                errors.append(f"cluster_claim has an invalid domain: {domain}")
                continue
            if value != domain:
                warnings.append(f"cluster_claim '{domain}' should be written as '{value}'.")
            normalized.append(value)
        if len(set(normalized)) != len(normalized):
            errors.append("cluster_claim lists the same registrable domain more than once (subdomains count once).")
        if isinstance(seed, str) and normalized and seed not in normalized:
            warnings.append("cluster_claim does not include the seed domain.")
        if any(c.startswith("KLASTER_10") for c in codes) and len(set(normalized)) < 10:
            errors.append("KLASTER_10 claimed but cluster_claim has fewer than 10 domains.")
    ai_used = data.get("ai_used")
    if not isinstance(ai_used, list) or not any("deepseek" in str(a).lower() and "netra" in str(a).lower() for a in ai_used):
        errors.append("ai_used must name the DeepSeek model and the Netra channel (handbook 4.2: AI use is mandatory).")
    if not isinstance(data.get("tools_used"), list) or not data.get("tools_used"):
        warnings.append("tools_used is empty.")
    contact = data.get("contact")
    if not isinstance(contact, str) or not EMAIL_RE.match(contact or ""):
        errors.append("contact must be the team leader's e-mail (set it in the team profile).")
    if not str(data.get("team", "")).strip():
        errors.append("team is empty (set it in the team profile).")
    if codes:
        from app.services.score_service import estimate_claims

        est = estimate_claims(codes)
        if est.before_cap > est.cap:
            warnings.append(f"Claims add up to {est.before_cap:g} points; only {est.cap} count per cluster.")
    return {"errors": errors, "warnings": warnings}
