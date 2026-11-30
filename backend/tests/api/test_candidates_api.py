import pytest

from tests.conftest import create_candidate, create_submission


def domains(response) -> list[str]:
    assert response.status_code == 200, response.text
    return [item["domain"] for item in response.json()["items"]]


# --- create ---------------------------------------------------------------

def test_create_candidate_derives_fields(client):
    response = client.post(
        "/api/candidates",
        json={"original_url": "https://www.TokoBudi.id/Produk?utm=ig", "category": "Gambling", "researcher": "Ani"},
    )
    assert response.status_code == 201
    body = response.json()
    assert body["id"] == "CAN-000001"
    assert body["normalized_url"] == "tokobudi.id/Produk"
    assert body["domain"] == "tokobudi.id"
    assert body["submission_status"] == "Not Submitted"
    assert body["duplicate"] == {"is_duplicate": False, "group_size": 1, "first_record_id": None, "is_first": True}


def test_create_rejects_invalid_url_with_field_error(client):
    response = client.post("/api/candidates", json={"original_url": "https://tokobudi.id:8080"})
    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "validation_error"
    assert body["errors"][0]["field"] == "original_url"
    assert "port" in body["errors"][0]["message"]


def test_create_rejects_derived_fields(client):
    response = client.post("/api/candidates", json={"original_url": "tokobudi.id", "submission_status": "Valid"})
    assert response.status_code == 422


def test_internal_duplicate_is_blocked_then_allowed(client):
    first = create_candidate(client, "https://www.TokoBudi.id/")
    response = client.post("/api/candidates", json={"original_url": "tokobudi.id"})
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "internal_duplicate"
    assert body["normalized_url"] == "tokobudi.id"
    assert body["matches"][0]["id"] == first["id"]
    assert body["matches"][0]["original_url"] == "https://www.TokoBudi.id/"

    second = create_candidate(client, "tokobudi.id", allow_duplicate=True)
    assert second["duplicate"] == {
        "is_duplicate": True,
        "group_size": 2,
        "first_record_id": first["id"],
        "is_first": False,
    }


# --- read -----------------------------------------------------------------

def test_get_candidate_detail(client):
    candidate = create_candidate(client, "tokobudi.id")
    duplicate = create_candidate(client, "www.tokobudi.id", allow_duplicate=True)
    response = client.get(f"/api/candidates/{candidate['id']}")
    assert response.status_code == 200
    body = response.json()
    assert body["evidence"] == []
    assert body["submissions"] == []
    assert [d["id"] for d in body["duplicate_records"]] == [duplicate["id"]]


def test_get_missing_candidate_is_404(client):
    response = client.get("/api/candidates/CAN-999999")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


# --- update ---------------------------------------------------------------

def test_update_recomputes_normalized_url(client):
    candidate = create_candidate(client, "tokobudi.id")
    response = client.patch(f"/api/candidates/{candidate['id']}", json={"original_url": "https://TokoBudi.id/Baru/"})
    assert response.status_code == 200
    assert response.json()["normalized_url"] == "tokobudi.id/Baru"


def test_update_to_duplicate_url_conflicts_unless_allowed(client):
    create_candidate(client, "alpha.id")
    beta = create_candidate(client, "beta.id")
    url = f"/api/candidates/{beta['id']}"
    assert client.patch(url, json={"original_url": "www.alpha.id"}).status_code == 409
    response = client.patch(url + "?allow_duplicate=true", json={"original_url": "www.alpha.id"})
    assert response.status_code == 200
    assert response.json()["duplicate"]["is_duplicate"] is True


def test_update_cannot_set_derived_submission_status(client):
    candidate = create_candidate(client)
    response = client.patch(f"/api/candidates/{candidate['id']}", json={"submission_status": "Valid"})
    assert response.status_code == 422


def test_null_clears_optional_fields(client):
    candidate = create_candidate(client, discovery_date="2026-11-01", reviewer_notes="x")
    response = client.patch(
        f"/api/candidates/{candidate['id']}", json={"discovery_date": None, "reviewer_notes": None}
    )
    assert response.status_code == 200
    assert response.json()["discovery_date"] is None
    assert response.json()["reviewer_notes"] == ""


def test_approval_requires_documented_evidence(client):
    candidate = create_candidate(client)
    url = f"/api/candidates/{candidate['id']}"
    response = client.patch(url, json={"internal_status": "Approved"})
    assert response.status_code == 422
    assert response.json()["code"] == "evidence_required"
    response = client.patch(
        url, json={"internal_status": "Approved", "evidence_notes": "Homepage advertises slot betting"}
    )
    assert response.status_code == 200
    assert response.json()["internal_status"] == "Approved"


def test_ready_to_submit_accepts_evidence_records(client):
    candidate = create_candidate(client)
    evidence = client.post(
        f"/api/candidates/{candidate['id']}/evidence",
        json={"description": "Deposit page screenshot", "source_url": "https://news.example.id/a"},
    )
    assert evidence.status_code == 201
    response = client.patch(f"/api/candidates/{candidate['id']}", json={"internal_status": "Ready to Submit"})
    assert response.status_code == 200


def test_create_approved_without_evidence_is_rejected(client):
    response = client.post("/api/candidates", json={"original_url": "tokobudi.id", "internal_status": "Approved"})
    assert response.status_code == 422
    assert response.json()["code"] == "evidence_required"


def test_stale_edit_is_rejected_instead_of_overwriting(client):
    candidate = create_candidate(client)
    url = f"/api/candidates/{candidate['id']}"
    # teammate saves first
    assert client.patch(url, json={"reviewer_notes": "teammate"}).status_code == 200
    # our dialog still holds the old version
    response = client.patch(url, json={"reviewer_notes": "mine"}, headers={"X-Expected-Updated-At": candidate["updated_at"]})
    assert response.status_code == 409
    body = response.json()
    assert body["code"] == "edit_conflict"
    assert body["current"]["reviewer_notes"] == "teammate"
    assert client.get(url).json()["reviewer_notes"] == "teammate"


def test_fresh_edit_with_matching_version_succeeds(client):
    candidate = create_candidate(client)
    url = f"/api/candidates/{candidate['id']}"
    response = client.patch(url, json={"reviewer_notes": "ok"}, headers={"X-Expected-Updated-At": candidate["updated_at"]})
    assert response.status_code == 200
    assert response.json()["reviewer_notes"] == "ok"


def test_malformed_version_header_is_rejected(client):
    candidate = create_candidate(client)
    response = client.patch(f"/api/candidates/{candidate['id']}", json={"reviewer_notes": "x"}, headers={"X-Expected-Updated-At": "yesterday"})
    assert response.status_code == 422


# --- delete ---------------------------------------------------------------

def test_delete_candidate_creates_backup(client):
    candidate = create_candidate(client)
    assert client.delete(f"/api/candidates/{candidate['id']}").status_code == 204
    assert client.get(f"/api/candidates/{candidate['id']}").status_code == 404
    backups = client.get("/api/system/backups", params={"table": "candidates"}).json()
    assert any(b["reason"] == "delete" for b in backups)


def test_delete_candidate_with_submissions_conflicts(client):
    candidate = create_candidate(client)
    create_submission(client, "tokobudi.id")
    response = client.delete(f"/api/candidates/{candidate['id']}")
    assert response.status_code == 409
    assert response.json()["code"] == "has_submissions"


def test_delete_candidate_removes_its_evidence(client):
    candidate = create_candidate(client)
    client.post(f"/api/candidates/{candidate['id']}/evidence", json={"description": "x"})
    assert client.delete(f"/api/candidates/{candidate['id']}").status_code == 204
    report = client.get("/api/system/consistency").json()
    assert report["ok"] is True
    assert report["tables"]["evidence"] == 0


# --- list -----------------------------------------------------------------

@pytest.fixture
def populated(client):
    rows = [
        ("alpha.id", "Gambling", "Ani", "2026-11-01", "High"),
        ("beta.id", "Gambling", "Budi", "2026-11-03", "Low"),
        ("gamma.id", "Phishing", "Ani", None, "Medium"),
        ("delta.id", "Piracy", "Citra", "2026-11-02", "High"),
    ]
    return [
        create_candidate(client, url, category=cat, researcher=who, discovery_date=day, priority=prio)
        for url, cat, who, day, prio in rows
    ]


def test_list_paginates(client):
    for i in range(25):
        create_candidate(client, f"site{i}.id")
    response = client.get("/api/candidates", params={"page": 3, "page_size": 10})
    body = response.json()
    assert (body["total"], body["page"], body["page_size"], body["pages"]) == (25, 3, 10, 3)
    assert len(body["items"]) == 5


def test_list_rejects_oversized_page(client):
    assert client.get("/api/candidates", params={"page_size": 500}).status_code == 422


def test_search_by_domain_is_case_insensitive(client, populated):
    assert domains(client.get("/api/candidates", params={"search": "ALPHA"})) == ["alpha.id"]


def test_filter_by_category_and_researcher(client, populated):
    response = client.get("/api/candidates", params={"category": "Gambling", "researcher": "Ani"})
    assert domains(response) == ["alpha.id"]


def test_filter_accepts_multiple_values(client, populated):
    response = client.get("/api/candidates", params=[("category", "Gambling"), ("category", "Piracy")])
    assert sorted(domains(response)) == ["alpha.id", "beta.id", "delta.id"]


def test_filter_by_status(client, populated):
    response = client.get("/api/candidates", params={"submission_status": "Not Submitted", "internal_status": "New"})
    assert response.json()["total"] == 4


def test_sort_by_discovery_date_puts_blanks_last(client, populated):
    asc = client.get("/api/candidates", params={"sort": "discovery_date", "order": "asc"})
    desc = client.get("/api/candidates", params={"sort": "discovery_date", "order": "desc"})
    assert domains(asc) == ["alpha.id", "delta.id", "beta.id", "gamma.id"]
    assert domains(desc) == ["beta.id", "delta.id", "alpha.id", "gamma.id"]


def test_sort_by_priority(client, populated):
    result = domains(client.get("/api/candidates", params={"sort": "priority", "order": "desc"}))
    assert set(result[:2]) == {"alpha.id", "delta.id"}
    assert result[2:] == ["gamma.id", "beta.id"]


def test_unknown_sort_field_is_rejected(client):
    assert client.get("/api/candidates", params={"sort": "password"}).status_code == 422


def test_duplicates_only_filter(client, populated):
    create_candidate(client, "www.alpha.id", allow_duplicate=True)
    response = client.get("/api/candidates", params={"duplicates_only": "true"})
    assert sorted(item["id"] for item in response.json()["items"]) == ["CAN-000001", "CAN-000005"]


def test_duplicate_groups_endpoint(client):
    first = create_candidate(client, "tokobudi.id")
    second = create_candidate(client, "www.tokobudi.id", allow_duplicate=True)
    create_candidate(client, "lain.id")
    groups = client.get("/api/candidates/duplicates").json()
    assert len(groups) == 1
    assert groups[0]["normalized_url"] == "tokobudi.id"
    assert groups[0]["first_record_id"] == first["id"]
    assert [r["id"] for r in groups[0]["records"]] == [first["id"], second["id"]]


def test_facets(client, populated):
    facets = client.get("/api/candidates/facets").json()
    assert facets["categories"] == ["Gambling", "Phishing", "Piracy"]
    assert facets["researchers"] == ["Ani", "Budi", "Citra"]


# --- bulk -----------------------------------------------------------------

def test_bulk_assign_researcher(client, populated):
    ids = [populated[0]["id"], populated[1]["id"]]
    response = client.patch("/api/candidates/bulk", json={"ids": ids, "changes": {"researcher": "Dewi"}})
    assert response.status_code == 200
    assert response.json()["updated"] == 2
    assert {client.get(f"/api/candidates/{i}").json()["researcher"] for i in ids} == {"Dewi"}


def test_bulk_with_unknown_id_changes_nothing(client, populated):
    response = client.patch(
        "/api/candidates/bulk", json={"ids": [populated[0]["id"], "CAN-999999"], "changes": {"researcher": "Dewi"}}
    )
    assert response.status_code == 404
    assert client.get(f"/api/candidates/{populated[0]['id']}").json()["researcher"] == "Ani"


def test_bulk_approval_requires_evidence(client, populated):
    response = client.patch(
        "/api/candidates/bulk", json={"ids": [populated[0]["id"]], "changes": {"internal_status": "Approved"}}
    )
    assert response.status_code == 422
    assert response.json()["code"] == "evidence_required"
