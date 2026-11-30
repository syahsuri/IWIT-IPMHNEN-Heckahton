from tests.conftest import create_candidate, create_submission, set_status


def candidate(client, candidate_id):
    return client.get(f"/api/candidates/{candidate_id}").json()


def test_submission_links_candidate_by_normalized_url(client):
    cand = create_candidate(client, "tokobudi.id")
    sub = create_submission(client, "https://www.TokoBudi.id/")
    assert sub["candidate_id"] == cand["id"]
    assert sub["normalized_url"] == "tokobudi.id"
    assert sub["official_status"] == "Pending"
    detail = candidate(client, cand["id"])
    assert detail["submission_status"] == "Pending"
    assert detail["submission_timestamp"] == "2026-11-30T10:00:00+07:00"
    assert [s["id"] for s in detail["submissions"]] == [sub["id"]]


def test_submission_without_candidate_is_allowed(client):
    assert create_submission(client, "lain.id")["candidate_id"] == ""


def test_explicit_candidate_must_exist(client):
    response = client.post(
        "/api/submissions",
        json={"candidate_id": "CAN-999999", "submitted_url": "a.id", "submitted_by": "Ani", "submitted_at": "2026-11-30T10:00:00"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "candidate_not_found"


def test_explicit_candidate_url_must_match(client):
    cand = create_candidate(client, "tokobudi.id")
    response = client.post(
        "/api/submissions",
        json={"candidate_id": cand["id"], "submitted_url": "lain.id", "submitted_by": "Ani", "submitted_at": "2026-11-30T10:00:00"},
    )
    assert response.status_code == 422
    assert response.json()["code"] == "url_mismatch"


def test_repeat_submission_conflicts_unless_allowed(client):
    first = create_submission(client, "tokobudi.id")
    response = client.post(
        "/api/submissions",
        json={"submitted_url": "TOKOBUDI.id/", "submitted_by": "Budi", "submitted_at": "2026-11-30T11:00:00"},
    )
    assert response.status_code == 409
    assert response.json()["code"] == "already_submitted"
    assert response.json()["matches"][0]["id"] == first["id"]
    create_submission(client, "TOKOBUDI.id/", allow_duplicate=True)


def test_naive_submission_time_uses_local_timezone(client):
    sub = create_submission(client, "tokobudi.id", submitted_at="2026-11-30T10:00:00")
    assert sub["submitted_at"] == "2026-11-30T10:00:00+07:00"


def test_status_update_syncs_candidate(client):
    cand = create_candidate(client, "tokobudi.id")
    sub = create_submission(client, "tokobudi.id")
    updated = set_status(client, sub["id"], "Valid")
    assert updated["official_status"] == "Valid"
    assert updated["status_updated_at"] is not None
    assert updated["submitted_at"] == sub["submitted_at"]
    assert candidate(client, cand["id"])["submission_status"] == "Valid"


def test_rejection_reason_copied_to_candidate(client):
    cand = create_candidate(client, "tokobudi.id")
    sub = create_submission(client, "tokobudi.id")
    set_status(client, sub["id"], "Rejected", rejection_reason="Outside competition scope")
    detail = candidate(client, cand["id"])
    assert detail["submission_status"] == "Rejected"
    assert detail["official_rejection_reason"] == "Outside competition scope"


def test_valid_candidate_stays_valid_after_later_duplicate(client):
    cand = create_candidate(client, "tokobudi.id")
    first = create_submission(client, "tokobudi.id", submitted_at="2026-11-30T10:00:00+07:00")
    set_status(client, first["id"], "Valid")
    second = create_submission(client, "tokobudi.id", submitted_at="2026-11-30T12:00:00+07:00", allow_duplicate=True)
    set_status(client, second["id"], "Duplicate")
    detail = candidate(client, cand["id"])
    assert detail["submission_status"] == "Valid"
    assert detail["submission_timestamp"] == "2026-11-30T10:00:00+07:00"


def test_delete_submission_resets_candidate(client):
    cand = create_candidate(client, "tokobudi.id")
    sub = create_submission(client, "tokobudi.id")
    assert client.delete(f"/api/submissions/{sub['id']}").status_code == 204
    detail = candidate(client, cand["id"])
    assert detail["submission_status"] == "Not Submitted"
    assert detail["submission_timestamp"] is None


def test_update_submission_relinks_candidates(client):
    alpha = create_candidate(client, "alpha.id")
    beta = create_candidate(client, "beta.id")
    sub = create_submission(client, "alpha.id")
    response = client.patch(f"/api/submissions/{sub['id']}", json={"submitted_url": "beta.id", "candidate_id": beta["id"]})
    assert response.status_code == 200
    assert candidate(client, alpha["id"])["submission_status"] == "Not Submitted"
    assert candidate(client, beta["id"])["submission_status"] == "Pending"


def test_stale_submission_edit_is_rejected(client):
    sub = create_submission(client)
    url = f"/api/submissions/{sub['id']}"
    assert client.patch(url, json={"official_notes": "teammate"}).status_code == 200
    response = client.patch(url, json={"official_notes": "mine"}, headers={"X-Expected-Updated-At": sub["updated_at"]})
    assert response.status_code == 409
    assert response.json()["code"] == "edit_conflict"
    assert client.get(url).json()["official_notes"] == "teammate"


def test_unknown_status_is_rejected(client):
    sub = create_submission(client)
    response = client.patch(f"/api/submissions/{sub['id']}/status", json={"official_status": "Approved"})
    assert response.status_code == 422


def test_list_filters_and_sorts(client):
    a = create_submission(client, "a.id", submitted_at="2026-11-30T12:00:00+07:00")
    b = create_submission(client, "b.id", submitted_at="2026-11-30T09:00:00+07:00", submitted_by="Budi")
    c = create_submission(client, "c.id", submitted_at="2026-11-30T10:00:00+07:00")
    set_status(client, a["id"], "Valid")
    asc = client.get("/api/submissions", params={"sort": "submitted_at", "order": "asc"}).json()
    assert [s["id"] for s in asc["items"]] == [b["id"], c["id"], a["id"]]
    pending = client.get("/api/submissions", params={"official_status": "Pending"}).json()
    assert pending["total"] == 2
    by_budi = client.get("/api/submissions", params={"submitted_by": "Budi"}).json()
    assert [s["id"] for s in by_budi["items"]] == [b["id"]]
    search = client.get("/api/submissions", params={"search": "C.ID"}).json()
    assert [s["id"] for s in search["items"]] == [c["id"]]


def test_score_endpoint(client):
    early = create_submission(client, "a.id", submitted_at="2026-11-30T09:00:00+07:00")
    late = create_submission(client, "b.id", submitted_at="2026-11-30T11:00:00+07:00")
    rejected = create_submission(client, "c.id")
    create_submission(client, "d.id")
    set_status(client, late["id"], "Valid")
    set_status(client, early["id"], "Valid")
    set_status(client, rejected["id"], "Rejected")
    score = client.get("/api/submissions/score").json()
    assert score["total_points"] == 2
    assert (score["pending"], score["rejected"], score["duplicate"]) == (1, 1, 0)
    assert score["last_valid_submission"]["id"] == late["id"]
    assert score["last_valid_submission"]["submitted_at"] == "2026-11-30T11:00:00+07:00"
    assert [e["cumulative_points"] for e in score["chronology"]][-1] == 2
