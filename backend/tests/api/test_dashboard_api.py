from tests.conftest import create_candidate, create_submission, set_status


def test_empty_dashboard(client):
    body = client.get("/api/dashboard").json()
    assert body["candidates"]["total"] == 0
    assert body["official"]["points"] == 0
    assert body["official"]["validation_success_rate"] is None
    assert body["official"]["last_valid_submission"] is None
    assert body["timeline"] == []
    assert body["by_category"] == []


def test_dashboard_counts(client):
    client.post("/api/team", json={"name": "Ani"})
    client.post("/api/team", json={"name": "Budi"})
    notes = {"evidence_notes": "Documented betting offer"}
    create_candidate(client, "alpha.id", category="Gambling", researcher="Ani", internal_status="Approved", **notes)
    create_candidate(client, "beta.id", category="Gambling", researcher="Budi", internal_status="Ready to Submit", **notes)
    create_candidate(client, "gamma.id", category="Phishing", researcher="Ani", internal_status="Ready to Submit", **notes)
    create_candidate(client, "www.alpha.id", category="Gambling", researcher="Ani", allow_duplicate=True)

    alpha = create_submission(client, "alpha.id", submitted_by="Ani", submitted_at="2026-11-29T10:00:00+07:00")
    create_submission(client, "gamma.id", submitted_by="Ani", submitted_at="2026-11-30T09:00:00+07:00")
    rejected = create_submission(client, "delta.id", submitted_by="Budi", submitted_at="2026-11-30T10:00:00+07:00")
    duplicate = create_submission(client, "epsilon.id", submitted_by="Budi", submitted_at="2026-11-30T11:00:00+07:00")
    set_status(client, alpha["id"], "Valid")
    set_status(client, rejected["id"], "Rejected")
    set_status(client, duplicate["id"], "Duplicate")

    body = client.get("/api/dashboard").json()
    assert body["candidates"] == {
        "total": 4,
        "internally_approved": 3,
        "ready_to_submit": 1,
        "submitted": 2,
        "internal_duplicate_records": 1,
        "internal_duplicate_groups": 1,
        "invalid_rows": 0,
    }
    official = body["official"]
    assert official["points"] == 1
    assert (official["valid"], official["pending"], official["rejected"], official["duplicate"]) == (1, 1, 1, 1)
    assert official["total_submissions"] == 4
    assert official["validation_success_rate"] == round(1 / 3, 4)
    assert official["last_valid_submission"]["id"] == alpha["id"]

    assert body["by_category"] == [{"category": "Gambling", "count": 3}, {"category": "Phishing", "count": 1}]
    assert body["by_internal_status"]["Ready to Submit"] == 2
    assert body["by_internal_status"]["Discarded"] == 0

    team = {row["name"]: row for row in body["team_performance"]}
    assert team["Ani"]["stats"]["candidates"] == 3
    assert team["Ani"]["stats"]["points"] == 1
    assert team["Budi"]["stats"]["rejected"] == 1
    assert team["Budi"]["stats"]["duplicate"] == 1
    assert team["Ani"]["is_member"] is True

    assert [p["date"] for p in body["timeline"]] == ["2026-11-29", "2026-11-30"]
    assert body["timeline"][-1]["cumulative_points"] == 1


def test_unregistered_researchers_appear_in_performance(client):
    create_candidate(client, "a.id", researcher="Guest")
    rows = client.get("/api/dashboard").json()["team_performance"]
    assert rows == [
        {
            "name": "Guest",
            "is_member": False,
            "member_id": None,
            "stats": {"candidates": 1, "submissions": 0, "valid": 0, "pending": 0, "rejected": 0, "duplicate": 0, "points": 0},
        }
    ]
