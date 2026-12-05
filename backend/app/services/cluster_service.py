"""Cluster builder + validator (T1.7): which domains of a case are tied together, and by what.

Signals come from each member's collected passive signals (``signals_service``). Classes
(handbook A.2, "kelas sinyal"):

* ``content`` - tracker IDs (GA4/UA/GTM/AdSense/Meta/TikTok/...), favicon mmh3;
* ``certificate`` - the same certificate covers both domains (crt.sh SAN);
* ``infrastructure`` - same IP or NS pair: **weak** (shared hosting / Cloudflare), never enough alone;
* ``apk`` - same Play Store package or APK file;
* ``name_pattern`` - a series of names (``slot123a``/``slot123b``): the same stem with digits/letters varied.

Rules (handbook 6 + Lampiran A):

* a cluster built on weak signals only is rejected;
* ``KLASTER_SIG1``: one strong shared signal; ``KLASTER_SIG2``: shared signals from >=2 independent
  classes (at least one strong);
* ``KLASTER_3``: >=3 domains **each** with >=2 classes (at least one strong);
* ``KLASTER_10``: >=10 domains verified by a person and tied by a strong signal;
* members are deduplicated by eTLD+1 (the case does that); ``cluster_claim`` lists the verified,
  connected domains.

It also warns when another case of the team shares strong signals (same cluster: points are capped
at 20 per cluster and the audit checks "many seeds in one cluster").
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any

from app.models.case import Case
from app.services import case_service, signals_service
from app.services.csv_storage import Storage
from app.services.url_normalizer import InvalidURLError, seed_domain

CLASSES = ("content", "certificate", "infrastructure", "apk", "name_pattern")
WEAK_CLASSES = frozenset({"infrastructure"})
CONTENT_TRACKERS = frozenset({"ga4", "ua", "gtm", "adsense", "meta_pixel", "tiktok_pixel", "yandex_metrika", "histats", "statcounter"})
MIN_STEM = 4

Signals = dict[str, set[str]]  # class -> values


@dataclass
class DomainSignals:
    domain: str
    candidate_id: str | None
    collected: bool
    signals: Signals = field(default_factory=lambda: defaultdict(set))


def _candidate_index(storage: Storage) -> dict[str, str]:
    index: dict[str, str] = {}
    for candidate in storage.candidates.view().models:
        try:
            index.setdefault(seed_domain(candidate.normalized_url), candidate.id)
        except InvalidURLError:
            continue
    return index


def signals_of(data: dict[str, Any] | None) -> Signals:
    """Class -> values from one collected signals document (cert links are added pairwise later)."""
    out: Signals = defaultdict(set)
    if not data:
        return out
    page = data.get("page") or {}
    for tracker in page.get("trackers", []):
        if tracker.get("kind") in CONTENT_TRACKERS:
            out["content"].add(f"{tracker['kind']}:{tracker['value']}")
    favicon = data.get("favicon") or {}
    if favicon.get("mmh3") is not None:
        out["content"].add(f"favicon:{favicon['mmh3']}")
    dns = data.get("dns") or {}
    for ip in dns.get("A", []) or []:
        out["infrastructure"].add(f"ip:{ip}")
    if dns.get("NS"):
        out["infrastructure"].add("ns:" + ",".join(sorted(dns["NS"])))
    for app in page.get("apps", []):
        value = app.get("value", "")
        if app.get("kind") == "apk_link":
            value = value.rsplit("/", 1)[-1].lower()
        if value:
            out["apk"].add(f"{app.get('kind')}:{value}")
    return out


def name_stem(domain: str) -> str:
    """The name without TLD, digits and short variable tails: 'slot123a.com' and 'slot777.net' -> 'slot'."""
    label = domain.split(".", 1)[0].lower()
    label = re.sub(r"^xn--", "", label)
    stem = re.sub(r"[\d\-_]+", "", label)
    return stem if len(stem) >= MIN_STEM else ""


def gather(storage: Storage, case: Case) -> list[DomainSignals]:
    index = _candidate_index(storage)
    members: list[DomainSignals] = []
    for member in case.members:
        candidate_id = member.candidate_id or index.get(member.domain)
        data = signals_service.load(storage.settings, candidate_id) if candidate_id else None
        entry = DomainSignals(member.domain, candidate_id, data is not None)
        for cls, values in signals_of(data).items():
            entry.signals[cls] |= values
        members.append(entry)
    # Certificates: a cert listing two members ties them (also when only one side collected).
    by_domain = {m.domain: m for m in members}
    for m in members:
        data = signals_service.load(storage.settings, m.candidate_id) if m.candidate_id else None
        for other, ids in ((data or {}).get("certs") or {}).get("co_domains", {}).items():
            if other in by_domain and other != m.domain:
                for cert_id in ids:
                    m.signals["certificate"].add(f"crt:{cert_id}")
                    by_domain[other].signals["certificate"].add(f"crt:{cert_id}")
    # Name series.
    stems: dict[str, list[str]] = defaultdict(list)
    for m in members:
        stem = name_stem(m.domain)
        if stem:
            stems[stem].append(m.domain)
    for stem, domains in stems.items():
        if len(domains) >= 2:
            for domain in domains:
                by_domain[domain].signals["name_pattern"].add(f"stem:{stem}")
    return members


def evaluate(storage: Storage, case: Case, members: list[DomainSignals] | None = None) -> dict[str, Any]:
    members = members if members is not None else gather(storage, case)
    owners: dict[tuple[str, str], set[str]] = defaultdict(set)
    for m in members:
        for cls, values in m.signals.items():
            for value in values:
                owners[(cls, value)].add(m.domain)
    shared = [
        {"class": cls, "value": value, "domains": sorted(domains), "weak": cls in WEAK_CLASSES}
        for (cls, value), domains in sorted(owners.items())
        if len(domains) >= 2
    ]
    verified = {m.domain for m in case.members if m.verified or m.role == "seed"}
    per_domain: dict[str, dict[str, Any]] = {}
    for m in members:
        classes = sorted({s["class"] for s in shared if m.domain in s["domains"]})
        strong = [c for c in classes if c not in WEAK_CLASSES]
        per_domain[m.domain] = {
            "candidate_id": m.candidate_id,
            "signals_collected": m.collected,
            "classes": classes,
            "strong_classes": strong,
            "evidence": [s for s in shared if m.domain in s["domains"]][:20],
            "verified": m.domain in verified,
            "connected": bool(strong),
        }
    shared_classes = sorted({s["class"] for s in shared})
    strong_classes = [c for c in shared_classes if c not in WEAK_CLASSES]
    multi = [d for d, info in per_domain.items() if len(info["classes"]) >= 2 and info["strong_classes"]]
    connected_verified = sorted(d for d, info in per_domain.items() if info["connected"] and info["verified"])

    supports = {
        "KLASTER_SIG1": bool(strong_classes),
        "KLASTER_SIG2": len(shared_classes) >= 2 and bool(strong_classes),
        "KLASTER_3": len(multi) >= 3,
        "KLASTER_10": len(connected_verified) >= 10,
    }
    reasons = {
        "KLASTER_SIG1": f"strong shared classes: {', '.join(strong_classes) or 'none'}",
        "KLASTER_SIG2": f"shared classes: {', '.join(shared_classes) or 'none'}",
        "KLASTER_3": f"{len(multi)} domain(s) with >=2 classes (needs 3): {', '.join(sorted(multi)[:10])}",
        "KLASTER_10": f"{len(connected_verified)} verified + connected domain(s) (needs 10)",
    }
    warnings: list[str] = []
    if shared and not strong_classes:
        warnings.append("Only weak signals (same IP / name servers) tie these domains: that is not a cluster.")
    missing = [m.domain for m in members if not m.collected]
    if missing:
        warnings.append(f"No signals collected yet for: {', '.join(missing[:8])} (run a site check, then collect signals).")
    loose = [d for d, info in per_domain.items() if not info["connected"] and len(members) > 1]
    if loose:
        warnings.append(f"Not tied to the others by a strong signal: {', '.join(loose[:8])}. Remove them or find evidence.")
    unverified = [d for d, info in per_domain.items() if info["connected"] and not info["verified"]]
    if unverified:
        warnings.append(f"Connected but not verified by a person: {', '.join(unverified[:8])}.")
    warnings.extend(_other_cases_warning(storage, case, members))
    return {
        "case_id": case.id,
        "seed_domain": case.seed_domain,
        "domains": len(members),
        "shared_signals": shared,
        "per_domain": per_domain,
        "classes": shared_classes,
        "strong_classes": strong_classes,
        "supports": supports,
        "reasons": reasons,
        "cluster_claim": connected_verified if connected_verified else [case.seed_domain],
        "warnings": warnings,
    }


def _strong_values(members: list[DomainSignals]) -> set[tuple[str, str]]:
    return {(cls, v) for m in members for cls, values in m.signals.items() if cls not in WEAK_CLASSES | {"name_pattern"} for v in values}


def _other_cases_warning(storage: Storage, case: Case, members: list[DomainSignals]) -> list[str]:
    mine = _strong_values(members)
    if not mine:
        return []
    out = []
    for other in case_service.list_cases(storage):
        if other.id == case.id:
            continue
        common = mine & _strong_values(gather(storage, other))
        if common:
            sample = ", ".join(f"{c}:{v}" for c, v in sorted(common)[:3])
            out.append(
                f"{other.id} ({other.seed_domain}) shares signals with this case ({sample}): probably the same cluster. "
                "Points are capped at 20 per cluster and many seeds in one cluster is an audit flag; merge them."
            )
    return out


def suggest_members(storage: Storage, case: Case, limit: int = 30) -> list[dict[str, Any]]:
    """Candidates outside the case that share a strong signal with a member (possible mirrors)."""
    members = gather(storage, case)
    mine = _strong_values(members)
    inside = {m.domain for m in members}
    if not mine:
        return []
    found: dict[str, dict[str, Any]] = {}
    for candidate in storage.candidates.view().models:
        try:
            domain = seed_domain(candidate.normalized_url)
        except InvalidURLError:
            continue
        if domain in inside or domain in found:
            continue
        data = signals_service.load(storage.settings, candidate.id)
        if not data:
            continue
        theirs = {(cls, v) for cls, values in signals_of(data).items() if cls not in WEAK_CLASSES for v in values}
        common = mine & theirs
        if common:
            found[domain] = {"domain": domain, "candidate_id": candidate.id, "shared": [f"{c}:{v}" for c, v in sorted(common)][:5]}
        if len(found) >= limit:
            break
    return list(found.values())
