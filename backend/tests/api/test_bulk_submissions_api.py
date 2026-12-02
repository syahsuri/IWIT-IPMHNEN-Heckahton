from __future__ import annotations

from tests.conftest import create_candidate, create_submission


def test_bulk_record_links_candidates_and_skips_problems(client):
    first = create_candidate(client, "satu.id")
    create_candidate(client, "dua.id")
    create_submission(client, "lama.id")

    response = client.post(
        "/api/submissions/bulk",
        json={
            "urls": ["https://www.Satu.id/", "dua.id", "satu.id", "lama.id", "tiga.id", "", "http://1.2.3.4"],
            "submitted_by": "Ani",
            "submitted_at": "2026-12-05T00:00:07+07:00",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert [s["normalized_url"] for s in body["items"]] == ["satu.id", "dua.id", "tiga.id"]
    assert all(s["submitted_at"] == "2026-12-05T00:00:07+07:00" for s in body["items"])
    assert body["items"][0]["candidate_id"] == first["id"]
    assert body["items"][2]["candidate_id"] == ""  # no candidate recorded for tiga.id
    codes = {s["url"]: s["code"] for s in body["skipped"]}
    assert codes == {"satu.id": "repeated", "lama.id": "already_submitted", "http://1.2.3.4": "invalid_url"}

    candidate = client.get(f"/api/candidates/{first['id']}").json()
    assert candidate["submission_status"] == "Pending"
    assert candidate["submission_timestamp"] == "2026-12-05T00:00:07+07:00"


def test_bulk_record_defaults_to_now_and_allows_duplicates_when_asked(client):
    create_submission(client, "lama.id")
    body = client.post("/api/submissions/bulk", json={"urls": ["lama.id"], "submitted_by": "Budi", "allow_duplicate": True}).json()
    assert len(body["items"]) == 1 and body["skipped"] == []
    assert body["items"][0]["submitted_at"]


def test_bulk_status_updates_latest_submission_and_scores(client):
    candidate = create_candidate(client, "satu.id")
    create_submission(client, "satu.id", submitted_at="2026-12-05T01:00:00+07:00")
    create_submission(client, "dua.id", submitted_at="2026-12-05T01:01:00+07:00")

    response = client.post("/api/submissions/bulk-status", json={"urls": ["satu.id", "dua.id", "nope.id"], "official_status": "Valid"})
    assert response.status_code == 200, response.text
    body = response.json()
    assert {s["normalized_url"] for s in body["items"]} == {"satu.id", "dua.id"}
    assert body["skipped"][0]["code"] == "not_submitted"
    assert client.get("/api/submissions/score").json()["total_points"] == 2
    assert client.get(f"/api/candidates/{candidate['id']}").json()["submission_status"] == "Valid"

    rejected = client.post(
        "/api/submissions/bulk-status",
        json={"urls": ["dua.id"], "official_status": "Rejected", "rejection_reason": "Bukan situs ilegal"},
    ).json()
    assert rejected["items"][0]["rejection_reason"] == "Bukan situs ilegal"
    assert client.get("/api/submissions/score").json()["total_points"] == 1


def test_writeup_markdown(client):
    client.post("/api/team", json={"name": "Ani", "role": "Lead"})
    create_candidate(client, "satu.id", category="Judi Online", researcher="Ani")
    sub = create_submission(client, "satu.id", submitted_by="Ani", submitted_at="2026-12-05T01:00:00+07:00")
    client.patch(f"/api/submissions/{sub['id']}/status", json={"official_status": "Valid"})

    response = client.get("/api/writeup", params={"team_name": "Developer Dadakan"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/markdown")
    text = response.text
    assert text.startswith("# Write-up Hackathon Berantas Web Ilegal — Developer Dadakan")
    assert "| Poin terkonfirmasi (entri Valid) | 1 |" in text
    assert "| Ani | Lead |" in text
    assert "| Judi Online | 1 |" in text
    assert "05 Dec 2026 01:00:00" in text
