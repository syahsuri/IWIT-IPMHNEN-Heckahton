import io

from openpyxl import Workbook

from app.dependencies import get_storage
from tests.conftest import create_candidate

PREVIEW = "/api/import/candidates/preview"
COMMIT = "/api/import/candidates/commit"


def upload(client, text: str, name: str = "candidates.csv"):
    return client.post(PREVIEW, files={"file": (name, text.encode("utf-8"), "text/csv")})


SAMPLE = (
    "Website,Category,Researcher,Review status,Priority,Evidence quality,Discovery date,Evidence notes,Normalized URL,Secret\n"
    "https://www.Baru-Judi.id/?x=1,Gambling,Ani,investigating,high,strong,20/11/2026,,ignored.id,x\n"
    "tokobudi.id,Gambling,Budi,New,Low,,2026-11-21,,,\n"
    "baru-judi.id,Gambling,Ani,New,Medium,,,,,\n"
    "https://localhost/x,Phishing,Ani,New,Medium,,,,,\n"
    "lagi.id,Phishing,Ani,Approved,Urgent,,,,,\n"
    "siap.id,Piracy,Ghost,ready to submit,Medium,moderate,2026-11-22,Blocked per advisory,,\n"
)


def preview(client, text=SAMPLE):
    create_candidate(client, "https://TokoBudi.id/")
    response = upload(client, text)
    assert response.status_code == 200, response.text
    return response.json()


def test_preview_maps_columns_and_classifies_rows(client):
    body = preview(client)
    assert body["file_name"] == "candidates.csv"
    assert body["total_rows"] == 6
    assert body["counts"] == {"new": 2, "update": 1, "duplicate_existing": 0, "duplicate_in_file": 1, "invalid": 2}
    mapping = {m["column"]: m["field"] for m in body["columns"]}
    assert mapping["Website"] == "original_url"
    assert mapping["Review status"] == "internal_status"
    assert mapping["Normalized URL"] is None
    assert mapping["Secret"] is None
    notes = {m["column"]: m["note"] for m in body["columns"]}
    assert "derived" in notes["Normalized URL"]

    rows = {r["row"]: r for r in body["rows"]}
    assert rows[2]["status"] == "new"
    assert rows[2]["normalized_url"] == "baru-judi.id"
    assert rows[2]["values"]["internal_status"] == "Investigating"
    assert rows[2]["values"]["priority"] == "High"
    assert rows[2]["values"]["discovery_date"] == "2026-11-20"
    # tokobudi.id is recorded without category/researcher/date: the file fills them in
    assert rows[3]["status"] == "update"
    assert rows[3]["existing_id"] == "CAN-000001"
    assert {c["field"] for c in rows[3]["changes"]} == {"category", "researcher", "discovery_date"}
    assert rows[4]["status"] == "duplicate_in_file"
    assert rows[4]["first_row"] == 2
    assert rows[5]["status"] == "invalid"
    assert "localhost" in rows[5]["errors"][0]["message"]
    assert rows[6]["status"] == "invalid"
    fields = {e["field"] for e in rows[6]["errors"]}
    assert {"priority", "internal_status"} <= fields
    assert rows[7]["status"] == "new"
    assert any("Ghost" in w for w in rows[7]["warnings"])


def test_preview_writes_nothing(client):
    preview(client)
    assert client.get("/api/candidates").json()["total"] == 1


def test_commit_creates_new_rows_only_by_default(client):
    body = preview(client)
    result = client.post(COMMIT, json={"token": body["token"]})
    assert result.status_code == 200, result.text
    data = result.json()
    assert data["created"] == 2
    assert data["skipped_duplicates"] == 2
    assert data["skipped_invalid"] == 2
    urls = {c["normalized_url"] for c in client.get("/api/candidates", params={"page_size": 50}).json()["items"]}
    assert urls == {"tokobudi.id", "baru-judi.id", "siap.id"}
    siap = next(c for c in client.get("/api/candidates", params={"search": "siap"}).json()["items"])
    assert siap["internal_status"] == "Ready to Submit"
    assert siap["discovery_date"] == "2026-11-22"
    backups = client.get("/api/system/backups", params={"table": "candidates"}).json()
    assert any(b["reason"] == "import" for b in backups)
    actions = [a["action"] for a in client.get("/api/activity").json()["items"]]
    assert "candidate.imported" in actions


def test_commit_can_include_internal_duplicates(client):
    body = preview(client)
    data = client.post(COMMIT, json={"token": body["token"], "include_duplicates": True}).json()
    assert data["created"] == 4
    assert data["skipped_invalid"] == 2
    assert len(client.get("/api/candidates/duplicates").json()) == 2


def test_commit_rechecks_duplicates_added_after_preview(client):
    body = preview(client)
    create_candidate(client, "siap.id")
    data = client.post(COMMIT, json={"token": body["token"]}).json()
    assert data["created"] == 1
    assert data["skipped_duplicates"] == 3


def test_token_is_single_use(client):
    body = preview(client)
    assert client.post(COMMIT, json={"token": body["token"]}).status_code == 200
    again = client.post(COMMIT, json={"token": body["token"]})
    assert again.status_code == 404
    assert again.json()["code"] == "import_not_found"


def test_malformed_token_is_rejected(client):
    assert client.post(COMMIT, json={"token": "../../candidates"}).status_code in (404, 422)


def test_missing_url_column(client):
    response = upload(client, "Category,Researcher\nGambling,Ani\n")
    assert response.status_code == 422
    assert response.json()["code"] == "missing_url_column"


def test_unsupported_and_empty_files(client):
    assert client.post(PREVIEW, files={"file": ("x.pdf", b"%PDF", "application/pdf")}).json()["code"] == "unsupported_file_type"
    assert upload(client, "").json()["code"] == "empty_file"


def test_file_size_limit(client, monkeypatch):
    import app.services.import_service as import_service

    monkeypatch.setattr(import_service, "MAX_IMPORT_BYTES", 20)
    response = upload(client, SAMPLE)
    assert response.status_code == 413
    assert response.json()["code"] == "file_too_large"


def test_xlsx_import(client):
    wb = Workbook()
    ws = wb.active
    ws.append(["Original URL", "Category", "Discovery date"])
    ws.append(["xlsx-site.id/Promo", "Piracy", __import__("datetime").datetime(2026, 11, 25)])
    buffer = io.BytesIO()
    wb.save(buffer)
    response = client.post(
        PREVIEW,
        files={"file": ("list.xlsx", buffer.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
    )
    body = response.json()
    assert body["counts"]["new"] == 1
    assert body["rows"][0]["values"]["discovery_date"] == "2026-11-25"
    assert body["rows"][0]["normalized_url"] == "xlsx-site.id/Promo"


def test_template_downloads(client):
    csv_response = client.get("/api/import/candidates/template", params={"format": "csv"})
    assert csv_response.status_code == 200
    assert csv_response.text.lstrip("﻿").splitlines()[0].startswith("Original URL,Category")
    xlsx_response = client.get("/api/import/candidates/template", params={"format": "xlsx"})
    assert xlsx_response.headers["content-type"].startswith("application/vnd.openxmlformats")


def test_staged_files_live_outside_tables(client):
    body = preview(client)
    staged = get_storage().settings.data_dir / ".imports" / f"{body['token']}.json"
    assert staged.is_file()
    client.post(COMMIT, json={"token": body["token"]})
    assert not staged.exists()
