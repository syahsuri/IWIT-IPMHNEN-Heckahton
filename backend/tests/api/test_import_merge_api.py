"""Exchanging candidate exports between teammates: merge instead of skip."""

from __future__ import annotations

import csv
import io

from tests.conftest import create_candidate

PREVIEW = "/api/import/candidates/preview"
COMMIT = "/api/import/candidates/commit"
HEADER = [
    "ID", "Original URL", "Normalized URL", "Category", "Researcher", "Evidence notes",
    "Internal review status", "Priority", "Site status", "Site checked at (Asia/Jakarta)", "Site title",
    "AI verdict", "AI confidence", "AI assessed at (Asia/Jakarta)", "Updated at (Asia/Jakarta)",
]


def export_csv(rows: list[dict[str, str]]) -> bytes:
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=HEADER)
    writer.writeheader()
    for row in rows:
        writer.writerow({k: row.get(k, "") for k in HEADER})
    return buffer.getvalue().encode("utf-8")


def merge(client, rows, update_existing=True):
    preview = client.post(PREVIEW, files={"file": ("teammate.csv", export_csv(rows), "text/csv")})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    result = client.post(COMMIT, json={"token": body["token"], "update_existing": update_existing})
    assert result.status_code == 200, result.text
    return body, result.json()


def get(client, cid):
    return client.get(f"/api/candidates/{cid}").json()


def test_newer_edit_wins_and_blank_fields_are_filled(client):
    mine = create_candidate(client, "slot-a.id", category="Judi Online", priority="Low")
    body, result = merge(client, [{
        "Original URL": "slot-a.id", "Category": "Judi Online", "Researcher": "Budi", "Priority": "High",
        "Evidence notes": "Deposit page lists BCA account", "Internal review status": "Approved",
        "Updated at (Asia/Jakarta)": "2099-01-01 10:00:00",
    }])
    assert body["counts"]["update"] == 1
    assert result["updated"] == 1 and result["created"] == 0
    after = get(client, mine["id"])
    assert after["researcher"] == "Budi" and after["priority"] == "High"
    assert after["internal_status"] == "Approved"
    assert after["updated_at"].startswith("2099-01-01T10:00:00")  # original edit time kept


def test_older_file_only_fills_blanks_and_never_downgrades_a_decision(client):
    mine = create_candidate(client, "slot-b.id", priority="Low", evidence_notes="seen", internal_status="Approved")
    _, result = merge(client, [{
        "Original URL": "slot-b.id", "Researcher": "Budi", "Priority": "High", "Internal review status": "New",
        "Updated at (Asia/Jakarta)": "2000-01-01 10:00:00",
    }])
    after = get(client, mine["id"])
    assert result["updated"] == 1
    assert after["researcher"] == "Budi"  # was blank
    assert after["priority"] == "Low"  # mine is newer
    assert after["internal_status"] == "Approved"


def test_site_and_ai_data_taken_by_their_own_timestamps(client):
    mine = create_candidate(client, "slot-c.id")
    _, result = merge(client, [{
        "Original URL": "slot-c.id", "Site status": "Live", "Site checked at (Asia/Jakarta)": "2026-12-05 01:00:00",
        "Site title": "SLOT GACOR", "AI verdict": "Likely illegal", "AI confidence": "85",
        "AI assessed at (Asia/Jakarta)": "2026-12-05 01:01:00", "Updated at (Asia/Jakarta)": "2000-01-01 00:00:00",
    }])
    after = get(client, mine["id"])
    assert result["updated"] == 1
    assert after["site_status"] == "Live" and after["site_title"] == "SLOT GACOR"
    assert after["ai_verdict"] == "Likely illegal" and after["ai_confidence"] == 85
    assert after["updated_at"] == mine["updated_at"]  # advisory data is not an edit


def test_exchange_is_idempotent(client):
    create_candidate(client, "slot-d.id")
    rows = [{"Original URL": "slot-d.id", "Researcher": "Budi", "Updated at (Asia/Jakarta)": "2099-01-01 10:00:00"},
            {"Original URL": "baru.id", "Researcher": "Budi", "Site status": "Live",
             "Site checked at (Asia/Jakarta)": "2026-12-05 01:00:00", "Updated at (Asia/Jakarta)": "2026-12-05 02:00:00"}]
    _, first = merge(client, rows)
    assert first["created"] == 1 and first["updated"] == 1
    body, second = merge(client, rows)
    assert body["counts"]["update"] == 0 and body["counts"]["duplicate_existing"] == 2
    assert second["updated"] == 0 and second["unchanged"] == 2 and second["created"] == 0
    new = next(c for c in client.get("/api/candidates", params={"search": "baru"}).json()["items"])
    assert new["site_status"] == "Live"


def test_without_update_existing_rows_are_skipped(client):
    mine = create_candidate(client, "slot-e.id")
    _, result = merge(client, [{"Original URL": "slot-e.id", "Researcher": "Budi"}], update_existing=False)
    assert result["updated"] == 0 and result["skipped_duplicates"] == 1
    assert get(client, mine["id"])["researcher"] == ""


def test_bad_site_values_are_warnings_not_errors(client):
    preview = client.post(PREVIEW, files={"file": ("t.csv", export_csv([{"Original URL": "x-slot.id", "Site status": "Weird", "AI confidence": "500"}]), "text/csv")}).json()
    row = preview["rows"][0]
    assert row["status"] == "new"
    assert any("site status" in w for w in row["warnings"]) and any("ai confidence" in w for w in row["warnings"])
