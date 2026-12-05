"""T1.6: cases (one per seed domain) with members, claims, screenshots and readiness."""

from __future__ import annotations

import hashlib

import httpx

from app.services import site_check_service as sc
from tests.conftest import create_candidate

PNG = b"\x89PNG\r\n\x1a\n" + b"screenshot-bytes-1"


def _case(client, seed="https://www.Slot-Gacor.co.id/daftar", **extra):
    response = client.post("/api/cases", json={"seed": seed, **extra})
    assert response.status_code == 201, response.text
    return response.json()


def _shot(client, case_id, content=PNG, domain="", **form):
    data = {"domain": domain, "url_shown": "https://slot-gacor.co.id/", "taken_at": "2026-12-05T01:10:00+07:00", **form}
    return client.post(f"/api/cases/{case_id}/screenshots", data=data, files={"file": ("shot.png", content, "image/png")})


def test_create_normalizes_seed_and_rejects_a_second_case_for_it(client):
    case = _case(client)
    assert case["id"] == "CASE-0001" and case["seed_domain"] == "slot-gacor.co.id"
    assert case["members"] == [{"domain": "slot-gacor.co.id", "candidate_id": None, "role": "seed", "verified": False, "note": ""}]
    assert case["status"] == "draft" and case["version"] == 1
    assert case["readiness"]["ready"] is False
    again = client.post("/api/cases", json={"seed": "m.slot-gacor.co.id"})  # a subdomain is the same seed
    assert again.status_code == 409 and again.json()["code"] == "seed_has_case"
    for bad in ("http://127.0.0.1", "localhost"):
        response = client.post("/api/cases", json={"seed": bad})
        assert response.status_code == 422 and response.json()["code"] == "invalid_seed"


def test_create_from_candidate_links_and_maps_category(client):
    candidate = create_candidate(client, "promo.maxwin88.com/daftar", category="Judi Online")
    response = client.post(f"/api/cases/from-candidate/{candidate['id']}")
    assert response.status_code == 201, response.text
    case = response.json()
    assert case["seed_domain"] == "maxwin88.com" and case["category_claim"] == "judol"
    assert case["members"][0]["candidate_id"] == candidate["id"] and case["found_at"]
    listed = client.get("/api/cases").json()
    assert listed[0]["id"] == case["id"] and listed[0]["readiness"]["ready"] is False


def test_members_are_deduplicated_by_registrable_domain(client):
    case = _case(client)
    members = [
        {"domain": "https://mirror1.com/x"}, {"domain": "www.mirror1.com", "verified": True},
        {"domain": "a.mirror2.pages.dev"}, {"domain": "amp.slot-gacor.co.id"},
    ]
    updated = client.patch(f"/api/cases/{case['id']}", json={"version": 1, "members": members}).json()
    assert [(m["domain"], m["role"], m["verified"]) for m in updated["members"]] == [
        ("slot-gacor.co.id", "seed", False), ("mirror1.com", "member", True), ("mirror2.pages.dev", "member", False),
    ]


def test_claims_are_validated_against_the_catalog(client):
    case = _case(client)
    url = f"/api/cases/{case['id']}"
    deep = client.patch(url, json={"claims": [{"item_code": "DEEP_ENV", "evidence_ref": "x"}]})
    assert deep.status_code == 422 and deep.json()["code"] == "invalid_item_code" and "UU ITE" in deep.json()["detail"]
    unknown = client.patch(url, json={"claims": [{"item_code": "EVID_MAGIC"}]})
    assert unknown.status_code == 422
    ticket = client.patch(url, json={"claims": [{"item_code": "ACT_TICKET", "evidence_ref": "email"}]})
    assert ticket.status_code == 422 and ticket.json()["code"] == "missing_ref_id"
    twice = client.patch(url, json={"claims": [{"item_code": "EVID_BASIC"}, {"item_code": "evid_basic"}]})
    assert twice.json()["code"] == "duplicate_claim"
    ok = client.patch(url, json={"claims": [{"item_code": "evid_basic", "evidence_ref": "screenshot"}, {"item_code": "ACT_TICKET", "ref_id": "#4821-77", "evidence_ref": "email"}]})
    assert ok.status_code == 200 and [c["item_code"] for c in ok.json()["claims"]] == ["EVID_BASIC", "ACT_TICKET"]
    codes = {c["code"]: c for c in client.get("/api/cases/item-codes").json()}
    assert codes["DEEP_GIT"]["allowed"] is False and codes["ACT_TICKET"]["needs_ref_id"] is True and len(codes) == 40


def test_claim_quotes_must_pass_the_quote_test(client, monkeypatch):
    from app.dependencies import get_storage
    from app.services import intel_service

    monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])
    page = "<html><body>Deposit BCA 1234567890 a.n. Budi Santoso</body></html>"
    monkeypatch.setattr(sc, "http_client", lambda s: httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, headers={"content-type": "text/html"}, text=page)), follow_redirects=False))
    candidate = create_candidate(client, "slot-gacor.co.id")
    client.post(f"/api/candidates/{candidate['id']}/site-check")
    sha = intel_service.load_intel(get_storage(), candidate["id"])["site"].raw_sha256
    case = _case(client)
    url = f"/api/cases/{case['id']}"
    bad = client.patch(url, json={"claims": [{"item_code": "PAY_BANK", "quote": "BCA 1234567890 a.n. Budi", "raw_sha256": "0" * 64}]})
    assert bad.status_code == 404  # unknown archive
    wrong = client.patch(url, json={"claims": [{"item_code": "PAY_BANK", "quote": "BCA 1234-5678-90", "raw_sha256": sha}]})
    assert wrong.status_code == 422 and wrong.json()["code"] == "quote_not_verbatim"
    good = client.patch(url, json={"claims": [{"item_code": "PAY_BANK", "quote": "BCA 1234567890 a.n. Budi Santoso", "raw_sha256": sha}]})
    assert good.status_code == 200


def test_optimistic_locking_and_history(client):
    case = _case(client)
    url = f"/api/cases/{case['id']}"
    assert client.patch(url, json={"version": 1, "summary": "Situs slot."}).json()["version"] == 2
    stale = client.patch(url, json={"version": 1, "summary": "Old edit"})
    assert stale.status_code == 409 and stale.json()["code"] == "version_conflict"
    history = client.get(f"{url}/history").json()
    assert [h["version"] for h in history] == [1]


def test_screenshots_stored_by_hash_and_never_reused(client):
    first = _case(client)
    second = _case(client, seed="other-slot.com")
    response = _shot(client, first["id"])
    assert response.status_code == 200, response.text
    shot = response.json()["screenshots"][0]
    assert shot["sha256"] == hashlib.sha256(PNG).hexdigest() and shot["domain"] == "slot-gacor.co.id"
    assert shot["taken_at"].startswith("2026-12-05T01:10:00")
    image = client.get(f"/api/cases/{first['id']}/screenshots/{shot['sha256']}")
    assert image.status_code == 200 and image.content == PNG
    reused = _shot(client, second["id"], domain="other-slot.com")
    assert reused.status_code == 409 and reused.json()["code"] == "screenshot_reused"
    same_case = _shot(client, first["id"], domain="mirror1.com")
    assert same_case.status_code == 409  # also not for another domain of the same case
    wrong_type = client.post(f"/api/cases/{first['id']}/screenshots", files={"file": ("x.gif", b"GIF89a", "image/gif")})
    assert wrong_type.status_code == 422
    removed = client.delete(f"/api/cases/{first['id']}/screenshots/{shot['sha256']}").json()
    assert removed["screenshots"] == []
    assert _shot(client, second["id"], domain="other-slot.com").status_code == 200  # free again once removed


def test_ready_requires_completeness_and_submitted_is_set_by_the_log(client):
    case = _case(client, category_claim="judol")
    url = f"/api/cases/{case['id']}"
    early = client.patch(url, json={"status": "ready"})
    assert early.status_code == 422 and early.json()["code"] == "case_not_ready"
    assert client.patch(url, json={"status": "submitted"}).json()["code"] == "status_by_submission_log"
    _shot(client, case["id"])
    full = client.patch(url, json={
        "found_at": "2026-12-05T00:40:00+07:00", "summary": "Situs slot gacor dengan deposit QRIS.",
        "claims": [{"item_code": "EVID_BASIC", "evidence_ref": "screenshot"}],
    }).json()
    assert full["readiness"] == {"ready": True, "missing": [], "warnings": []}
    assert client.patch(url, json={"status": "ready"}).json()["status"] == "ready"


def test_delete_case(client):
    case = _case(client)
    assert client.delete(f"/api/cases/{case['id']}").status_code == 204
    assert client.get(f"/api/cases/{case['id']}").status_code == 404
    assert client.get("/api/cases/../../etc").status_code == 404


def test_case_score_uses_the_evidence_the_case_has(client, monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])
    page = "<html><body>Slot gacor maxwin, deposit pulsa, RTP live</body></html>"
    monkeypatch.setattr(sc, "http_client", lambda s: httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, headers={"content-type": "text/html"}, text=page)), follow_redirects=False))
    candidate = create_candidate(client, "slot-gacor.co.id", category="Judi Online")
    client.post(f"/api/candidates/{candidate['id']}/site-check")
    case = client.post(f"/api/cases/from-candidate/{candidate['id']}").json()
    _shot(client, case["id"])
    client.patch(f"/api/cases/{case['id']}", json={"summary": "Situs slot.", "claims": [{"item_code": "PAY_QRIS", "evidence_ref": "x"}]})
    score = client.get(f"/api/cases/{case['id']}/score").json()
    assert {"EVID_BASIC", "EVID_ACTIVE", "EVID_KEYWORD"} <= set(score["evidence"])
    assert score["unsupported_claims"] == ["PAY_QRIS"]
    assert score["claimed"]["total"] == 4
    assert score["suggested"]["codes"] == ["EVID_ACTIVE", "EVID_BASIC", "EVID_KEYWORD"] and score["suggested"]["total"] == 3
    assert {u["code"] for u in score["evidenced_unclaimed"]} == {"EVID_BASIC", "EVID_ACTIVE", "EVID_KEYWORD"}
    team = client.get("/api/cases/team-score").json()
    assert team["total"] == 4 and team["clusters"][0]["case_id"] == case["id"]
