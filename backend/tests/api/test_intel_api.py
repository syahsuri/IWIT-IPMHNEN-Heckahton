from __future__ import annotations

import json

import httpx
import pytest

from app.services import ai_service, site_check_service
from tests.conftest import create_candidate, create_submission

PAGE = """<html><head><title>Slot Gacor Maxwin</title></head>
<body>Daftar slot online, deposit pulsa, bonus new member, rtp live, jackpot.
<a href="https://mirror-gacor.net/">alt</a></body></html>"""


@pytest.fixture
def fake_web(monkeypatch):
    """Every site answers with the gambling page; the AI answers with a fixed verdict."""
    monkeypatch.setattr(site_check_service, "_resolve", lambda host: ["93.184.216.34"])

    def site(request: httpx.Request) -> httpx.Response:
        if request.url.host == "dead.id":
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=PAGE)

    monkeypatch.setattr(
        site_check_service, "http_client",
        lambda settings: httpx.Client(transport=httpx.MockTransport(site), follow_redirects=False),
    )
    calls: list[dict] = []

    def ai(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        calls.append(body)
        reply = {"category": "Judi Online", "verdict": "likely_illegal", "confidence": 90, "summary": "Situs slot.",
                 "indicators": ["deposit pulsa"], "evidence_notes": "Halaman menawarkan slot dengan deposit pulsa."}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})

    monkeypatch.setattr(ai_service, "http_client", lambda settings: httpx.Client(transport=httpx.MockTransport(ai)))
    return calls


@pytest.fixture
def ai_env(monkeypatch):
    monkeypatch.setenv("IWIT_AI_API_KEY", "test-key")


def test_ai_status_never_reveals_key(ai_env, client):
    body = client.get("/api/ai/status").json()
    assert body == {"configured": True, "model": "deepseek/deepseek-v4.1-flash:uncensored", "provider": "api.netra.sh"}


def test_ai_status_unconfigured(client):
    assert client.get("/api/ai/status").json()["configured"] is False


def test_site_check_updates_candidate_and_saves_evidence(client, fake_web):
    candidate = create_candidate(client, "slot-gacor.id")
    response = client.post(f"/api/candidates/{candidate['id']}/site-check", json={"save_evidence": True})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["site"]["status"] == "Live"
    assert body["site"]["likely_category"] == "Judi Online"
    assert body["candidate"]["site_status"] == "Live"
    assert body["candidate"]["site_title"] == "Slot Gacor Maxwin"
    # A system check is not a human edit: the optimistic-concurrency version is kept.
    assert body["candidate"]["updated_at"] == candidate["updated_at"]

    detail = client.get(f"/api/candidates/{candidate['id']}").json()
    assert len(detail["evidence"]) == 1
    evidence = detail["evidence"][0]
    assert evidence["id"] == body["evidence_id"]
    assert evidence["description"].startswith("Passive site check: Live")
    assert evidence["quality"] == "Moderate"
    file = client.get(f"/api/evidence/{evidence['id']}/file")
    assert file.status_code == 200 and "IWIT passive site check" in file.text

    intel = client.get(f"/api/candidates/{candidate['id']}/intel").json()
    assert intel["site"]["outbound_domains"] == ["mirror-gacor.net"]
    assert intel["ai"] is None

    # Evidence from the check satisfies the evidence gate for approval.
    approved = client.patch(f"/api/candidates/{candidate['id']}", json={"internal_status": "Approved"})
    assert approved.status_code == 200


def test_site_check_of_dead_site_saves_no_evidence(client, fake_web):
    candidate = create_candidate(client, "dead.id")
    body = client.post(f"/api/candidates/{candidate['id']}/site-check").json()
    assert body["site"]["status"] == "Down"
    assert body["evidence_id"] is None
    assert client.get(f"/api/candidates/{candidate['id']}").json()["evidence"] == []


def test_ai_assess_requires_configuration(client):
    candidate = create_candidate(client, "slot-gacor.id")
    response = client.post(f"/api/candidates/{candidate['id']}/ai-assess")
    assert response.status_code == 503
    assert response.json()["code"] == "ai_not_configured"


def test_ai_assess_uses_snapshot_and_stores_result(ai_env, client, fake_web):
    candidate = create_candidate(client, "slot-gacor.id")
    client.post(f"/api/candidates/{candidate['id']}/site-check")
    response = client.post(f"/api/candidates/{candidate['id']}/ai-assess")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["ai"]["verdict"] == "Likely illegal"
    assert body["ai"]["used_site_snapshot"] is True
    assert body["candidate"]["ai_verdict"] == "Likely illegal"
    assert body["candidate"]["ai_confidence"] == 90
    assert body["candidate"]["internal_status"] == "New"  # advice never changes the review status
    assert "Slot Gacor Maxwin" in fake_web[0]["messages"][1]["content"]

    listed = client.get("/api/candidates", params={"ai_verdict": "Likely illegal"}).json()
    assert [c["id"] for c in listed["items"]] == [candidate["id"]]


def test_triage_batch(ai_env, client, fake_web):
    a = create_candidate(client, "slot-a.id")
    b = create_candidate(client, "dead.id")
    response = client.post("/api/triage", json={"ids": [a["id"], b["id"]], "check_site": True, "assess": True})
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["checked"] == 2 and body["assessed"] == 2 and body["failed"] == 0
    items = {i["id"]: i for i in body["items"]}
    assert items[a["id"]]["site_status"] == "Live" and items[a["id"]]["evidence_id"]
    assert items[b["id"]]["site_status"] == "Down" and items[b["id"]]["evidence_id"] is None
    assert items[a["id"]]["ai_confidence"] == 90

    ordered = client.get("/api/candidates", params={"sort": "ai_confidence", "order": "desc"}).json()["items"]
    assert ordered[0]["ai_confidence"] == 90


def test_triage_unknown_id_is_404(client):
    assert client.post("/api/triage", json={"ids": ["CAN-999999"], "assess": False}).status_code == 404


def test_deleting_candidate_removes_intel(client, fake_web, tmp_path):
    candidate = create_candidate(client, "dead.id")
    client.post(f"/api/candidates/{candidate['id']}/site-check")
    intel_file = tmp_path / "api-data" / "intel" / f"{candidate['id']}.json"
    assert intel_file.exists()
    assert client.delete(f"/api/candidates/{candidate['id']}").status_code == 204
    assert not intel_file.exists()


def test_old_candidates_file_without_new_columns_still_works(client, fake_web, tmp_path):
    old_header = (
        "id,original_url,normalized_url,domain,category,discovery_source,discovery_date,researcher,evidence_url,"
        "evidence_notes,evidence_quality,internal_status,priority,submission_status,submission_timestamp,"
        "official_rejection_reason,reviewer_notes,created_at,updated_at\n"
    )
    row = "CAN-000001,lama.id,lama.id,lama.id,Gambling,,,,,,,New,Medium,Not Submitted,,,,2026-11-20T09:00:00+07:00,2026-11-20T09:00:00+07:00\n"
    (tmp_path / "api-data" / "candidates.csv").write_text(old_header + row, encoding="utf-8")
    listed = client.get("/api/candidates").json()["items"]
    assert listed[0]["site_status"] is None and listed[0]["ai_verdict"] is None
    client.post("/api/candidates/CAN-000001/site-check")
    assert client.get("/api/candidates/CAN-000001").json()["site_status"] == "Live"


# ------------------------------------------------------------------ discovery

def test_discovery_extract_and_add(client):
    create_candidate(client, "known-slot.id")
    text = "Promo: https://www.Known-Slot.id/daftar dan gacor77[.]net serta s.id/abc"
    body = client.post("/api/discovery/extract", json={"text": text}).json()
    statuses = {r["normalized"]: r["status"] for r in body["rows"]}
    assert statuses == {"known-slot.id": "recorded", "gacor77.net": "new", "s.id": "shortener"}
    assert body["counts"]["new"] == 1

    added = client.post(
        "/api/discovery/candidates",
        json={"urls": ["gacor77.net", "known-slot.id"], "category": "Judi Online", "discovery_source": "WA spam"},
    )
    assert added.status_code == 201
    result = added.json()
    assert [c["normalized_url"] for c in result["created"]] == ["gacor77.net"]
    assert result["skipped"][0]["reason"] == "Already recorded internally"


def test_discovery_queries_fall_back_to_templates(client):
    body = client.post("/api/discovery/queries", json={"category": "Judi Online", "count": 3}).json()
    assert body["source"] == "templates" and len(body["queries"]) == 3
    assert "not configured" in body["notice"]


def test_discovery_queries_with_ai(ai_env, client, monkeypatch):
    reply = {"queries": [{"query": '"slot gacor" daftar', "note": "promo"}]}
    monkeypatch.setattr(
        ai_service, "http_client",
        lambda s: httpx.Client(transport=httpx.MockTransport(
            lambda r: httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})
        )),
    )
    body = client.post("/api/discovery/queries", json={"category": "Judi Online"}).json()
    assert body == {"source": "ai", "queries": [{"query": '"slot gacor" daftar', "note": "promo"}], "notice": ""}


# ---------------------------------------------------------- URL related check

def test_url_check_reports_path_and_subdomain_variants(client):
    create_candidate(client, "situs.id/a")
    create_submission(client, "m.situs.id")
    body = client.post("/api/urls/check", json={"url": "https://situs.id/b"}).json()
    relations = {(r["relation"], r["kind"], r["normalized_url"]) for r in body["related_matches"]}
    assert relations == {("path_variant", "candidate", "situs.id/a"), ("subdomain_variant", "submission", "m.situs.id")}
    assert body["is_internal_duplicate"] is False
