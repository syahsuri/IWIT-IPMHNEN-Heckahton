"""Deterministic score estimator (T1.8). Implements item_codes.json ``scoring_rules``; never uses the AI.

Per submission (one case = one seed = one cluster):

1. only catalog codes with ``allowed: true`` count;
2. ``ACT_*`` milestones: only the highest counts (not the sum);
3. a 5-point item counts only next to a valid 1-4 point item in the same submission;
4. a ``JURI`` item counts only next to a valid ``AUTO`` item in the same submission;
5. the total is capped at 20 per cluster.

Team level: the 4 best clusters count in full, the 5th and later at x0.5; submissions after the
60th at x0.5; a cluster another team reported first earns confirmation credit only (x0.1, max 5).

It also proposes the safest claim set from the evidence the case actually has (AUTO first, then
SEMI; nothing without evidence; never DEEP_*) and lists evidenced-but-unclaimed items (sample L11).
The organizers' verification decides the real score: this is an estimate for planning.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from app.models.case import Case
from app.models.enums import SiteStatus
from app.services import cluster_service, intel_service, item_codes, signals_service
from app.services.csv_storage import Storage

CLASS_PRIORITY = {"AUTO": 0, "SEMI": 1, "JURI": 2}


@dataclass
class Line:
    code: str
    points: int
    cls: str
    counted: float
    reason: str = ""


@dataclass
class Estimate:
    lines: list[Line] = field(default_factory=list)
    raw_total: int = 0
    before_cap: float = 0
    total: float = 0
    cap: int = 20
    notes: list[str] = field(default_factory=list)


def estimate_claims(codes: list[str]) -> Estimate:
    """Score of one submission's claimed codes under the handbook rules."""
    rules = item_codes.scoring_rules()
    cap = int(rules["cap_per_cluster"])
    catalog = item_codes.catalog()
    est = Estimate(cap=cap)
    valid: list[item_codes.ItemCode] = []
    seen: set[str] = set()
    for code in codes:
        code = code.strip().upper()
        item = catalog.get(code)
        if code in seen:
            est.lines.append(Line(code, item.points if item else 0, item.cls if item else "?", 0, "claimed twice"))
            continue
        seen.add(code)
        if item is None:
            est.lines.append(Line(code, 0, "?", 0, "unknown code: not scored"))
        elif not item.allowed:
            est.lines.append(Line(code, item.points, item.cls, 0, "not supported (unauthorized access): never claimed"))
        else:
            valid.append(item)
    est.raw_total = sum(i.points for i in valid)
    has_1_to_4 = any(1 <= i.points <= 4 for i in valid)
    has_auto = any(i.cls == "AUTO" for i in valid)
    milestones = [i for i in valid if i.milestone]
    best_milestone = max(milestones, key=lambda i: (i.points, -CLASS_PRIORITY[i.cls]), default=None)
    for item in valid:
        counted, reason = float(item.points), ""
        if item.milestone and item is not best_milestone:
            counted, reason = 0, f"ACT milestones take the highest only ({best_milestone.code if best_milestone else '-'})"
        elif item.points == 5 and rules.get("points_5_require_valid_item_with_points_1_to_4_in_same_submission") and not has_1_to_4:
            counted, reason = 0, "a 5-point item needs a valid 1-4 point item in the same submission"
        elif item.cls == "JURI" and rules.get("juri_items_require_valid_auto_item_in_same_submission") and not has_auto:
            counted, reason = 0, "a JURI item needs a valid AUTO item in the same submission"
        est.lines.append(Line(item.code, item.points, item.cls, counted, reason))
    est.before_cap = sum(line.counted for line in est.lines)
    est.total = min(est.before_cap, cap)
    if est.before_cap > cap:
        est.notes.append(f"{est.before_cap:g} points claimed, capped at {cap} per cluster: extra claims add nothing but audit risk.")
    return est


# ---------------------------------------------------------------- evidence map

def evidence_for_case(storage: Storage, case: Case, cluster: dict[str, Any] | None = None) -> dict[str, str]:
    """item code -> why the case has evidence for it (only what the data shows)."""
    evidence: dict[str, str] = {}
    seed_member = next((m for m in case.members if m.role == "seed"), None)
    seed_candidate = seed_member.candidate_id if seed_member else None
    if not seed_candidate:
        seed_candidate = cluster_service._candidate_index(storage).get(case.seed_domain)  # noqa: SLF001
    seed_shots = [s for s in case.screenshots if s.domain == case.seed_domain]
    if seed_shots and case.summary.strip():
        evidence["EVID_BASIC"] = f"{len(seed_shots)} timestamped screenshot(s) of the seed + summary"
    snapshot = intel_service.load_intel(storage, seed_candidate)["site"] if seed_candidate else None
    if snapshot is not None and snapshot.status in (SiteStatus.LIVE, SiteStatus.REDIRECTED) and snapshot.raw_sha256:
        evidence["EVID_ACTIVE"] = f"live at {snapshot.checked_at:%Y-%m-%d %H:%M} (HTTP {snapshot.http_status}, raw {snapshot.raw_sha256[:12]}…)"
        words = snapshot.body_hits.get("Judi Online", [])
        if len(words) >= 2:
            evidence["EVID_KEYWORD"] = "gambling words in the page body: " + ", ".join(words[:6])
    member_ids = [m.candidate_id for m in case.members if m.candidate_id] or ([seed_candidate] if seed_candidate else [])
    for candidate_id in dict.fromkeys(member_ids):
        data = signals_service.load(storage.settings, candidate_id)
        if not data:
            continue
        for hint in data.get("item_hints", []):
            code = hint["code"]
            if code.startswith("KLASTER_"):
                continue  # cluster items come from the cluster evaluation below
            evidence.setdefault(code, hint["why"])
    cluster = cluster if cluster is not None else cluster_service.evaluate(storage, case)
    for code, ok in cluster["supports"].items():
        if ok:
            evidence[code] = cluster["reasons"][code]
    from app.services import abuse_service  # local import: abuse_service imports cluster/case services

    for code, why in abuse_service.evidence(storage, case).items():
        evidence.setdefault(code, why)
    from app.services import effect_service  # local import: effect_service reads the submission log

    for code, why in effect_service.evidence(storage, case).items():
        evidence.setdefault(code, why)
    for claim in case.claims:  # human-entered references (tickets etc.) count as evidence for their own code
        if claim.ref_id.strip() and claim.item_code in ("ACT_TICKET", "ACT_ADUAN"):
            evidence.setdefault(claim.item_code, f"ref_id {claim.ref_id}")
    return {code: why for code, why in evidence.items() if item_codes.validate_code(code) is None}


def suggest(evidence: dict[str, str]) -> dict[str, Any]:
    """Safest claim set up to the cap: AUTO before SEMI before JURI, higher points first, rules respected."""
    catalog = item_codes.catalog()
    cap = int(item_codes.scoring_rules()["cap_per_cluster"])
    pool = sorted(
        (catalog[c] for c in evidence if c in catalog and catalog[c].allowed),
        key=lambda i: (CLASS_PRIORITY[i.cls], -i.points, i.code),
    )
    chosen: list[str] = []
    for item in pool:
        trial = estimate_claims([*chosen, item.code])
        if trial.before_cap > estimate_claims(chosen).before_cap and estimate_claims(chosen).total < cap:
            chosen.append(item.code)
    final = estimate_claims(chosen)
    return {"codes": chosen, "total": final.total, "estimate": _est_json(final)}


def _est_json(est: Estimate) -> dict[str, Any]:
    data = asdict(est)
    return data


def case_score(storage: Storage, case: Case) -> dict[str, Any]:
    cluster = cluster_service.evaluate(storage, case)
    evidence = evidence_for_case(storage, case, cluster)
    claimed = [c.item_code for c in case.claims]
    current = estimate_claims(claimed)
    proposal = suggest(evidence)
    unsupported = [c for c in claimed if c not in evidence]
    unclaimed = [{"code": c, "why": evidence[c]} for c in evidence if c not in claimed]
    notes = list(current.notes)
    if unsupported:
        notes.append(f"Claimed without evidence found by the app: {', '.join(unsupported)} (claim-without-evidence is a correction risk).")
    if any(c.startswith("ACT_") for c in claimed) and not any(1 <= (item_codes.get(c).points if item_codes.get(c) else 0) <= 4 for c in claimed):
        notes.append("ACT milestones of 5 points need a 1-4 point item in the same submission.")
    return {
        "case_id": case.id,
        "claimed": _est_json(current),
        "suggested": proposal,
        "evidence": evidence,
        "unsupported_claims": unsupported,
        "evidenced_unclaimed": unclaimed,
        "notes": notes,
        "disclaimer": "Estimate from the handbook rules and the team's own data; the organizers' verification decides.",
    }


def team_score(storage: Storage, cases: list[Case], first_reported: dict[str, bool] | None = None) -> dict[str, Any]:
    """Team estimate: 4 best clusters in full, later ones x0.5; submissions after #60 x0.5; confirmation credit."""
    rules = item_codes.scoring_rules()
    full_clusters = int(rules["full_value_clusters_per_team"])
    later_multiplier = float(rules["cluster_5th_and_later_multiplier"])
    sub_limit = int(rules["full_point_submissions_per_team"])
    sub_multiplier = float(rules["submission_61_plus_multiplier"])
    confirmation = rules["duplicate_cluster_confirmation_credit"]
    first_reported = first_reported or {}
    rows = []
    ordered = sorted(cases, key=lambda c: (c.found_at or c.created_at))
    for position, case in enumerate(ordered, start=1):
        est = estimate_claims([c.item_code for c in case.claims])
        value = est.total
        note = ""
        if position > sub_limit:
            value *= sub_multiplier
            note = f"submission #{position} > {sub_limit}: x{sub_multiplier}"
        if first_reported.get(case.id) is False:
            value = min(value * float(confirmation["multiplier"]), float(confirmation["max_points"]))
            note = (note + "; " if note else "") + "cluster reported first by another team: confirmation credit"
        rows.append({"case_id": case.id, "seed_domain": case.seed_domain, "status": case.status, "cluster_points": value, "note": note})
    ranked = sorted(rows, key=lambda r: -r["cluster_points"])
    total = 0.0
    for index, row in enumerate(ranked):
        factor = 1.0 if index < full_clusters else later_multiplier
        row["counted"] = round(row["cluster_points"] * factor, 2)
        if factor != 1.0:
            row["note"] = (row["note"] + "; " if row["note"] else "") + f"cluster #{index + 1}: x{later_multiplier}"
        total += row["counted"]
    return {
        "total": round(total, 2),
        "clusters": ranked,
        "rules": {"full_value_clusters": full_clusters, "later_multiplier": later_multiplier, "full_point_submissions": sub_limit},
        "disclaimer": "Each case is treated as its own cluster; merge cases the cluster check says belong together.",
    }
