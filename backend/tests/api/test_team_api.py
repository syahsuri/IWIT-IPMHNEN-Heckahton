from tests.conftest import create_candidate, create_submission, set_status


def add_member(client, name, **fields):
    return client.post("/api/team", json={"name": name, **fields})


def test_team_is_limited_to_four_members(client):
    for name in ["Ani", "Budi", "Citra", "Dewi"]:
        assert add_member(client, name).status_code == 201
    response = add_member(client, "Eko")
    assert response.status_code == 409
    assert response.json()["code"] == "team_limit"


def test_member_names_are_unique_case_insensitive(client):
    add_member(client, "Ani")
    response = add_member(client, " ani ")
    assert response.status_code == 409
    assert response.json()["code"] == "duplicate_name"


def test_member_stats(client):
    member = add_member(client, "Ani", role="Lead", assigned_category="Gambling").json()
    create_candidate(client, "a.id", researcher="Ani")
    create_candidate(client, "b.id", researcher="Ani")
    valid = create_submission(client, "a.id", submitted_by="Ani")
    rejected = create_submission(client, "b.id", submitted_by="Ani")
    set_status(client, valid["id"], "Valid")
    set_status(client, rejected["id"], "Rejected")
    team = client.get("/api/team").json()
    assert len(team) == 1
    assert team[0]["id"] == member["id"]
    assert team[0]["role"] == "Lead"
    assert team[0]["stats"] == {
        "candidates": 2,
        "submissions": 2,
        "valid": 1,
        "pending": 0,
        "rejected": 1,
        "duplicate": 0,
        "points": 1,
    }


def test_rename_cascades_to_records(client):
    member = add_member(client, "Ani").json()
    cand = create_candidate(client, "a.id", researcher="Ani")
    sub = create_submission(client, "a.id", submitted_by="Ani")
    evidence = client.post(f"/api/candidates/{cand['id']}/evidence", json={"description": "x", "researcher": "Ani"}).json()
    response = client.patch(f"/api/team/{member['id']}", json={"name": "Ani S."})
    assert response.status_code == 200
    assert response.json()["name"] == "Ani S."
    detail = client.get(f"/api/candidates/{cand['id']}").json()
    assert detail["researcher"] == "Ani S."
    assert detail["submissions"][0]["submitted_by"] == "Ani S."
    assert detail["evidence"][0]["id"] == evidence["id"]
    assert detail["evidence"][0]["researcher"] == "Ani S."
    assert client.get(f"/api/submissions/{sub['id']}").json()["submitted_by"] == "Ani S."


def test_rename_to_existing_name_conflicts(client):
    add_member(client, "Ani")
    budi = add_member(client, "Budi").json()
    assert client.patch(f"/api/team/{budi['id']}", json={"name": "ANI"}).status_code == 409


def test_delete_member(client):
    member = add_member(client, "Ani").json()
    assert client.delete(f"/api/team/{member['id']}").status_code == 204
    assert client.get("/api/team").json() == []


def test_update_unknown_member_is_404(client):
    assert client.patch("/api/team/MEM-999999", json={"role": "x"}).status_code == 404
