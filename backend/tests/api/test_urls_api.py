from tests.conftest import create_candidate, create_submission


def test_normalize_endpoint(client):
    ok = client.post("/api/urls/normalize", json={"url": "https://www.TokoBudi.id/"}).json()
    assert ok["valid"] is True
    assert ok["normalized"] == "tokobudi.id"
    bad = client.post("/api/urls/normalize", json={"url": "https://tokobudi.id:8080"}).json()
    assert bad["valid"] is False
    assert bad["error_code"] == "port_not_allowed"


def test_check_reports_internal_matches_only(client):
    cand = create_candidate(client, "tokobudi.id")
    sub = create_submission(client, "tokobudi.id")
    body = client.post("/api/urls/check", json={"url": "TOKOBUDI.id"}).json()
    assert body["normalized"] == "tokobudi.id"
    assert body["is_internal_duplicate"] is True
    assert [m["id"] for m in body["candidate_matches"]] == [cand["id"]]
    assert [m["id"] for m in body["submission_matches"]] == [sub["id"]]
    assert body["scope"] == "internal"
    assert "official" in body["note"].lower()


def test_check_never_claims_global_availability(client):
    body = client.post("/api/urls/check", json={"url": "baru.id"}).json()
    assert body["is_internal_duplicate"] is False
    assert not any("available" in key for key in body)


def test_check_batch(client):
    results = client.post("/api/urls/check-batch", json={"urls": ["a.id", "localhost"]}).json()
    assert [r["valid"] for r in results] == [True, False]


def test_check_batch_limit(client):
    assert client.post("/api/urls/check-batch", json={"urls": ["a.id"] * 501}).status_code == 422
