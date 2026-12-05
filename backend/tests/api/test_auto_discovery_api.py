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


# Extra front pages (host -> HTML) and crt.sh answers (query -> rows) that a test can add.
PAGES: dict[str, str] = {}
CT_EXTRA: dict[str, list[dict]] = {}


def page_for(host: str) -> str:
    if host in PAGES:
        return PAGES[host]
    links = "".join(f'<a href="https://{h}/">x</a>' for h in LINKS.get(host, []))
    return f"<html><head><title>{host}</title></head><body>{GAMBLING} {links}</body></html>"


@pytest.fixture
def web(monkeypatch):
    """Fake internet: gambling sites from LINKS answer, everything else is down; crt.sh and AI are mocked."""
    monkeypatch.setattr(auto, "sleep", lambda seconds: None)
    monkeypatch.setattr(site_check_service, "_resolve", lambda host: ["93.184.216.34"])
    PAGES.clear()
    CT_EXTRA.clear()

    def site(request: httpx.Request) -> httpx.Response:
        host = request.url.host.removeprefix("www.")
        if host not in LINKS and host not in PAGES:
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
        return httpx.Response(200, json=CT_EXTRA.get(query) or ct_data.get(query, []))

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
    assert progress["found"] == 3 and progress["added"] == 1 and progress["skipped"] == 1
    assert progress["checked"] == 2 and progress["reachable"] == 1 and progress["rejected"] == 1
    assert progress["assessed"] == 0  # AI not configured: skipped, not an error

    by_url = {c["normalized_url"]: c for c in client.get("/api/candidates", params={"page_size": 50}).json()["items"]}
    assert by_url["gacor-new.com"]["discovery_source"] == "Auto crt.sh: gacor"
    assert by_url["gacor-new.com"]["category"] == "Judi Online"
    assert by_url["gacor-new.com"]["site_status"] == "Live"
    assert "gacor-dead.com" not in by_url  # dead: checked, not recorded (penalty risk)
    assert job["created_ids"] == [by_url["gacor-new.com"]["id"]]
    assert job["rejected"] == [{"host": "gacor-dead.com", "reason": job["rejected"][0]["reason"], "source": "Auto crt.sh: gacor"}]
    assert job["rejected"][0]["reason"].startswith("Down")
    assert any(line.endswith("rejected gacor-dead.com: " + job["rejected"][0]["reason"]) for line in job["log"])

    evidence = client.get(f"/api/candidates/{by_url['gacor-new.com']['id']}/evidence").json()
    assert len(evidence) == 1  # the check made before recording is kept as evidence

    stats = {row["source"]: row for row in client.get("/api/auto/sources").json()}
    assert stats["Auto: crt.sh batch"] == {"source": "Auto: crt.sh batch", "candidates": 1, "reachable": 1, "likely_illegal": 0, "submitted": 0, "valid": 0}


def test_crtsh_asks_again_once_when_the_answer_is_empty(client, web):
    job = wait(client, client.post("/api/auto/crtsh", json={"keywords": ["nothing", "gacor"]}).json()["id"])
    assert job["status"] == "done"
    assert web == ["%nothing%", "%nothing%", "%gacor%"]  # a busy crt.sh answers [] instead of an error
    assert job["progress"]["added"] == 1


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


# ------------------------------------------------------------- quality gate


def _ct(*names: str) -> list[dict]:
    return [{"name_value": n, "not_before": date.today().isoformat()} for n in names]


def _urls(client) -> set[str]:
    return {c["normalized_url"] for c in client.get("/api/candidates", params={"page_size": 100}).json()["items"]}


def test_gate_rejects_parked_echo_only_and_single_word_pages(client, web):
    PAGES["gacor-parked.com"] = "<html><body>This domain has expired. Renew this domain at your registrar.</body></html>"
    PAGES["gacor-ru.com"] = "<html><body>Срок регистрации домена gacor-ru.com истёк</body></html>"
    PAGES["slot-gacor-echo.com"] = "<html><head><title>slot gacor</title></head><body>Welcome to slot-gacor-echo.com</body></html>"
    PAGES["gacor-shop.com"] = "<html><body>Toko baju murah. Promo slot pengiriman hari ini.</body></html>"
    PAGES["gacor-real.com"] = "<html><body>Daftar situs slot gacor, RTP live, deposit pulsa</body></html>"
    CT_EXTRA["%gacor%"] = _ct("gacor-parked.com", "gacor-ru.com", "slot-gacor-echo.com", "gacor-shop.com", "gacor-real.com")
    job = wait(client, client.post("/api/auto/crtsh", json={"keywords": ["gacor"]}).json()["id"])
    assert job["status"] == "done", job
    assert _urls(client) == {"gacor-real.com"}
    reasons = {r["host"]: r["reason"] for r in job["rejected"]}
    assert reasons["gacor-parked.com"].startswith("Parked")
    assert reasons["gacor-ru.com"].startswith("Parked")
    assert reasons["slot-gacor-echo.com"].startswith("no Judi Online signals")  # host name echo does not count
    assert "only: slot" in reasons["gacor-shop.com"]  # one word is not enough
    assert job["progress"]["rejected"] == 4 and job["progress"]["added"] == 1


def test_gate_caps_hosts_per_base_and_skips_panel_and_variant_names(client, web):
    for host in ("a1.gacorwild.com", "a2.gacorwild.com", "a3.gacorwild.com", "gacor-new.com"):
        PAGES[host] = f"<html><body>{GAMBLING}</body></html>"
    CT_EXTRA["%gacor%"] = _ct(
        "a1.gacorwild.com", "a2.gacorwild.com", "a3.gacorwild.com", "cpanel.gacor-new.com", "gacor-new.com", "m.gacor-new.com",
    )
    job = wait(client, client.post("/api/auto/crtsh", json={"keywords": ["gacor"]}).json()["id"])
    urls = _urls(client)
    assert "gacor-new.com" in urls and len([u for u in urls if u.endswith(".gacorwild.com")]) == 2
    reasons = {r["host"]: r["reason"] for r in job["rejected"]}
    capped = [h for h in reasons if h.endswith(".gacorwild.com")]
    assert len(capped) == 1 and "already 2 host(s) under gacorwild.com" in reasons[capped[0]]
    assert "control-panel" in reasons["cpanel.gacor-new.com"]
    assert "variant of gacor-new.com" in reasons["m.gacor-new.com"]
    assert job["progress"]["checked"] == 3  # filtered hosts are never contacted


def test_gate_counts_hosts_the_team_already_has(client, web):
    create_candidate(client, "a1.gacorwild.com")
    create_candidate(client, "a2.gacorwild.com")
    PAGES["a3.gacorwild.com"] = f"<html><body>{GAMBLING}</body></html>"
    CT_EXTRA["%gacor%"] = _ct("a3.gacorwild.com")
    job = wait(client, client.post("/api/auto/crtsh", json={"keywords": ["gacor"]}).json()["id"])
    assert job["progress"]["added"] == 0 and job["progress"]["checked"] == 0
    assert "already 2 host(s)" in job["rejected"][0]["reason"]


def _ai_on(monkeypatch, verdicts: dict[str, str]):
    monkeypatch.setenv("IWIT_AI_API_KEY", "k")
    from app.config import get_settings
    from app.dependencies import get_storage

    get_settings.cache_clear()
    get_storage.cache_clear()

    def ai(request: httpx.Request) -> httpx.Response:
        prompt = json.loads(request.content)["messages"][-1]["content"]
        verdict = next((v for host, v in verdicts.items() if host in prompt), "unsure")
        reply = {"category": "Judi Online", "verdict": verdict, "confidence": 70, "summary": "x"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(reply)}}]})

    monkeypatch.setattr(ai_service, "http_client", lambda settings: httpx.Client(transport=httpx.MockTransport(ai)))


def test_gate_uses_the_ai_both_ways(client, web, monkeypatch):
    PAGES["gacor-news.com"] = f"<html><body>Berita: polisi menutup situs. {GAMBLING}</body></html>"
    PAGES["gacor-quiet.com"] = "<html><body>Masuk untuk bermain.</body></html>"
    CT_EXTRA["%gacor%"] = _ct("gacor-news.com", "gacor-quiet.com")
    _ai_on(monkeypatch, {"gacor-news.com": "likely_legal", "gacor-quiet.com": "likely_illegal"})
    job = wait(client, client.post("/api/auto/crtsh", json={"keywords": ["gacor"]}).json()["id"])
    assert job["status"] == "done", job
    assert _urls(client) == {"gacor-quiet.com"}  # AI rescues a page without keywords
    assert job["rejected"][0]["host"] == "gacor-news.com" and job["rejected"][0]["reason"].startswith("AI: likely legal")
    assert job["progress"]["assessed"] == 2 and job["progress"]["likely_illegal"] == 1
    quiet = next(c for c in client.get("/api/candidates").json()["items"] if c["normalized_url"] == "gacor-quiet.com")
    assert quiet["ai_verdict"] == "Likely illegal"  # stored without asking the AI a second time


def test_snowball_skips_chat_widgets_shorteners_and_non_gambling_links(client, web, monkeypatch):
    monkeypatch.setitem(LINKS, "slot-a.id", ["slot-b.net", "lc.chat", "seoclerk.com", "pxl.to", "hacked-blog.org"])
    PAGES["hacked-blog.org"] = "<html><body>Resep masakan rumahan dan tips berkebun.</body></html>"
    seed = create_candidate(client, "slot-a.id", evidence_notes="x", internal_status="Approved")
    job = wait(client, client.post("/api/auto/snowball", json={"seed_ids": [seed["id"]], "depth": 1}).json()["id"])
    assert job["status"] == "done", job
    assert _urls(client) == {"slot-a.id", "slot-b.net"}
    assert [r["host"] for r in job["rejected"]] == ["hacked-blog.org"]
    assert job["progress"]["skipped"] == 3  # chat widget, freelance site, shortener: never contacted


def test_generic_keywords_warn_and_hints_endpoint(client, web):
    job = wait(client, client.post("/api/auto/crtsh", json={"keywords": ["play", "gacor"]}).json()["id"])
    assert len(job["warnings"]) == 1 and "'play' is a generic word" in job["warnings"][0]
    hints = client.get("/api/auto/keywords").json()
    assert "slot-gacor" in hints["defaults"] and "gates-of-olympus" in hints["defaults"]
    assert "play" in hints["generic"] and "gacor" not in hints["generic"]
