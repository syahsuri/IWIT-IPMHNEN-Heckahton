"""Submission log for the official platform (T1.12). People submit on the platform; this records it.

* ``new``: the first submission of a seed. Team-wide 5-minute cooldown between new submissions and a
  counter toward the 60 full-point submissions (later ones count x0.5).
* ``update``: an evidence update of a submitted seed: at most 5 per submission.
* ``resubmit``: the same seed again: idempotent on the platform (no points, no cooldown); recorded
  with a warning.
* Each entry references an archived dossier version (``data/dossiers``) by id **and** sha256; the
  file is re-hashed when recording so the evidence sent is provably the archived one (Don't #13).
* A baseline snapshot (site status, HTTP, block page, DNS + manual Safe Browsing / ``site:`` count /
  Play Store status) is kept to prove effects later (ACT_NXDOMAIN / ACT_BLOCK).

Entries are append-only: only ``platform_submission_id`` and ``note`` can be filled in later.
"""

from __future__ import annotations

import hashlib
import json
import threading
import uuid
from datetime import datetime, timedelta
from typing import Any

from app.models.common import now
from app.models.enums import SiteStatus
from app.services import case_service, cluster_service, dossier_service, intel_service, item_codes, signals_service
from app.services.csv_storage import Storage
from app.services.errors import BusinessRuleError, ConflictError, RecordNotFoundError, StorageError
from app.utils.atomic import atomic_write_bytes

LOG_FILE = "submission_log.json"
_lock = threading.RLock()


def _rules() -> dict[str, Any]:
    rules = item_codes.scoring_rules()
    return {
        "cooldown": timedelta(minutes=int(rules["cooldown_minutes_between_new_submissions"])),
        "full_point_submissions": int(rules["full_point_submissions_per_team"]),
        "max_updates": int(rules["max_evidence_updates_per_submission"]),
    }


def _load(storage: Storage) -> list[dict[str, Any]]:
    try:
        return json.loads((storage.settings.data_dir / LOG_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def _save(storage: Storage, entries: list[dict[str, Any]]) -> None:
    try:
        atomic_write_bytes(storage.settings.data_dir / LOG_FILE, json.dumps(entries, ensure_ascii=False, indent=1).encode("utf-8"))
    except OSError as exc:
        raise StorageError(f"Could not save the submission log: {exc}") from exc


def entries(storage: Storage, case_id: str | None = None) -> list[dict[str, Any]]:
    items = _load(storage)
    return [e for e in items if case_id is None or e["case_id"] == case_id]


def status(storage: Storage, at: datetime | None = None) -> dict[str, Any]:
    rules = _rules()
    at = at or now()
    items = _load(storage)
    news = [e for e in items if e["kind"] == "new"]
    last_new = max((datetime.fromisoformat(e["submitted_at"]) for e in news), default=None)
    next_allowed = last_new + rules["cooldown"] if last_new else None
    remaining = max(0, int((next_allowed - at).total_seconds())) if next_allowed else 0
    return {
        "new_submissions": len(news),
        "full_point_limit": rules["full_point_submissions"],
        "full_point_remaining": max(0, rules["full_point_submissions"] - len(news)),
        "last_new_at": last_new.isoformat() if last_new else None,
        "next_new_allowed_at": next_allowed.isoformat() if next_allowed else None,
        "cooldown_remaining_seconds": remaining,
        "max_updates_per_submission": rules["max_updates"],
    }


def _baseline(storage: Storage, case_id: str, manual: dict[str, Any]) -> dict[str, Any]:
    case = case_service.get_case(storage, case_id)
    index = cluster_service._candidate_index(storage)  # noqa: SLF001
    seed_member = next((m for m in case.members if m.role == "seed"), None)
    candidate_id = (seed_member.candidate_id if seed_member else None) or index.get(case.seed_domain)
    snapshot = intel_service.load_intel(storage, candidate_id)["site"] if candidate_id else None
    signals = signals_service.load(storage.settings, candidate_id) if candidate_id else None
    return {
        "site_status": snapshot.status.value if snapshot else None,
        "http_status": snapshot.http_status if snapshot else None,
        "checked_at": snapshot.checked_at.isoformat() if snapshot else None,
        "block_page": bool(snapshot and snapshot.status is SiteStatus.BLOCKED),
        "final_url": snapshot.final_url if snapshot else None,
        "raw_sha256": snapshot.raw_sha256 if snapshot else None,
        "dns": (signals or {}).get("dns"),
        "safe_browsing": manual.get("safe_browsing") or "",
        "google_site_count": manual.get("google_site_count"),
        "play_store_status": manual.get("play_store_status") or "",
    }


def record(
    storage: Storage,
    case_id: str,
    actor: str,
    *,
    dossier_version_id: str,
    kind: str | None = None,
    submitted_at: datetime | None = None,
    platform_submission_id: str = "",
    note: str = "",
    manual_baseline: dict[str, Any] | None = None,
    override_cooldown: bool = False,
) -> dict[str, Any]:
    rules = _rules()
    submitted_at = submitted_at or now()
    if submitted_at.tzinfo is None:
        submitted_at = submitted_at.replace(tzinfo=storage.settings.tz)
    with _lock:
        case = case_service.get_case(storage, case_id)
        pdf_path = dossier_service.version_file(storage, case_id, dossier_version_id, "pdf")
        claims_path = dossier_service.version_file(storage, case_id, dossier_version_id, "claims.json")
        meta_versions = {v["id"]: v for v in dossier_service.list_versions(storage, case_id)}
        meta = meta_versions.get(dossier_version_id)
        pdf_sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
        claims_sha = hashlib.sha256(claims_path.read_bytes()).hexdigest()
        if meta is None or meta.get("pdf_sha256") != pdf_sha or meta.get("claims_sha256") != claims_sha:
            raise ConflictError("The archived dossier no longer matches its recorded hash; regenerate it.", code="dossier_modified")
        items = _load(storage)
        mine = [e for e in items if e["case_id"] == case_id or e["seed_domain"] == case.seed_domain]
        has_new = any(e["kind"] == "new" for e in mine)
        if kind is None:
            kind = "update" if has_new else "new"
        if kind not in ("new", "update", "resubmit"):
            raise BusinessRuleError("kind must be new, update or resubmit.", code="bad_kind")
        warnings: list[str] = []
        if kind == "new" and has_new:
            kind = "resubmit"
            warnings.append("This seed was already submitted: re-submitting is idempotent (no extra points, no cooldown).")
        if kind in ("update", "resubmit") and not has_new:
            raise BusinessRuleError("Record the first (new) submission of this seed before an update.", code="no_first_submission")
        if kind == "update":
            updates = sum(1 for e in mine if e["kind"] == "update")
            if updates >= rules["max_updates"]:
                raise BusinessRuleError(f"This submission already has {updates} evidence updates (max {rules['max_updates']}).", code="update_limit")
        if kind == "new":
            state = status(storage, submitted_at)
            if state["cooldown_remaining_seconds"] > 0 and not override_cooldown:
                raise BusinessRuleError(
                    f"Cooldown: the next new submission is allowed at {state['next_new_allowed_at']} "
                    f"({state['cooldown_remaining_seconds']} s left). If the platform accepted it anyway, record it with override.",
                    code="cooldown_active",
                )
            position = state["new_submissions"] + 1
            if position > rules["full_point_submissions"]:
                warnings.append(f"Submission #{position}: beyond {rules['full_point_submissions']} full-point submissions, it counts x0.5.")
        entry = {
            "id": uuid.uuid4().hex[:12],
            "case_id": case_id,
            "seed_domain": case.seed_domain,
            "kind": kind,
            "submitted_at": submitted_at.isoformat(),
            "recorded_at": now().isoformat(),
            "recorded_by": actor,
            "platform_submission_id": platform_submission_id.strip(),
            "dossier_version_id": dossier_version_id,
            "pdf_sha256": pdf_sha,
            "claims_sha256": claims_sha,
            "claims": [c.item_code for c in case.claims],
            "baseline": _baseline(storage, case_id, manual_baseline or {}),
            "note": note.strip()[:2000],
            "warnings": warnings,
        }
        items.append(entry)
        _save(storage, items)
        if kind in ("new", "update"):
            case_service.update_case(storage, case_id, {"status": "submitted" if kind == "new" else "updated"}, actor, None, internal=True)
    return entry


def annotate(storage: Storage, entry_id: str, platform_submission_id: str | None, note: str | None) -> dict[str, Any]:
    with _lock:
        items = _load(storage)
        entry = next((e for e in items if e["id"] == entry_id), None)
        if entry is None:
            raise RecordNotFoundError("No such submission log entry.")
        if platform_submission_id is not None:
            if entry["platform_submission_id"] and entry["platform_submission_id"] != platform_submission_id.strip():
                raise ConflictError("The platform submission id is already recorded and cannot be changed.", code="id_locked")
            entry["platform_submission_id"] = platform_submission_id.strip()
        if note is not None:
            entry["note"] = note.strip()[:2000]
        _save(storage, items)
    return entry
