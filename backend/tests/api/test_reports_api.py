import io

from openpyxl import load_workbook

from tests.conftest import create_candidate, create_submission, set_status


def xlsx(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    return load_workbook(io.BytesIO(response.content))


def csv_lines(response):
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/csv")
    return response.content.decode("utf-8").lstrip("﻿").splitlines()


def seed(client):
    client.post("/api/team", json={"name": "Ani"})
    create_candidate(client, "alpha.id", category="Gambling", researcher="Ani", reviewer_notes="=HYPERLINK(\"evil\")")
    create_candidate(client, "beta.id", category="Phishing", researcher="Ani")
    create_candidate(client, "www.alpha.id", category="Gambling", allow_duplicate=True)
    a = create_submission(client, "alpha.id", submitted_at="2026-11-29T10:00:05+07:00")
    b = create_submission(client, "beta.id", submitted_at="2026-11-30T09:00:00+07:00")
    c = create_submission(client, "gamma.id", submitted_at="2026-11-30T10:00:00+07:00")
    create_submission(client, "delta.id", submitted_at="2026-11-30T11:00:00+07:00")
    set_status(client, a["id"], "Valid")
    set_status(client, b["id"], "Rejected", rejection_reason="Out of scope")
    set_status(client, c["id"], "Duplicate")


def test_report_catalog(client):
    catalog = client.get("/api/reports").json()
    keys = {r["key"] for r in catalog}
    assert {
        "candidates",
        "submissions",
        "submissions-valid",
        "submissions-pending",
        "submissions-rejected",
        "submissions-duplicate",
        "internal-duplicates",
        "performance",
        "scoring",
        "workbook",
    } <= keys
    workbook = next(r for r in catalog if r["key"] == "workbook")
    assert workbook["formats"] == ["xlsx"]


def test_candidates_csv_export(client):
    seed(client)
    response = client.get("/api/reports/candidates", params={"format": "csv"})
    lines = csv_lines(response)
    assert lines[0].startswith("ID,Original URL,Normalized URL,Domain,Category")
    assert len(lines) == 4
    assert "attachment" in response.headers["content-disposition"]
    assert "iwit-candidates-" in response.headers["content-disposition"]
    assert "'=HYPERLINK" in "\n".join(lines)


def test_candidates_export_respects_filters(client):
    seed(client)
    ws = xlsx(client.get("/api/reports/candidates", params={"format": "xlsx", "category": "Gambling"})).active
    assert ws.max_row == 3
    assert {ws.cell(row=r, column=5).value for r in (2, 3)} == {"Gambling"}
    notes_col = [c.value for c in ws[1]].index("Reviewer notes") + 1
    formula_cell = next(ws.cell(row=r, column=notes_col) for r in (2, 3) if ws.cell(row=r, column=notes_col).value)
    assert formula_cell.data_type == "s"


def test_submission_status_reports(client):
    seed(client)
    for key, status, count in [
        ("submissions-valid", "Valid", 1),
        ("submissions-pending", "Pending", 1),
        ("submissions-rejected", "Rejected", 1),
        ("submissions-duplicate", "Duplicate", 1),
        ("submissions", None, 4),
    ]:
        ws = xlsx(client.get(f"/api/reports/{key}", params={"format": "xlsx"})).active
        header = [c.value for c in ws[1]]
        status_col = header.index("Official status") + 1
        values = [ws.cell(row=r, column=status_col).value for r in range(2, ws.max_row + 1)]
        assert len(values) == count, key
        if status:
            assert set(values) == {status}
    rejected = csv_lines(client.get("/api/reports/submissions-rejected", params={"format": "csv"}))
    assert "Out of scope" in rejected[1]


def test_submission_times_keep_seconds(client):
    seed(client)
    ws = xlsx(client.get("/api/reports/submissions-valid", params={"format": "xlsx"})).active
    header = [c.value for c in ws[1]]
    at = next(h for h in header if h.startswith("Submitted at"))
    assert "Asia/Jakarta" in at
    cell = ws.cell(row=2, column=header.index(at) + 1)
    assert cell.value.second == 5
    assert cell.number_format == "yyyy-mm-dd hh:mm:ss"


def test_internal_duplicates_report(client):
    seed(client)
    lines = csv_lines(client.get("/api/reports/internal-duplicates", params={"format": "csv"}))
    assert len(lines) == 3
    assert lines[1].startswith("alpha.id,2,CAN-000001,Yes")
    assert lines[2].startswith("alpha.id,2,CAN-000003,No")


def test_performance_report(client):
    seed(client)
    lines = csv_lines(client.get("/api/reports/performance", params={"format": "csv"}))
    assert lines[0].startswith("Name,Team member,Role")
    ani = next(line for line in lines if line.startswith("Ani,"))
    assert ani.startswith("Ani,Yes,Researcher,,2,4,1,1,1,1,1")


def test_scoring_summary_workbook(client):
    seed(client)
    wb = xlsx(client.get("/api/reports/scoring", params={"format": "xlsx"}))
    assert wb.sheetnames == ["Summary", "Chronology", "By member"]
    summary = {row[0].value: row[1].value for row in wb["Summary"].iter_rows(min_row=2)}
    assert summary["Confirmed points"] == 1
    assert summary["Final point URL"] == "alpha.id"
    assert summary["Final point submitted at"].second == 5
    assert summary["Validation success rate"] == round(1 / 3, 4)
    chronology = wb["Chronology"]
    assert chronology.max_row == 5
    finals = [chronology.cell(row=r, column=chronology.max_column).value for r in range(2, 6)]
    assert finals.count("Yes") == 1


def test_complete_workbook(client):
    seed(client)
    wb = xlsx(client.get("/api/reports/workbook", params={"format": "xlsx"}))
    assert {"Candidates", "Submissions", "Internal duplicates", "Performance", "Summary", "Chronology"} <= set(wb.sheetnames)


def test_unknown_report_and_bad_format(client):
    assert client.get("/api/reports/secrets").status_code == 404
    assert client.get("/api/reports/candidates", params={"format": "pdf"}).status_code == 422
    assert client.get("/api/reports/workbook", params={"format": "csv"}).status_code == 422


def test_export_can_be_reimported_as_duplicates(client):
    seed(client)
    exported = client.get("/api/reports/candidates", params={"format": "csv"}).content
    preview = client.post("/api/import/candidates/preview", files={"file": ("export.csv", exported, "text/csv")}).json()
    assert preview["counts"]["new"] == 0
    assert preview["counts"]["duplicate_existing"] == 2
    assert preview["counts"]["duplicate_in_file"] == 1
