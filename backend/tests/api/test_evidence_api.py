import pytest

from tests.conftest import create_candidate

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture
def evidence(client):
    cand = create_candidate(client)
    response = client.post(
        f"/api/candidates/{cand['id']}/evidence",
        json={
            "source_url": "https://news.example.id/artikel",
            "description": "News report lists the site as an illegal betting operator",
            "quality": "Strong",
            "researcher": "Ani",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_add_and_list_evidence(client, evidence):
    assert evidence["id"] == "EVD-000001"
    assert evidence["candidate_id"] == "CAN-000001"
    assert evidence["quality"] == "Strong"
    assert evidence["discovered_at"]
    listed = client.get("/api/candidates/CAN-000001/evidence").json()
    assert [e["id"] for e in listed] == [evidence["id"]]


def test_evidence_for_unknown_candidate_is_404(client):
    assert client.post("/api/candidates/CAN-999999/evidence", json={"description": "x"}).status_code == 404
    assert client.get("/api/candidates/CAN-999999/evidence").status_code == 404


def test_evidence_source_url_must_be_http(client):
    cand = create_candidate(client)
    response = client.post(
        f"/api/candidates/{cand['id']}/evidence", json={"description": "x", "source_url": "javascript:alert(1)"}
    )
    assert response.status_code == 422


def test_update_and_delete_evidence(client, evidence):
    response = client.patch(f"/api/evidence/{evidence['id']}", json={"quality": "Moderate", "investigation_notes": "Checked"})
    assert response.status_code == 200
    assert response.json()["quality"] == "Moderate"
    assert client.delete(f"/api/evidence/{evidence['id']}").status_code == 204
    assert client.get("/api/candidates/CAN-000001/evidence").json() == []


def test_upload_and_download_screenshot(client, evidence):
    response = client.post(f"/api/evidence/{evidence['id']}/file", files={"file": ("home page.png", PNG, "image/png")})
    assert response.status_code == 200, response.text
    reference = response.json()["file_reference"]
    assert reference.startswith("evidence_files/EVD-000001/")
    assert reference.endswith("home-page.png")
    download = client.get(f"/api/evidence/{evidence['id']}/file")
    assert download.status_code == 200
    assert download.content == PNG
    assert download.headers["x-content-type-options"] == "nosniff"


def test_upload_rejects_unsupported_type(client, evidence):
    response = client.post(f"/api/evidence/{evidence['id']}/file", files={"file": ("run.exe", b"MZ", "application/octet-stream")})
    assert response.status_code == 422
    assert response.json()["code"] == "unsupported_file_type"


def test_upload_rejects_large_file(client, evidence, monkeypatch):
    import app.services.evidence_service as evidence_service

    monkeypatch.setattr(evidence_service, "MAX_UPLOAD_BYTES", 10)
    response = client.post(f"/api/evidence/{evidence['id']}/file", files={"file": ("big.png", PNG, "image/png")})
    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large"


def test_download_without_stored_file_is_404(client, evidence):
    assert client.get(f"/api/evidence/{evidence['id']}/file").status_code == 404


def test_manual_file_reference_is_not_served(client, evidence):
    client.patch(f"/api/evidence/{evidence['id']}", json={"file_reference": "../../backend/app/main.py"})
    assert client.get(f"/api/evidence/{evidence['id']}/file").status_code == 404
