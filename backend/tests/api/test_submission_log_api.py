"""T1.12: submission log - cooldown, 60 cap, <=5 updates, immutable dossier versions, baseline."""

from __future__ import annotations

from app.services import submission_log_service
from tests.api.test_dossier_api import ready_case  # noqa: F401 - fixture reuse


def _dossier(client, case_id: str) -> str:
    return client.post(f"/api/cases/{case_id}/dossier").json()["id"]


def _record(client, case_id: str, version: str, **body):
    return client.post("/api/submission-log", json={"case_id": case_id, "dossier_version_id": version, **body})


def test_first_submission_sets_status_and_baseline(client, ready_case):  # noqa: F811
    version = _dossier(client, ready_case["id"])
    response = _record(client, ready_case["id"], version, submitted_at="2026-12-05T01:00:00+07:00", safe_browsing="not flagged",
                       google_site_count=120)
    assert response.status_code == 201, response.text
    entry = response.json()
    assert entry["kind"] == "new" and entry["seed_domain"] == "slot-gacor-x.com"
    assert entry["baseline"]["site_status"] == "Live" and entry["baseline"]["google_site_count"] == 120
    assert entry["baseline"]["raw_sha256"] and len(entry["pdf_sha256"]) == 64
    case = client.get(f"/api/cases/{ready_case['id']}").json()
    assert case["status"] == "submitted"
    assert client.delete(f"/api/cases/{ready_case['id']}").status_code == 422  # kept for the audit
    state = client.get("/api/submission-log").json()["status"]
    assert state["new_submissions"] == 1 and state["full_point_remaining"] == 59
    assert state["next_new_allowed_at"].startswith("2026-12-05T01:05:00")


def test_cooldown_between_new_submissions(client, ready_case):  # noqa: F811
    version = _dossier(client, ready_case["id"])
    _record(client, ready_case["id"], version, submitted_at="2026-12-05T01:00:00+07:00")
    other = client.post("/api/cases", json={"seed": "second-slot.com"}).json()
    from tests.api.test_dossier_api import _png

    client.post(f"/api/cases/{other['id']}/screenshots", data={"url_shown": "https://second-slot.com", "taken_at": "2026-12-05T01:01:00+07:00"},
                files={"file": ("s.png", _png(seed=42), "image/png")})
    other_version = _dossier(client, other["id"])
    early = _record(client, other["id"], other_version, submitted_at="2026-12-05T01:03:00+07:00")
    assert early.status_code == 422 and early.json()["code"] == "cooldown_active"
    forced = _record(client, other["id"], other_version, submitted_at="2026-12-05T01:03:00+07:00", override_cooldown=True)
    assert forced.status_code == 201
    later = client.post("/api/cases", json={"seed": "third-slot.com"}).json()
    ok = _record(client, later["id"], _dossier(client, later["id"]), submitted_at="2026-12-05T01:09:00+07:00")
    assert ok.status_code == 201


def test_updates_are_limited_to_five_and_resubmit_is_idempotent(client, ready_case):  # noqa: F811
    version = _dossier(client, ready_case["id"])
    assert _record(client, ready_case["id"], version, kind="update").json()["code"] == "no_first_submission"
    _record(client, ready_case["id"], version, submitted_at="2026-12-05T01:00:00+07:00")
    again = _record(client, ready_case["id"], version, kind="new").json()
    assert again["kind"] == "resubmit" and "idempotent" in again["warnings"][0]
    for i in range(5):
        response = _record(client, ready_case["id"], version, kind="update", submitted_at=f"2026-12-05T0{2 + i}:00:00+07:00")
        assert response.status_code == 201, response.text
    sixth = _record(client, ready_case["id"], version, kind="update")
    assert sixth.status_code == 422 and sixth.json()["code"] == "update_limit"
    assert client.get(f"/api/cases/{ready_case['id']}").json()["status"] == "updated"


def test_modified_archive_is_refused(client, ready_case):  # noqa: F811
    from app.dependencies import get_storage

    version = _dossier(client, ready_case["id"])
    path = get_storage().settings.data_dir / "dossiers" / ready_case["id"] / f"{version}.pdf"
    path.write_bytes(path.read_bytes() + b"%tampered")
    response = _record(client, ready_case["id"], version)
    assert response.status_code == 409 and response.json()["code"] == "dossier_modified"


def test_platform_id_can_be_added_once(client, ready_case):  # noqa: F811
    entry = _record(client, ready_case["id"], _dossier(client, ready_case["id"])).json()
    assert client.patch(f"/api/submission-log/{entry['id']}", json={"platform_submission_id": "SUB-000901"}).json()["platform_submission_id"] == "SUB-000901"
    assert client.patch(f"/api/submission-log/{entry['id']}", json={"platform_submission_id": "SUB-999"}).status_code == 409


def test_cap_of_sixty(client, ready_case, monkeypatch):  # noqa: F811
    fake = [{"kind": "new", "case_id": f"CASE-9{i:03d}", "seed_domain": f"x{i}.com", "submitted_at": "2026-12-04T00:00:00+07:00"} for i in range(60)]
    monkeypatch.setattr(submission_log_service, "_load", lambda storage: list(fake))
    monkeypatch.setattr(submission_log_service, "_save", lambda storage, entries: None)
    entry = _record(client, ready_case["id"], _dossier(client, ready_case["id"])).json()
    assert "x0.5" in entry["warnings"][0]
