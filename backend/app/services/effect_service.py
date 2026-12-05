"""Effect verification (T2.2): re-check a submitted seed against its baseline (ACT_NXDOMAIN / ACT_BLOCK).

* Passive only: one public DNS-over-HTTPS query (dns.google, A record) plus the same single-GET site
  check used everywhere else. Nothing else is contacted.
* Every check is kept, append-only, in ``data/effect_checks.json``, so the before/after comparison
  can be shown to the organizers during the audit (6-14 Dec). The candidate's own site snapshot (the
  dossier's "active" proof) is never overwritten.
* An effect is suggested only *after action, against a baseline*:
  - the seed has a first submission whose baseline showed the site active;
  - at least one abuse report was sent before the check;
  - ACT_NXDOMAIN: the latest check is NXDOMAIN, or HTTP 5xx on every check over at least
    ``PERMANENT_SPAN`` with no other result in between ("5xx permanen");
  - ACT_BLOCK: the latest check shows an ISP / Komdigi block page **and** the person who ran it
    confirmed this computer was on an Indonesian connection ("dari jejaring Indonesia").
* These are suggestions for the score estimator only; a person adds the claim.
"""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timedelta
from typing import Any

from app.models.case import Case
from app.models.common import now
from app.models.enums import SiteStatus
from app.services import case_service, signals_service, site_check_service
from app.services.csv_storage import Storage
from app.services.errors import StorageError
from app.utils.atomic import atomic_write_bytes

CHECKS_FILE = "effect_checks.json"
PERMANENT_SPAN = timedelta(hours=24)
ACTIVE_STATUSES = {SiteStatus.LIVE.value, SiteStatus.REDIRECTED.value, SiteStatus.PROTECTED.value}
_lock = threading.RLock()


def _load(storage: Storage) -> list[dict[str, Any]]:
    try:
        return json.loads((storage.settings.data_dir / CHECKS_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(storage: Storage, checks: list[dict[str, Any]]) -> None:
    try:
        atomic_write_bytes(storage.settings.data_dir / CHECKS_FILE, json.dumps(checks, ensure_ascii=False, indent=1).encode("utf-8"))
    except OSError as exc:
        raise StorageError(f"Could not save the effect checks: {exc}") from exc


def outcome(dns_status: str, site_status: str, http_status: int | None) -> str:
    """nxdomain | blocked | server_error | active | parked | unreachable | error"""
    if dns_status == "NXDOMAIN":
        return "nxdomain"
    if site_status == SiteStatus.BLOCKED.value:
        return "blocked"
    if http_status is not None and http_status >= 500 and site_status in (SiteStatus.DOWN.value, SiteStatus.ERROR.value):
        return "server_error"
    if site_status in ACTIVE_STATUSES:
        return "active"
    if site_status == SiteStatus.PARKED.value:
        return "parked"
    if site_status == SiteStatus.DOWN.value:
        return "unreachable"  # no response / not resolved by this computer: not an effect by itself
    return "error"


def _dns(storage: Storage, domain: str) -> dict[str, Any]:
    try:
        records = signals_service.dns_lookup(storage.settings, domain, types=("A",))
    except Exception as exc:  # noqa: BLE001 - a failed lookup is recorded, never fatal
        return {"status": "error", "a": [], "error": str(exc)[:300]}
    if records.get("status") == ["NXDOMAIN"]:
        return {"status": "NXDOMAIN", "a": []}
    return {"status": "ok" if records.get("A") else "no_a", "a": records.get("A", [])}


def recheck(storage: Storage, case_id: str, actor: str, indonesian_network: bool = False, remark: str = "") -> dict[str, Any]:
    """One passive re-check of the seed, stored with the time and who ran it."""
    case = case_service.get_case(storage, case_id)
    dns = _dns(storage, case.seed_domain)
    snapshot = site_check_service.check_site(case.seed_domain, storage.settings)
    check = {
        "id": uuid.uuid4().hex[:12],
        "case_id": case.id,
        "seed_domain": case.seed_domain,
        "checked_at": snapshot.checked_at.isoformat(),
        "checked_by": actor,
        "outcome": outcome(dns["status"], snapshot.status.value, snapshot.http_status),
        "site_status": snapshot.status.value,
        "http_status": snapshot.http_status,
        "final_url": snapshot.final_url,
        "note": (snapshot.note or snapshot.error)[:300],
        "raw_sha256": snapshot.raw_sha256,
        "dns": dns,
        "indonesian_network": bool(indonesian_network),
        "remark": remark.strip()[:500],
    }
    with _lock:
        checks = _load(storage)
        checks.append(check)
        _save(storage, checks)
    return check


def recheck_submitted(storage: Storage, actor: str, indonesian_network: bool = False, remark: str = "") -> list[dict[str, Any]]:
    """Re-check every submitted seed once (manual "scheduled" round during the audit)."""
    return [recheck(storage, case.id, actor, indonesian_network, remark)
            for case in case_service.list_cases(storage) if case.status in ("submitted", "updated")]


def _first_submission(storage: Storage, case: Case) -> dict[str, Any] | None:
    from app.services import submission_log_service  # local import: the log imports the dossier/score services

    news = [e for e in submission_log_service.entries(storage)
            if e["kind"] == "new" and (e["case_id"] == case.id or e["seed_domain"] == case.seed_domain)]
    return min(news, key=lambda e: e["submitted_at"], default=None)


def _first_action(storage: Storage, case: Case) -> datetime | None:
    from app.services import abuse_service  # local import: abuse_service imports the case services

    times = [datetime.fromisoformat(r["sent_at"]) for r in abuse_service.reports_for_case(storage, case.id) if r["sent_at"]]
    return min(times, default=None)


def assess(storage: Storage, case: Case) -> dict[str, Any]:
    """Baseline vs re-checks, and which ACT_* effects the checks support (with the reason or what is missing)."""
    submission = _first_submission(storage, case)
    baseline = (submission or {}).get("baseline")
    first_action = _first_action(storage, case)
    checks = sorted((c for c in _load(storage) if c["case_id"] == case.id), key=lambda c: c["checked_at"])
    effects: dict[str, str] = {}
    missing: list[str] = []
    if submission is None:
        missing.append("No submission recorded yet: the baseline is taken when the first submission is logged.")
    elif not baseline or baseline.get("site_status") not in ACTIVE_STATUSES:
        missing.append(f"The baseline at submission was not active ({(baseline or {}).get('site_status') or 'unknown'}): "
                       "no before/after effect can be shown.")
    if first_action is None:
        missing.append("No abuse report marked sent: an effect only counts after an action.")
    after = [c for c in checks if first_action is not None and datetime.fromisoformat(c["checked_at"]) >= first_action]
    if not checks:
        missing.append("No re-check yet.")
    elif first_action is not None and not after:
        missing.append("No re-check after the first abuse report was sent.")
    latest = after[-1] if after else None
    if not missing and latest is not None:
        stamp = latest["checked_at"][:16].replace("T", " ")
        if latest["outcome"] == "nxdomain":
            effects["ACT_NXDOMAIN"] = f"NXDOMAIN at {stamp} (public DoH), baseline {baseline['site_status']} at submission"
        run: list[dict[str, Any]] = []
        for check in reversed(after):
            if check["outcome"] != "server_error":
                break
            run.append(check)
        if len(run) >= 2:
            span = datetime.fromisoformat(run[0]["checked_at"]) - datetime.fromisoformat(run[-1]["checked_at"])
            if span >= PERMANENT_SPAN:
                effects.setdefault("ACT_NXDOMAIN", f"HTTP 5xx on {len(run)} checks over {span.total_seconds() / 3600:.0f} h "
                                                   f"(until {stamp}), baseline {baseline['site_status']} at submission")
            else:
                missing.append(f"HTTP 5xx on {len(run)} checks over less than {PERMANENT_SPAN.total_seconds() / 3600:.0f} h: re-check later "
                               "to show it is permanent.")
        elif latest["outcome"] == "server_error":
            missing.append("HTTP 5xx once: re-check later (and at least a day apart) to show it is permanent.")
        if latest["outcome"] == "blocked":
            if latest["indonesian_network"]:
                effects["ACT_BLOCK"] = f"ISP / Komdigi block page at {stamp} from an Indonesian connection ({latest['final_url']})"
            else:
                missing.append("Block page seen, but the check was not confirmed as run from an Indonesian connection.")
    return {
        "case_id": case.id,
        "seed_domain": case.seed_domain,
        "submitted_at": (submission or {}).get("submitted_at"),
        "baseline": baseline,
        "first_action_at": first_action.isoformat() if first_action else None,
        "checks": checks,
        "effects": effects,
        "missing": missing,
        "reminder": "Effects are suggestions: add ACT_NXDOMAIN / ACT_BLOCK yourself as an evidence update with these checks.",
    }


def evidence(storage: Storage, case: Case) -> dict[str, str]:
    return assess(storage, case)["effects"]
