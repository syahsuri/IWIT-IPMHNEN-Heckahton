"""Candidate intelligence: passive site check + AI assessment.

* The latest site snapshot and AI assessment of each candidate are kept in
  ``data/intel/<candidate id>.json`` (regenerable; not part of the CSV tables).
* A summary is written to the candidate's ``site_*`` / ``ai_*`` fields so the
  list can filter and sort on it. These writes keep the candidate's
  ``updated_at`` (they are not human edits), so a teammate's open edit dialog
  is not invalidated by a background check.
* A reachable site's snapshot is also saved as an evidence record with the text
  capture attached, so the team's documentation stays traceable.
* Nothing here changes the internal review status: a person decides.
"""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any

from app.models.candidate import Candidate
from app.models.common import now
from app.models.enums import EvidenceQuality, SiteStatus
from app.models.evidence import Evidence
from app.services import ai_service, site_check_service
from app.services.activity_service import log_activity
from app.services.ai_service import AIAssessment
from app.services.candidate_service import get_candidate
from app.services.csv_storage import Storage
from app.services.errors import AppError, RecordNotFoundError, StorageError
from app.services.evidence_service import EVIDENCE_DIR
from app.services.site_check_service import SiteSnapshot
from app.utils.atomic import atomic_write_bytes

# A snapshot of these is worth keeping as evidence (the site answered with content).
EVIDENCE_STATUSES = frozenset(
    {SiteStatus.LIVE, SiteStatus.REDIRECTED, SiteStatus.PROTECTED, SiteStatus.BLOCKED, SiteStatus.PARKED}
)
MAX_TRIAGE = 50

_file_lock = threading.Lock()


@dataclass(slots=True)
class TriageItem:
    id: str
    normalized_url: str = ""
    site_status: SiteStatus | None = None
    site_note: str = ""
    final_url: str = ""
    evidence_id: str | None = None
    ai_category: str = ""
    ai_verdict: str | None = None
    ai_confidence: int | None = None
    ai_summary: str = ""
    error: str = ""


@dataclass(slots=True)
class TriageResult:
    items: list[TriageItem] = field(default_factory=list)
    checked: int = 0
    assessed: int = 0
    failed: int = 0


# ------------------------------------------------------------------- storage

def _path(storage: Storage, candidate_id: str):
    return storage.settings.intel_dir / f"{candidate_id}.json"


def load_intel(storage: Storage, candidate_id: str) -> dict[str, Any]:
    """``{"site": SiteSnapshot | None, "ai": AIAssessment | None}`` for a candidate."""
    path = _path(storage, candidate_id)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    site = ai = None
    try:
        site = SiteSnapshot.from_json(raw["site"]) if raw.get("site") else None
    except (KeyError, TypeError, ValueError):
        site = None
    try:
        ai = AIAssessment.from_json(raw["ai"]) if raw.get("ai") else None
    except (KeyError, TypeError, ValueError):
        ai = None
    return {"site": site, "ai": ai}


def _save_intel(storage: Storage, candidate_id: str, *, site: SiteSnapshot | None = None, ai: AIAssessment | None = None) -> None:
    with _file_lock:
        path = _path(storage, candidate_id)
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raw = {}
        if site is not None:
            raw["site"] = site.to_json()
        if ai is not None:
            raw["ai"] = ai.to_json()
        try:
            atomic_write_bytes(path, json.dumps(raw, ensure_ascii=False, indent=1).encode("utf-8"))
        except OSError as exc:
            raise StorageError(f"Could not save intel for {candidate_id}: {exc}") from exc


def delete_intel(storage: Storage, candidate_id: str) -> None:
    try:
        _path(storage, candidate_id).unlink(missing_ok=True)
    except OSError:
        pass


def _site_fields(snapshot: SiteSnapshot) -> dict[str, Any]:
    return {
        "site_status": snapshot.status,
        "site_checked_at": snapshot.checked_at,
        "site_title": snapshot.title[:300],
        "site_final_url": snapshot.final_url[:2000],
    }


def _ai_fields(assessment: AIAssessment) -> dict[str, Any]:
    return {
        "ai_category": assessment.category[:100],
        "ai_verdict": assessment.verdict,
        "ai_confidence": assessment.confidence,
        "ai_summary": assessment.summary[:2000],
        "ai_assessed_at": assessment.assessed_at,
    }


def _write_fields(storage: Storage, changes_by_id: dict[str, dict[str, Any]]) -> dict[str, Candidate]:
    """Write system fields in one step, keeping each candidate's ``updated_at``."""
    if not changes_by_id:
        return {}
    with storage.candidates.locked():
        rows: dict[str, dict[str, Any]] = {}
        for candidate_id, changes in changes_by_id.items():
            current = storage.candidates.get(candidate_id)
            if current is None:  # deleted meanwhile
                continue
            rows[candidate_id] = {**changes, "updated_at": current.updated_at}
        if not rows:
            return {}
        updated = storage.candidates.update_rows(rows, reason="")
    return {c.id: c for c in updated}  # type: ignore[misc]


def _save_snapshots_as_evidence(
    storage: Storage, pairs: list[tuple[Candidate, SiteSnapshot]], actor: str
) -> dict[str, str]:
    """One evidence record (with the text capture attached) per reachable site."""
    pairs = [(c, s) for c, s in pairs if s.status in EVIDENCE_STATUSES]
    if not pairs:
        return {}
    items = []
    for candidate, snap in pairs:
        notes = [f"Result: {snap.status.value}" + (f" ({snap.note})" if snap.note else "")]
        notes.append(f"Requested {snap.requested_url} -> final {snap.final_url or '-'} (HTTP {snap.http_status})")
        if snap.keyword_hits:
            notes.append("Keyword hits: " + "; ".join(f"{k}: {', '.join(v)}" for k, v in snap.keyword_hits.items()))
        if snap.js_redirect:
            notes.append(f"Script redirect target: {snap.js_redirect}")
        description = f"Passive site check: {snap.status.value}"
        if snap.title:
            description += f" - \"{snap.title[:200]}\""
        strong_signal = bool(snap.likely_category) and snap.status in (SiteStatus.LIVE, SiteStatus.REDIRECTED)
        items.append(
            Evidence(
                candidate_id=candidate.id,
                source_url=snap.final_url if snap.final_url.lower().startswith(("http://", "https://")) else "",
                description=description,
                discovered_at=snap.checked_at,
                quality=EvidenceQuality.MODERATE if strong_signal else EvidenceQuality.WEAK,
                researcher=actor[:100],
                investigation_notes="\n".join(notes)[:10000],
            )
        )
    created: list[Evidence] = storage.evidence.bulk_create(items, reason="")  # type: ignore[assignment]
    references: dict[str, dict[str, Any]] = {}
    stamp = now().strftime("%Y%m%dT%H%M%S")
    for evidence, (_, snap) in zip(created, pairs, strict=True):
        reference = f"{EVIDENCE_DIR}/{evidence.id}/{stamp}_site-check.txt"
        try:
            atomic_write_bytes(storage.settings.data_dir / reference, snap.as_text().encode("utf-8"))
        except OSError:
            continue
        references[evidence.id] = {"file_reference": reference}
    if references:
        storage.evidence.update_rows(references, reason="")
    return {evidence.candidate_id: evidence.id for evidence in created}


# ------------------------------------------------------------------ features

def check_candidate(storage: Storage, candidate_id: str, actor: str, save_evidence: bool = True):
    candidate = get_candidate(storage, candidate_id)
    snapshot = site_check_service.check_site(candidate.normalized_url, storage.settings)
    _save_intel(storage, candidate_id, site=snapshot)
    evidence = _save_snapshots_as_evidence(storage, [(candidate, snapshot)], actor) if save_evidence else {}
    updated = _write_fields(storage, {candidate_id: _site_fields(snapshot)}).get(candidate_id, candidate)
    log_activity(
        storage, actor, "candidate.site_checked", "candidate", candidate_id,
        f"{snapshot.status.value}" + (f" ({snapshot.note})" if snapshot.note else "") + f"; final {snapshot.final_url or '-'}",
    )
    return updated, snapshot, evidence.get(candidate_id)


def assess_candidate(storage: Storage, candidate_id: str, actor: str):
    candidate = get_candidate(storage, candidate_id)
    snapshot = load_intel(storage, candidate_id)["site"]
    assessment = ai_service.assess(
        storage.settings, candidate.normalized_url, snapshot.to_json() if snapshot else None, _notes(storage, candidate)
    )
    _save_intel(storage, candidate_id, ai=assessment)
    updated = _write_fields(storage, {candidate_id: _ai_fields(assessment)}).get(candidate_id, candidate)
    log_activity(
        storage, actor, "candidate.ai_assessed", "candidate", candidate_id,
        f"{assessment.verdict.value} {assessment.confidence}% - {assessment.category}",
    )
    return updated, assessment


def triage(
    storage: Storage,
    ids: list[str],
    actor: str,
    *,
    check_site: bool = True,
    assess: bool = True,
    save_evidence: bool = True,
) -> TriageResult:
    """Check and/or assess several candidates concurrently; one CSV write at the end."""
    ids = list(dict.fromkeys(ids))[:MAX_TRIAGE]
    by_id = {c.id: c for c in storage.candidates.view().models}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise RecordNotFoundError(f"No candidate with id '{missing[0]}'.")
    candidates: list[Candidate] = [by_id[i] for i in ids]  # type: ignore[misc]
    items = {c.id: TriageItem(id=c.id, normalized_url=c.normalized_url) for c in candidates}
    changes: dict[str, dict[str, Any]] = {c.id: {} for c in candidates}
    result = TriageResult()
    snapshots: dict[str, SiteSnapshot | None] = {}

    if check_site:
        with ThreadPoolExecutor(max_workers=storage.settings.site_check_workers) as pool:
            checked = list(pool.map(lambda c: site_check_service.check_site(c.normalized_url, storage.settings), candidates))
        for candidate, snap in zip(candidates, checked, strict=True):
            snapshots[candidate.id] = snap
            _save_intel(storage, candidate.id, site=snap)
            changes[candidate.id].update(_site_fields(snap))
            item = items[candidate.id]
            item.site_status, item.site_note, item.final_url = snap.status, snap.note, snap.final_url
        result.checked = len(checked)
        if save_evidence:
            evidence = _save_snapshots_as_evidence(storage, [(c, snapshots[c.id]) for c in candidates], actor)  # type: ignore[misc]
            for candidate_id, evidence_id in evidence.items():
                items[candidate_id].evidence_id = evidence_id
    else:
        for candidate in candidates:
            snapshots[candidate.id] = load_intel(storage, candidate.id)["site"]

    if assess:
        if not storage.settings.ai_configured:
            raise ai_service.AINotConfiguredError(
                "The AI assistant is not configured. Set IWIT_AI_API_KEY in backend/.env and restart the API."
            )
        notes = {c.id: _notes(storage, c) for c in candidates}

        def run(candidate: Candidate) -> AIAssessment | str:
            snap = snapshots.get(candidate.id)
            try:
                return ai_service.assess(storage.settings, candidate.normalized_url, snap.to_json() if snap else None, notes[candidate.id])
            except AppError as exc:
                return exc.message

        with ThreadPoolExecutor(max_workers=storage.settings.ai_workers) as pool:
            outcomes = list(pool.map(run, candidates))
        for candidate, outcome in zip(candidates, outcomes, strict=True):
            item = items[candidate.id]
            if isinstance(outcome, str):
                item.error = outcome
                result.failed += 1
                continue
            _save_intel(storage, candidate.id, ai=outcome)
            changes[candidate.id].update(_ai_fields(outcome))
            item.ai_category, item.ai_verdict = outcome.category, outcome.verdict.value
            item.ai_confidence, item.ai_summary = outcome.confidence, outcome.summary
            result.assessed += 1

    _write_fields(storage, {k: v for k, v in changes.items() if v})
    result.items = [items[i] for i in ids]
    log_activity(
        storage, actor, "candidate.triaged", "candidate", ",".join(ids)[:50],
        f"{len(ids)} candidates; site checks {result.checked}, AI assessments {result.assessed}, failed {result.failed}; "
        f"ids: {', '.join(ids)}",
    )
    return result


def record_checks(
    storage: Storage,
    entries: list[tuple[Candidate, SiteSnapshot, AIAssessment | None]],
    actor: str,
    save_evidence: bool = True,
) -> list[TriageItem]:
    """Store site checks (and AI assessments) that were made *before* the candidates were recorded.

    Used by auto-discovery's quality gate: hosts are checked first and only the ones that pass
    become candidates, so their results are attached here without contacting the sites again.
    """
    if not entries:
        return []
    items: list[TriageItem] = []
    changes: dict[str, dict[str, Any]] = {}
    for candidate, snap, assessment in entries:
        _save_intel(storage, candidate.id, site=snap, ai=assessment)
        fields = _site_fields(snap)
        item = TriageItem(
            id=candidate.id, normalized_url=candidate.normalized_url,
            site_status=snap.status, site_note=snap.note, final_url=snap.final_url,
        )
        if assessment is not None:
            fields.update(_ai_fields(assessment))
            item.ai_category, item.ai_verdict = assessment.category, assessment.verdict.value
            item.ai_confidence, item.ai_summary = assessment.confidence, assessment.summary
        changes[candidate.id] = fields
        items.append(item)
    if save_evidence:
        evidence = _save_snapshots_as_evidence(storage, [(c, s) for c, s, _ in entries], actor)
        for item in items:
            item.evidence_id = evidence.get(item.id)
    _write_fields(storage, changes)
    ids = [item.id for item in items]
    assessed = sum(1 for _, _, a in entries if a is not None)
    log_activity(
        storage, actor, "candidate.triaged", "candidate", ",".join(ids)[:50],
        f"{len(ids)} candidates checked before recording; AI assessments {assessed}; ids: {', '.join(ids)}",
    )
    return items


def _notes(storage: Storage, candidate: Candidate) -> str:
    parts = [candidate.evidence_notes, candidate.reviewer_notes]
    for evidence in storage.evidence.view().models:
        if evidence.candidate_id == candidate.id and not evidence.description.startswith("Passive site check"):
            parts.append(f"- {evidence.description}")
    return "\n".join(p for p in parts if p and p.strip())[:1500]
