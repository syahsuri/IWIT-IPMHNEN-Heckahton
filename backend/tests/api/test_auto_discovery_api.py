from __future__ import annotations

import json
import threading
from datetime import date

import httpx
import pytest

from app.services import ai_service, auto_discovery_service as auto, discovery_service, site_check_service
from tests.conftest import create_candidate

GAMBLING = "Slot gacor maxwin, deposit pulsa, rtp live, jackpot, scatter"

# Who links to whom (front pages). Every listed site is a gambling page.
LINKS = {
    "slot-a.id": ["slot-b.net", "facebook.com"],
    "slot-b.net": ["slot-c.org"],
    "slot-c.org": ["slot-d.io"],
    "slot-d.io": [],
    "gacor-new.com": [],
}


def page_for(host: str) -> str:
    links = "".join(f'<a href="https://{h}/">x</a>' for h in LINKS.get(host, []))
    return f"<html><head><title>{host}</title></head><body>{GAMBLING} {links}</body></html>"


@pytest.fixture
def web(monkeypatch):
    """Fake internet: gambling sites from LINKS answer, everything else is down; crt.sh and AI are mocked."""
    monkeypatch.setattr(auto, "sleep", lambda seconds: None)
    monkeypatch.setattr(site_check_service, "_resolve", lambda host: ["93.184.216.34"])

    def site(request: httpx.Request) -> httpx.Response:
        host = request.url.host.removeprefix("www.")
        if host not in LINKS:
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=page_for(host))

    monkeypatch.setattr(
        site_check_service, "http_client",
        lambda settings: httpx.Client(transport=httpx.MockTransport(site), follow_redirects=False),
    )
    today = date.today().isoformat()
    ct_data = {
        "%gacor%": [{"name_value": "gacor-new.com\n*.gacor-new.com", "not_before": today}, {"name_value": "gacor-dead.com", "not_before": today}],
        "%maxwin%": [{"name_value": "maxwin-old.id", "not_before": today}],
    }
    ct_queries: list[str] = []

    def ct(request: httpx.Request) -> httpx.Response:
        query = request.url.params["q"]
        ct_queries.append(query)
        return httpx.Response(200, json=ct_data.get(query, []))

    monkeypatch.setattr(discovery_service, "ct_client", lambda settings: httpx.Client(transport=httpx.MockTransport(ct)))

    def ai(request: httpx.Request) -> httpx.Response:
        reply = {"category": "Judi Online", "verdict": "likely_illegal", "confidence": 80, "summary": "slot"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})

    monkeypatch.setattr(ai_service, "http_client", lambda settings: httpx.Client(transport=httpx.MockTransport(ai)))
    return ct_queries


def wait(client, job_id: str) -> dict:
    from app.dependencies import get_storage

    auto.manager_for(get_storage()).wait(job_id, timeout=30)
    return client.get(f"/api/auto/jobs/{job_id}").json()


def test_crtsh_batch_adds_checks_and_labels_sources(client, web):
    create_candidate(client, "maxwin-old.id")  # already recorded -> skipped
    response = client.post("/api/auto/crtsh", json={"keywords": ["Gacor", "maxwin", "gacor"], "category": "Judi Online"})
    assert response.status_code == 202, response.text
    job = wait(client, response.json()["id"])
    assert job["status"] == "done", job
    assert web == ["%gacor%", "%maxwin%"]  # keywords cleaned and de-duplicated
    progress = job["progress"]
    assert progress["found"] == 3 and progress["added"] == 2 and progress["skipped"] == 1
    assert progress["checked"] == 2 and progress["reachable"] == 1
    assert progress["assessed"] == 0  # AI not configured: skipped, not an error

    by_url = {c["normalized_url"]: c for c in client.get("/api/candidates", params={"page_size": 50}).json()["items"]}
    assert by_url["gacor-new.com"]["discovery_source"] == "Auto crt.sh: gacor"
    assert by_url["gacor-new.com"]["category"] == "Judi Online"
    assert by_url["gacor-new.com"]["site_status"] == "Live"
    assert by_url["gacor-dead.com"]["site_status"] == "Down"
    assert sorted(job["created_ids"]) == sorted([by_url["gacor-new.com"]["id"], by_url["gacor-dead.com"]["id"]])

    stats = {row["source"]: row for row in client.get("/api/auto/sources").json()}
    assert stats["Auto: crt.sh batch"] == {"source": "Auto: crt.sh batch", "candidates": 2, "reachable": 1, "likely_illegal": 0, "submitted": 0, "valid": 0}


def test_crtsh_asks_again_once_when_the_answer_is_empty(client, web):
    job = wait(client, client.post("/api/auto/crtsh", json={"keywords": ["nothing", "gacor"]}).json()["id"])
    assert job["status"] == "done"
    assert web == ["%nothing%", "%nothing%", "%gacor%"]  # a busy crt.sh answers [] instead of an error
    assert job["progress"]["added"] == 2


def test_crtsh_rejects_bad_keywords(client):
    response = client.post("/api/auto/crtsh", json={"keywords": ["ok-word", "a b"]})
    assert response.status_code == 422


def test_snowball_follows_links_to_the_depth_limit(client, web, monkeypatch):
    monkeypatch.setenv("IWIT_AI_API_KEY", "k")  # AI on for this run
    from app.config import get_settings
    from app.dependencies import get_storage

    get_settings.cache_clear()
    get_storage.cache_clear()
    seed = create_candidate(client, "slot-a.id", category="Judi Online", researcher="Ani", evidence_notes="Situs slot", internal_status="Approved")
    client.post(f"/api/candidates/{seed['id']}/site-check")

    seeds = client.get("/api/auto/seeds").json()
    assert [(s["id"], s["reason"]) for s in seeds] == [(seed["id"], "Team: Approved")]

    response = client.post("/api/auto/snowball", json={"depth": 2, "max_domains": 50})
    assert response.status_code == 202, response.text
    job = wait(client, response.json()["id"])
    assert job["status"] == "done", job
    urls = {c["normalized_url"]: c for c in client.get("/api/candidates", params={"page_size": 50}).json()["items"]}
    # depth 1: slot-b.net (facebook.com is a common platform), depth 2: slot-c.org; slot-d.io would be depth 3
    assert set(urls) == {"slot-a.id", "slot-b.net", "slot-c.org"}
    assert urls["slot-b.net"]["discovery_source"] == "Auto snowball: from slot-a.id (depth 1)"
    assert urls["slot-c.org"]["discovery_source"] == "Auto snowball: from slot-b.net (depth 2)"
    assert urls["slot-b.net"]["category"] == "Judi Online" and urls["slot-b.net"]["researcher"] == "Ani"
    assert urls["slot-c.org"]["ai_verdict"] == "Likely illegal"
    assert job["progress"]["added"] == 2 and job["progress"]["assessed"] == 2
    assert any("Depth 2 done" in line for line in job["log"])


def test_snowball_respects_domain_budget(client, web):
    seed = create_candidate(client, "slot-a.id", evidence_notes="x", internal_status="Ready to Submit")
    job = client.post("/api/auto/snowball", json={"seed_ids": [seed["id"]], "depth": 3, "max_domains": 1}).json()
    job = wait(client, job["id"])
    assert job["status"] == "done"
    assert job["progress"]["added"] == 1
    assert any("limit" in line for line in job["log"])


def test_snowball_without_seeds_fails_clearly(client, web):
    job = wait(client, client.post("/api/auto/snowball", json={}).json()["id"])
    assert job["status"] == "failed"
    assert "No seeds" in job["message"]


def test_one_job_per_kind_and_stop(client, web, monkeypatch):
    release = threading.Event()
    started = threading.Event()

    def slow(storage, job):
        started.set()
        while not job.stop_requested and not release.is_set():
            release.wait(0.01)

    monkeypatch.setitem(auto.RUNNERS, "crtsh", slow)
    first = client.post("/api/auto/crtsh", json={"keywords": ["gacor"]}).json()
    started.wait(5)
    second = client.post("/api/auto/crtsh", json={"keywords": ["gacor"]})
    assert second.status_code == 409 and second.json()["code"] == "job_running"
    stopped = client.post(f"/api/auto/jobs/{first['id']}/stop").json()
    assert stopped["status"] == "stopping"
    final = wait(client, first["id"])
    assert final["status"] == "stopped"
    assert [j["id"] for j in client.get("/api/auto/jobs").json()] == [first["id"]]


def test_unknown_job_is_404(client):
    assert client.get("/api/auto/jobs/nope").status_code == 404


def test_source_family_labels():
    assert auto.source_family("Auto crt.sh: gacor") == "Auto: crt.sh batch"
    assert auto.source_family("Auto snowball: from x (depth 1)") == "Auto: snowball"
    assert auto.source_family("Linked from slot.id") == "Linked from a checked site"
    assert auto.source_family("Google") == "Other / manual"
    assert auto.source_family("") == "Not recorded"
