"""T1.7: cluster classes are derived from collected signals, per domain (sample-dossier L4-L6)."""

from __future__ import annotations

from app.services import cluster_service, signals_service
from tests.conftest import create_candidate


def _signals(client, domain: str, *, ga4: str = "", ip: str = "", certs: dict | None = None, favicon: int | None = None, apk: str = "") -> str:
    from app.dependencies import get_storage

    candidate = create_candidate(client, domain)
    trackers = [{"kind": "ga4", "value": ga4, "quote": ga4, "offset": 0, "source": "raw:x", "note": "", "extra": {}}] if ga4 else []
    apps = [{"kind": "play_store", "value": apk, "quote": apk, "offset": 0, "source": "raw:x", "note": "", "extra": {}}] if apk else []
    data = {
        "candidate_id": candidate["id"],
        "page": {"trackers": trackers, "apps": apps},
        "dns": {"A": [ip]} if ip else {},
        "certs": {"co_domains": certs or {}},
        "favicon": {"mmh3": favicon} if favicon is not None else {},
    }
    signals_service.save(get_storage().settings, candidate["id"], data)
    return candidate["id"]


def _case(client, seed: str, members: list[str], verified: bool = True) -> dict:
    case = client.post("/api/cases", json={"seed": seed}).json()
    body = {"members": [{"domain": d, "verified": verified} for d in members]}
    return client.patch(f"/api/cases/{case['id']}", json=body).json()


def test_classes_per_domain_and_klaster_3(client):
    # a, b, c: same GA4 + same certificate; d: same GA4 only; e: nothing shared
    _signals(client, "seed-a.com", ga4="G-AAA111", certs={"mirror-b.net": ["101"], "mirror-c.org": ["101"]})
    _signals(client, "mirror-b.net", ga4="G-AAA111")
    _signals(client, "mirror-c.org", ga4="G-AAA111")
    _signals(client, "mirror-d.io", ga4="G-AAA111")
    _signals(client, "stray-e.xyz", ga4="G-ZZZ999")
    case = _case(client, "seed-a.com", ["mirror-b.net", "mirror-c.org", "mirror-d.io", "stray-e.xyz"])
    result = client.get(f"/api/cases/{case['id']}/cluster").json()
    per = result["per_domain"]
    assert per["seed-a.com"]["classes"] == ["certificate", "content"]
    assert per["mirror-b.net"]["classes"] == ["certificate", "content"]
    assert per["mirror-d.io"]["classes"] == ["content"]  # no certificate class: not in the SAN data (L5)
    assert per["stray-e.xyz"]["classes"] == [] and not per["stray-e.xyz"]["connected"]
    assert result["supports"] == {"KLASTER_SIG1": True, "KLASTER_SIG2": True, "KLASTER_3": True, "KLASTER_10": False}
    assert result["cluster_claim"] == ["mirror-b.net", "mirror-c.org", "mirror-d.io", "seed-a.com"]
    assert any("stray-e.xyz" in w for w in result["warnings"])


def test_two_class_domains_below_three_is_not_klaster_3(client):
    _signals(client, "one-a.com", ga4="G-BBB222", certs={"two-b.net": ["7"]})
    _signals(client, "two-b.net", ga4="G-BBB222")
    _signals(client, "three-c.org", ga4="G-BBB222")
    case = _case(client, "one-a.com", ["two-b.net", "three-c.org"])
    result = client.get(f"/api/cases/{case['id']}/cluster").json()
    assert result["supports"]["KLASTER_3"] is False and "2 domain(s)" in result["reasons"]["KLASTER_3"]


def test_weak_signals_alone_are_not_a_cluster(client):
    _signals(client, "weak-a.com", ip="104.21.1.1")
    _signals(client, "weak-b.net", ip="104.21.1.1")
    case = _case(client, "weak-a.com", ["weak-b.net"])
    result = client.get(f"/api/cases/{case['id']}/cluster").json()
    assert result["shared_signals"][0]["weak"] is True
    assert result["supports"]["KLASTER_SIG1"] is False and result["supports"]["KLASTER_SIG2"] is False
    assert any("Only weak signals" in w for w in result["warnings"])


def test_klaster_10_lists_every_verified_domain(client):
    domains = [f"maxwin{i}x.com" for i in range(11)]
    for domain in domains:
        _signals(client, domain, favicon=-123456)
    case = _case(client, domains[0], domains[1:])
    result = client.get(f"/api/cases/{case['id']}/cluster").json()
    assert result["supports"]["KLASTER_10"] is True
    assert len(result["cluster_claim"]) == 11  # all of them, not "5 because of space" (L4)
    unverified = _case(client, "other-seed.com", [], verified=False)
    assert unverified["members"][0]["role"] == "seed"


def test_unverified_members_do_not_count_for_klaster_10(client):
    domains = [f"gacor{i}y.net" for i in range(10)]
    for domain in domains:
        _signals(client, domain, apk="com.gacor.app")
    case = _case(client, domains[0], domains[1:], verified=False)
    result = client.get(f"/api/cases/{case['id']}/cluster").json()
    assert result["supports"]["KLASTER_10"] is False and result["strong_classes"] == ["apk", "name_pattern"]
    assert any("not verified" in w for w in result["warnings"])


def test_warns_about_another_case_in_the_same_cluster_and_suggests_members(client):
    _signals(client, "first-seed.com", ga4="G-CCC333")
    _signals(client, "second-seed.net", ga4="G-CCC333")
    _signals(client, "loose-mirror.org", ga4="G-CCC333")
    first = _case(client, "first-seed.com", [])
    _case(client, "second-seed.net", [])
    result = client.get(f"/api/cases/{first['id']}/cluster").json()
    assert any("CASE-0002" in w and "same cluster" in w for w in result["warnings"])
    suggested = {s["domain"] for s in result["suggestions"]}
    assert {"second-seed.net", "loose-mirror.org"} <= suggested


def test_name_stems():
    assert cluster_service.name_stem("slot123a.com") == "slota"
    assert cluster_service.name_stem("maxwin88.net") == "maxwin"
    assert cluster_service.name_stem("ab12.com") == ""
