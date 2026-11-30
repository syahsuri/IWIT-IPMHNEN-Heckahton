from app.dependencies import get_storage
from app.services.errors import StorageBusyError
from tests.conftest import create_candidate


def test_consistency_endpoint(client):
    body = client.get("/api/system/consistency").json()
    assert body["ok"] is True
    assert body["counts"] == {"error": 0, "warning": 0, "info": 0}
    assert set(body["tables"]) >= {"candidates", "submissions"}


def test_consistency_reports_broken_file(client):
    store = get_storage().candidates
    store.path.write_text(",".join(store.spec.columns) + "\n" + "x," * 40 + "\n", encoding="utf-8")
    body = client.get("/api/system/consistency").json()
    assert body["ok"] is False
    assert "malformed_row" in [issue["code"] for issue in body["issues"]]


def test_backup_and_restore(client):
    create_candidate(client, "satu.id")
    response = client.post("/api/system/backups", json={"reason": "before test"})
    assert response.status_code == 201
    backups = response.json()
    assert len(backups) == 6
    candidates_backup = next(b for b in backups if b["table"] == "candidates")
    assert candidates_backup["reason"] == "before-test"

    create_candidate(client, "dua.id")
    restored = client.post("/api/system/restore", json={"backup_id": candidates_backup["id"]})
    assert restored.status_code == 200
    assert client.get("/api/candidates").json()["total"] == 1


def test_restore_unknown_backup_is_404(client):
    response = client.post("/api/system/restore", json={"backup_id": "candidates/../../etc.csv"})
    assert response.status_code == 404
    assert response.json()["code"] == "backup_not_found"


def test_activity_log_records_actor(client):
    client.post("/api/candidates", json={"original_url": "a.id"}, headers={"X-Actor": "Ani"})
    body = client.get("/api/activity").json()
    entry = body["items"][0]
    assert entry["action"] == "candidate.created"
    assert entry["actor"] == "Ani"
    assert entry["entity_id"] == "CAN-000001"
    assert body["total"] == 1


def test_activity_log_is_newest_first(client):
    create_candidate(client, "a.id")
    create_candidate(client, "b.id")
    items = client.get("/api/activity").json()["items"]
    assert [i["entity_id"] for i in items] == ["CAN-000002", "CAN-000001"]


def test_storage_busy_maps_to_503(client, monkeypatch):
    def busy(*args, **kwargs):
        raise StorageBusyError("locked")

    monkeypatch.setattr(get_storage().candidates, "create", busy)
    response = client.post("/api/candidates", json={"original_url": "a.id"})
    assert response.status_code == 503
    assert response.json()["code"] == "storage_busy"


def test_info_endpoint(client):
    create_candidate(client, "a.id")
    body = client.get("/api/system/info").json()
    assert body["timezone"] == "Asia/Jakarta"
    assert body["row_counts"]["candidates"] == 1
