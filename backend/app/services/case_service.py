"""Cases ("Kasus"): one per seed domain, the unit of an official submission.

Stored as JSON (nested data) in ``data/cases/<id>.json``; every change keeps the previous version in
``data/cases/.history/<id>/v<version>.json``. Writes use optimistic locking (``version``) so two
teammates cannot overwrite each other silently.

Rules enforced here:

* ``seed_domain`` is the eTLD+1 of what the user typed (T1.3); one case per seed.
* Members are deduplicated by registrable domain; subdomains of the seed are not separate members
  (subdomain farming earns no extra credit).
* Claims use catalog codes only; ``DEEP_*`` (allowed=false) are refused; ``ACT_TICKET`` /
  ``ACT_ADUAN`` need the exact ``ref_id``.
* Screenshots are stored by sha256; the same image cannot be reused for another domain or case
  (handbook Don't #3).
* Nothing here contacts any site and nothing decides points (that is the score estimator).
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from app.models.case import Case, CaseClaim, CaseMember, CaseScreenshot
from app.models.common import now
from app.services import item_codes
from app.services.csv_storage import Storage
from app.services.errors import BusinessRuleError, ConflictError, RecordNotFoundError, StorageError
from app.services.url_normalizer import InvalidURLError, seed_domain
from app.utils.atomic import atomic_write_bytes

SCREENSHOT_TYPES = {"image/png": ".png", "image/jpeg": ".jpg", "image/webp": ".webp"}
MAX_SCREENSHOT_BYTES = 15 * 1024 * 1024
_ID_RE = re.compile(r"^CASE-\d{4,6}$")
_lock = threading.RLock()


# ------------------------------------------------------------------ storage

def _dir(storage: Storage) -> Path:
    return storage.settings.data_dir / "cases"


def _path(storage: Storage, case_id: str) -> Path:
    if not _ID_RE.match(case_id):
        raise RecordNotFoundError(f"No case with id '{case_id}'.")
    return _dir(storage) / f"{case_id}.json"


def screenshots_dir(storage: Storage) -> Path:
    return storage.settings.data_dir / "screenshots"


def list_cases(storage: Storage) -> list[Case]:
    folder = _dir(storage)
    if not folder.exists():
        return []
    cases: list[Case] = []
    for path in sorted(folder.glob("CASE-*.json")):
        try:
            cases.append(Case.model_validate_json(path.read_text(encoding="utf-8")))
        except (OSError, ValidationError, ValueError):
            continue
    return cases


def get_case(storage: Storage, case_id: str) -> Case:
    path = _path(storage, case_id)
    try:
        return Case.model_validate_json(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RecordNotFoundError(f"No case with id '{case_id}'.") from exc
    except (OSError, ValidationError, ValueError) as exc:
        raise StorageError(f"Case {case_id} could not be read: {exc}") from exc


def _write(storage: Storage, case: Case, previous: Case | None) -> None:
    try:
        if previous is not None:
            history = _dir(storage) / ".history" / case.id / f"v{previous.version}.json"
            atomic_write_bytes(history, previous.model_dump_json(indent=1).encode("utf-8"))
        atomic_write_bytes(_path(storage, case.id), case.model_dump_json(indent=1).encode("utf-8"))
    except OSError as exc:
        raise StorageError(f"Could not save case {case.id}: {exc}") from exc


def _next_id(storage: Storage) -> str:
    numbers = [int(p.stem.split("-")[1]) for p in _dir(storage).glob("CASE-*.json")] if _dir(storage).exists() else []
    return f"CASE-{(max(numbers) + 1) if numbers else 1:04d}"


def history(storage: Storage, case_id: str) -> list[dict[str, Any]]:
    get_case(storage, case_id)
    folder = _dir(storage) / ".history" / case_id
    items = []
    for path in sorted(folder.glob("v*.json"), key=lambda p: int(p.stem[1:])) if folder.exists() else []:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        items.append({"version": data.get("version"), "updated_at": data.get("updated_at"), "updated_by": data.get("updated_by"),
                      "status": data.get("status"), "claims": len(data.get("claims", []))})
    return items


# ------------------------------------------------------------------ helpers

def normalize_seed(raw: str) -> str:
    try:
        return seed_domain(raw)
    except InvalidURLError as exc:
        raise BusinessRuleError(f"Not a usable seed domain: {exc}", code="invalid_seed") from exc


def _clean_members(seed: str, members: list[CaseMember]) -> list[CaseMember]:
    """Dedupe by registrable domain; the seed is always first with role 'seed'."""
    by_domain: dict[str, CaseMember] = {}
    for member in members:
        try:
            domain = seed_domain(member.domain)
        except InvalidURLError as exc:
            raise BusinessRuleError(f"Member '{member.domain}' is not a valid domain: {exc}", code="invalid_member") from exc
        existing = by_domain.get(domain)
        if existing is None:
            by_domain[domain] = member.model_copy(update={"domain": domain, "role": "seed" if domain == seed else member.role})
        else:  # merge duplicates: keep a candidate link and a verification
            by_domain[domain] = existing.model_copy(update={
                "candidate_id": existing.candidate_id or member.candidate_id,
                "verified": existing.verified or member.verified,
                "note": existing.note or member.note,
            })
    if seed not in by_domain:
        by_domain[seed] = CaseMember(domain=seed, role="seed")
    ordered = [by_domain.pop(seed)] + sorted(by_domain.values(), key=lambda m: m.domain)
    for member in ordered[1:]:
        if member.role == "seed":
            member.role = "member"
    return ordered


def validate_claims(claims: list[CaseClaim]) -> list[CaseClaim]:
    seen: set[str] = set()
    for claim in claims:
        claim.item_code = claim.item_code.strip().upper()
        error = item_codes.validate_code(claim.item_code)
        if error:
            raise BusinessRuleError(error, code="invalid_item_code")
        item = item_codes.get(claim.item_code)
        if item and item.needs_ref_id and not claim.ref_id.strip():
            raise BusinessRuleError(
                f"{claim.item_code} needs the exact ticket / aduan number (ref_id) as received; never invent one.",
                code="missing_ref_id",
            )
        if claim.item_code in seen:
            raise BusinessRuleError(f"{claim.item_code} is claimed twice; keep one entry per item code.", code="duplicate_claim")
        seen.add(claim.item_code)
        if claim.raw_sha256 and not re.fullmatch(r"[0-9a-f]{64}", claim.raw_sha256):
            raise BusinessRuleError("raw_sha256 must be a 64-character hex id from the raw archive.", code="invalid_raw_ref")
    return claims


def _verify_quotes(storage: Storage, claims: list[CaseClaim]) -> None:
    """A quote attached to a claim must pass the quote test against its archived raw response."""
    from app.services import raw_archive

    for claim in claims:
        if not claim.quote:
            continue
        if not claim.raw_sha256:
            raise BusinessRuleError(f"{claim.item_code}: a quote needs the raw response it comes from (raw_sha256).", code="quote_without_raw")
        check = raw_archive.check_quote(storage.settings, claim.raw_sha256, claim.quote)
        if not check.ok:
            raise BusinessRuleError(f"{claim.item_code}: {check.message}", code="quote_not_verbatim")


def _seed_taken(storage: Storage, seed: str, except_id: str | None = None) -> Case | None:
    for case in list_cases(storage):
        if case.seed_domain == seed and case.id != except_id:
            return case
    return None


def _candidates_for_seed(storage: Storage, seed: str) -> list[tuple[str, str]]:
    found = []
    for candidate in storage.candidates.view().models:
        try:
            if seed_domain(candidate.normalized_url) == seed:
                found.append((candidate.id, candidate.normalized_url))
        except InvalidURLError:
            continue
    return found


# ------------------------------------------------------------------ features

def create_case(
    storage: Storage,
    actor: str,
    *,
    seed: str,
    category_claim: str | None = None,
    found_at: datetime | None = None,
    summary: str = "",
    members: list[CaseMember] | None = None,
    candidate_id: str | None = None,
) -> Case:
    seed_value = normalize_seed(seed)
    with _lock:
        taken = _seed_taken(storage, seed_value)
        if taken:
            raise ConflictError(f"{seed_value} already has a case ({taken.id}); one submission per seed.", code="seed_has_case")
        linked = _candidates_for_seed(storage, seed_value)
        member_list = list(members or [])
        if candidate_id:
            member_list.append(CaseMember(domain=seed_value, candidate_id=candidate_id, role="seed"))
        elif linked:
            member_list.append(CaseMember(domain=seed_value, candidate_id=linked[0][0], role="seed"))
        stamp = now()
        case = Case(
            id=_next_id(storage), seed_domain=seed_value,
            category_claim=category_claim or "tidak_yakin",  # type: ignore[arg-type]
            found_at=found_at, summary=summary, members=_clean_members(seed_value, member_list),
            created_at=stamp, created_by=actor, updated_at=stamp, updated_by=actor,
        )
        _write(storage, case, None)
    return case


def create_from_candidate(storage: Storage, candidate_id: str, actor: str) -> Case:
    candidate = storage.candidates.get(candidate_id)
    if candidate is None:
        raise RecordNotFoundError(f"No candidate with id '{candidate_id}'.")
    found = candidate.created_at  # when the team recorded it (a person adjusts to the real moment)
    summary = candidate.ai_summary or ""
    return create_case(
        storage, actor, seed=candidate.normalized_url, category_claim=item_codes.category_claim_for(candidate.category),
        found_at=found, summary=summary[:4000], candidate_id=candidate.id,
    )


UPDATABLE = {"category_claim", "found_at", "summary", "members", "claims", "status", "notes", "seed_domain"}


def update_case(
    storage: Storage, case_id: str, changes: dict[str, Any], actor: str, expected_version: int | None, *, internal: bool = False
) -> Case:
    """Apply changes. ``submitted`` / ``updated`` statuses are set only by the submission log (``internal``)."""
    unknown = set(changes) - UPDATABLE
    if not internal and changes.get("status") in ("submitted", "updated"):
        raise BusinessRuleError("Record the submission in the submission log; it sets the case status.", code="status_by_submission_log")
    if unknown:
        raise BusinessRuleError(f"Cannot change: {', '.join(sorted(unknown))}.", code="not_updatable")
    with _lock:
        current = get_case(storage, case_id)
        if expected_version is not None and expected_version != current.version:
            raise ConflictError(
                f"{case_id} was changed meanwhile (version {current.version}, you edited {expected_version}). Reload and retry.",
                code="version_conflict",
            )
        data = current.model_dump()
        if "seed_domain" in changes:
            seed_value = normalize_seed(str(changes["seed_domain"]))
            if _seed_taken(storage, seed_value, except_id=case_id):
                raise ConflictError(f"{seed_value} already has a case.", code="seed_has_case")
            data["seed_domain"] = seed_value
        for key in ("category_claim", "found_at", "summary", "status", "notes"):
            if key in changes:
                data[key] = changes[key]
        if "members" in changes:
            data["members"] = [m.model_dump() if isinstance(m, CaseMember) else m for m in changes["members"]]
        if "claims" in changes:
            data["claims"] = [c.model_dump() if isinstance(c, CaseClaim) else c for c in changes["claims"]]
        try:
            updated = Case.model_validate({**data, "updated_at": now(), "updated_by": actor, "version": current.version + 1})
        except ValidationError as exc:
            raise BusinessRuleError(f"Invalid case data: {exc.errors()[0].get('msg', exc)}", code="invalid_case") from exc
        updated.members = _clean_members(updated.seed_domain, updated.members)
        updated.claims = validate_claims(updated.claims)
        if "claims" in changes:
            _verify_quotes(storage, updated.claims)
        if current.status in ("submitted", "updated") and changes.get("status") in ("draft", "ready"):
            raise BusinessRuleError("A submitted case cannot go back to draft/ready; record an evidence update instead.", code="status_locked")
        if changes.get("status") == "ready":
            check = readiness(storage, updated)
            if not check["ready"]:
                raise BusinessRuleError("Not ready yet: " + " ".join(check["missing"]), code="case_not_ready")
        _write(storage, updated, current)
    return updated


def delete_case(storage: Storage, case_id: str) -> None:
    with _lock:
        case = get_case(storage, case_id)
        if case.status in ("submitted", "updated"):
            raise BusinessRuleError("A submitted case is kept for the audit and cannot be deleted.", code="case_submitted")
        _write(storage, case, case)  # keep the last version in history
        _path(storage, case_id).unlink(missing_ok=True)


# --------------------------------------------------------------- screenshots

def _screenshot_owner(storage: Storage, sha: str, include_abuse: bool = True) -> tuple[Case, CaseScreenshot] | None:
    for case in list_cases(storage):
        for shot in case.screenshots:
            if shot.sha256 == sha:
                return case, shot
    if include_abuse:
        from app.services import abuse_service  # local import: abuse_service imports this module

        report = abuse_service.screenshot_owner(storage, sha)
        if report is not None:
            holder = get_case(storage, report["case_id"])
            return holder, CaseScreenshot(sha256=sha, file="", domain=f"abuse report {report['id']}", uploaded_at=now())
    return None


def add_screenshot(
    storage: Storage,
    case_id: str,
    actor: str,
    *,
    content: bytes,
    filename: str,
    content_type: str,
    domain: str,
    url_shown: str,
    taken_at: datetime | None,
    caption: str = "",
) -> Case:
    ext = SCREENSHOT_TYPES.get((content_type or "").split(";")[0].strip().lower())
    if ext is None:
        raise BusinessRuleError("Screenshots must be PNG, JPEG or WebP images.", code="bad_screenshot_type")
    if not content:
        raise BusinessRuleError("The screenshot is empty.", code="empty_screenshot")
    if len(content) > MAX_SCREENSHOT_BYTES:
        raise BusinessRuleError("Screenshots are limited to 15 MB each.", code="screenshot_too_large")
    sha = hashlib.sha256(content).hexdigest()
    with _lock:
        case = get_case(storage, case_id)
        try:
            domain_value = seed_domain(domain) if domain else case.seed_domain
        except InvalidURLError as exc:
            raise BusinessRuleError(f"Not a valid domain: {domain}", code="invalid_member") from exc
        owner = _screenshot_owner(storage, sha)
        if owner is not None:
            other_case, shot = owner
            raise ConflictError(
                f"This exact screenshot is already used for {shot.domain} in {other_case.id}. Each domain and submission "
                "needs its own screenshot (handbook: no reused screenshots).",
                code="screenshot_reused",
            )
        relative = f"screenshots/{sha}{ext}"
        try:
            atomic_write_bytes(storage.settings.data_dir / relative, content)
        except OSError as exc:
            raise StorageError(f"Could not save the screenshot: {exc}") from exc
        shot = CaseScreenshot(
            sha256=sha, file=relative, filename=filename[:200], content_type=content_type[:50], size=len(content),
            domain=domain_value, url_shown=url_shown, taken_at=taken_at, uploaded_at=now(), uploaded_by=actor, caption=caption,
        )
        updated = case.model_copy(update={
            "screenshots": [*case.screenshots, shot], "updated_at": now(), "updated_by": actor, "version": case.version + 1,
        })
        _write(storage, updated, case)
    return updated


def remove_screenshot(storage: Storage, case_id: str, sha: str, actor: str) -> Case:
    with _lock:
        case = get_case(storage, case_id)
        if case.status in ("submitted", "updated"):
            raise BusinessRuleError("Screenshots of a submitted case are kept for the audit.", code="case_submitted")
        shot = next((s for s in case.screenshots if s.sha256 == sha), None)
        if shot is None:
            raise RecordNotFoundError("No such screenshot in this case.")
        remaining = [s for s in case.screenshots if s.sha256 != sha]
        updated = case.model_copy(update={"screenshots": remaining, "updated_at": now(), "updated_by": actor, "version": case.version + 1})
        _write(storage, updated, case)
        if _screenshot_owner(storage, sha) is None:  # also kept when an abuse report holds the same file
            (storage.settings.data_dir / shot.file).unlink(missing_ok=True)
    return updated


def screenshot_path(storage: Storage, case_id: str, sha: str) -> tuple[Path, str]:
    case = get_case(storage, case_id)
    for shot in case.screenshots:
        if shot.sha256 == sha:
            return storage.settings.data_dir / shot.file, shot.content_type or "application/octet-stream"
    raise RecordNotFoundError("No such screenshot in this case.")


# ---------------------------------------------------------------- readiness

def readiness(storage: Storage, case: Case) -> dict[str, Any]:
    """Basic completeness (the full pre-submit checklist is T1.11). Missing items block 'ready'."""
    missing: list[str] = []
    warnings: list[str] = []
    if case.category_claim == "tidak_yakin":
        warnings.append("Category is 'tidak_yakin': choose judol / penipuan / ilegal_lain when the evidence is clear.")
    if case.found_at is None:
        missing.append("found_at: when the team found the seed (ISO time with time zone).")
    if not case.summary.strip():
        missing.append("summary: 2-4 sentences on what the site is and why it is illegal.")
    if not case.claims:
        missing.append("claims: at least one item code with evidence.")
    if not case.screenshots:
        missing.append("screenshots: at least one browser screenshot with the URL bar and time visible.")
    shot_domains = {s.domain for s in case.screenshots}
    if case.screenshots and case.seed_domain not in shot_domains:
        missing.append(f"a screenshot of the seed {case.seed_domain} itself.")
    for claim in case.claims:
        if not (claim.evidence_ref.strip() or claim.quote.strip()):
            missing.append(f"{claim.item_code}: evidence reference or verbatim quote.")
    unverified = [m.domain for m in case.members if m.role != "seed" and not m.verified]
    if unverified:
        warnings.append(f"{len(unverified)} cluster member(s) not verified yet: {', '.join(unverified[:5])}.")
    for shot in case.screenshots:
        if not shot.url_shown or shot.taken_at is None:
            warnings.append(f"Screenshot {shot.sha256[:10]}…: record the URL and time shown on it.")
    return {"ready": not missing, "missing": missing, "warnings": warnings}
