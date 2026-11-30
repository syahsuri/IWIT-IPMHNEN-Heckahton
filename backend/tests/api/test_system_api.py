from app.dependencies import get_storage
from app.services.errors import StorageBusyError
from tests.conftest import create_candidate, write_rows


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


def test_backup_all_creates_one_snapshot(client):
    backups = client.post("/api/system/backups", json={"reason": "before import"}).json()
    assert len({b["snapshot"] for b in backups}) == 1
    listed = client.get("/api/system/backups").json()
    assert {b["snapshot"] for b in listed if b["reason"] == "before-import"} == {backups[0]["snapshot"]}


def test_restore_snapshot_restores_every_table(client):
    create_candidate(client, "satu.id")
    client.post("/api/team", json={"name": "Ani"})
    snapshot = client.post("/api/system/backups", json={"reason": "checkpoint"}).json()[0]["snapshot"]
    create_candidate(client, "dua.id")
    client.post("/api/team", json={"name": "Budi"})

    response = client.post("/api/system/restore-snapshot", json={"snapshot": snapshot}, headers={"X-Actor": "Ani"})
    assert response.status_code == 200, response.text
    assert set(response.json()["tables"]) >= {"candidates", "team_members"}
    assert client.get("/api/candidates").json()["total"] == 1
    assert [m["name"] for m in client.get("/api/team").json()] == ["Ani"]
    reasons = [b["reason"] for b in client.get("/api/system/backups", params={"table": "candidates"}).json()]
    assert "pre-restore" in reasons


def test_snapshot_restore_never_rewinds_the_audit_trail(client):
    snapshot = client.post("/api/system/backups", json={"reason": "checkpoint"}).json()[0]["snapshot"]
    create_candidate(client, "after-snapshot.id")
    body = client.post("/api/system/restore-snapshot", json={"snapshot": snapshot}).json()
    assert "activity_logs" not in body["tables"]
    actions = [a["action"] for a in client.get("/api/activity", params={"page_size": 200}).json()["items"]]
    assert "candidate.created" in actions  # history of what happened after the snapshot survives
    assert actions[0] == "system.restore_snapshot"
    assert client.get("/api/candidates").json()["total"] == 0  # data itself was rolled back


def test_snapshot_restore_can_be_undone_in_one_step(client):
    snapshot = client.post("/api/system/backups", json={"reason": "empty"}).json()[0]["snapshot"]
    create_candidate(client, "keep-me.id")
    client.post("/api/system/restore-snapshot", json={"snapshot": snapshot})
    assert client.get("/api/candidates").json()["total"] == 0

    pre = [b for b in client.get("/api/system/backups").json() if b["reason"] == "pre-restore"]
    assert len({b["snapshot"] for b in pre}) == 1  # one undo point for the whole restore
    client.post("/api/system/restore-snapshot", json={"snapshot": pre[0]["snapshot"]})
    assert client.get("/api/candidates").json()["total"] == 1


def test_restore_unknown_snapshot_is_404(client):
    response = client.post("/api/system/restore-snapshot", json={"snapshot": "20200101T000000000000Z"})
    assert response.status_code == 404
    assert client.post("/api/system/restore-snapshot", json={"snapshot": "../x"}).status_code in (404, 422)


def test_download_backup(client):
    create_candidate(client, "satu.id")
    backup = next(b for b in client.post("/api/system/backups", json={}).json() if b["table"] == "candidates")
    response = client.get(f"/api/system/backups/{backup['id']}")
    assert response.status_code == 200
    assert "attachment" in response.headers["content-disposition"]
    assert "satu.id" in response.text
    assert client.get("/api/system/backups/candidates/..%2F..%2Fcandidates.csv").status_code == 404


def test_repair_recomputes_normalized_urls(client):
    store = get_storage().candidates
    write_rows(
        store,
        [{"id": "CAN-000001", "original_url": "https://www.TokoBudi.id/", "normalized_url": "TokoBudi.id", "domain": "x"}],
    )
    issues = [i["code"] for i in client.get("/api/system/consistency").json()["issues"]]
    assert "normalized_url_mismatch" in issues

    response = client.post("/api/system/repair", json={"actions": ["normalized_urls"]})
    assert response.status_code == 200, response.text
    assert response.json()["changed"] == {"normalized_urls": 1}
    candidate = client.get("/api/candidates/CAN-000001").json()
    assert (candidate["normalized_url"], candidate["domain"]) == ("tokobudi.id", "tokobudi.id")
    issues = [i["code"] for i in client.get("/api/system/consistency").json()["issues"]]
    assert "normalized_url_mismatch" not in issues
    assert any(b["reason"] == "repair" for b in client.get("/api/system/backups", params={"table": "candidates"}).json())


def test_repair_resyncs_submission_status(client):
    store = get_storage().candidates
    write_rows(
        store,
        [{"id": "CAN-000001", "original_url": "a.id", "normalized_url": "a.id", "domain": "a.id", "submission_status": "Valid"}],
    )
    response = client.post("/api/system/repair", json={"actions": ["submission_status"]})
    assert response.json()["changed"] == {"submission_status": 1}
    assert client.get("/api/candidates/CAN-000001").json()["submission_status"] == "Not Submitted"
    assert client.get("/api/system/consistency").json()["ok"] is True


def test_repair_with_nothing_to_fix_changes_nothing(client):
    create_candidate(client, "a.id")
    before = len(client.get("/api/system/backups").json())
    body = client.post("/api/system/repair", json={"actions": ["normalized_urls", "submission_status"]}).json()
    assert body["changed"] == {"normalized_urls": 0, "submission_status": 0}
    assert len(client.get("/api/system/backups").json()) == before


def test_repair_rejects_unknown_actions(client):
    assert client.post("/api/system/repair", json={"actions": ["delete_everything"]}).status_code == 422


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
