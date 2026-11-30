import io
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pytest
from openpyxl import Workbook, load_workbook

from app.services.errors import AppError
from app.services.excel_service import (
    Column,
    Sheet,
    csv_bytes,
    protect_cell,
    read_table,
    safe_sheet_title,
    unprotect_cell,
    workbook_bytes,
)

JAKARTA = ZoneInfo("Asia/Jakarta")


def sample_sheet(title="Candidates"):
    return Sheet(
        title=title,
        columns=[
            Column("URL"),
            Column("Count", kind="int"),
            Column("Submitted at", kind="datetime"),
            Column("Day", kind="date"),
            Column("Rate", kind="percent"),
            Column("Notes", wrap=True),
        ],
        rows=[
            ["tokobudi.id", 3, datetime(2026, 11, 30, 3, 15, 42, tzinfo=timezone.utc), date(2026, 11, 20), 0.6364, "=HYPERLINK(\"x\")"],
            ["lain.id", 0, None, None, None, ""],
        ],
    )


# --- protection -------------------------------------------------------------

@pytest.mark.parametrize("value", ["=1+1", "+1", "-2", "@SUM(A1)", "\tcmd", "\rcmd", "- bullet"])
def test_protect_cell_neutralizes_formula_starts(value):
    assert protect_cell(value) == "'" + value
    assert unprotect_cell(protect_cell(value)) == value


@pytest.mark.parametrize("value", ["tokobudi.id", "", "Gambling", "'quoted already"])
def test_protect_cell_leaves_ordinary_text(value):
    assert protect_cell(value) == value
    assert unprotect_cell(value) == value


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("Candidates", "Candidates"), ("a/b:c*d?e[f]g\\h", "a b c d e f g h"), ("x" * 40, "x" * 31), ("", "Sheet")],
)
def test_safe_sheet_title(raw, expected):
    assert safe_sheet_title(raw) == expected


# --- xlsx -------------------------------------------------------------------

def test_workbook_has_formatted_headers_filters_and_frozen_row():
    wb = load_workbook(io.BytesIO(workbook_bytes([sample_sheet()], JAKARTA)))
    ws = wb["Candidates"]
    assert [c.value for c in ws[1]] == ["URL", "Count", "Submitted at", "Day", "Rate", "Notes"]
    assert ws["A1"].font.bold is True
    assert ws["A1"].fill.fgColor.rgb.endswith("1F4E79")
    assert ws.freeze_panes == "A2"
    assert ws.auto_filter.ref == "A1:F3"
    assert ws.column_dimensions["A"].width >= len("tokobudi.id")
    assert ws["F2"].alignment.wrap_text is True


def test_workbook_writes_typed_cells_in_local_time():
    ws = load_workbook(io.BytesIO(workbook_bytes([sample_sheet()], JAKARTA)))["Candidates"]
    assert ws["B2"].value == 3
    assert ws["C2"].value == datetime(2026, 11, 30, 10, 15, 42)
    assert ws["C2"].number_format == "yyyy-mm-dd hh:mm:ss"
    assert ws["D2"].value == datetime(2026, 11, 20)
    assert ws["E2"].number_format == "0.0%"
    assert ws["C3"].value is None


def test_workbook_never_stores_formulas():
    ws = load_workbook(io.BytesIO(workbook_bytes([sample_sheet()], JAKARTA)))["Candidates"]
    assert ws["F2"].data_type == "s"
    assert ws["F2"].value == "=HYPERLINK(\"x\")"


def test_workbook_with_several_sheets_and_unique_titles():
    data = workbook_bytes([sample_sheet("Report"), sample_sheet("Report")], JAKARTA)
    assert load_workbook(io.BytesIO(data)).sheetnames == ["Report", "Report (2)"]


# --- csv --------------------------------------------------------------------

def test_csv_has_bom_local_times_and_protection():
    text = csv_bytes(sample_sheet(), JAKARTA).decode("utf-8")
    assert text.startswith("﻿")
    lines = text.lstrip("﻿").splitlines()
    assert lines[0] == "URL,Count,Submitted at,Day,Rate,Notes"
    assert lines[1].startswith("tokobudi.id,3,2026-11-30 10:15:42,2026-11-20,63.6%,")
    assert "'=HYPERLINK" in lines[1]
    assert lines[2] == "lain.id,0,,,,"


# --- reading ----------------------------------------------------------------

def test_read_csv_with_bom_and_semicolons():
    content = "﻿URL;Category\ntokobudi.id;Gambling\n\nlain.id;Phishing\n".encode("utf-8")
    table = read_table("list.csv", content)
    assert table.headers == ["URL", "Category"]
    assert [(n, r) for n, r in table.rows] == [(2, ["tokobudi.id", "Gambling"]), (4, ["lain.id", "Phishing"])]


def test_read_csv_cp1252_fallback_and_unprotect():
    content = "URL,Notes\ntokobudi.id,'=caf\xe9\n".encode("cp1252")
    table = read_table("list.csv", content)
    assert table.rows[0][1] == ["tokobudi.id", "=café"]


def test_read_xlsx_round_trip_with_dates():
    wb = Workbook()
    ws = wb.active
    ws.title = "Data"
    ws.append(["URL", "Discovery date", "Count"])
    ws.append(["tokobudi.id", datetime(2026, 11, 20), 3.0])
    ws.append([None, None, None])
    buffer = io.BytesIO()
    wb.save(buffer)
    table = read_table("list.xlsx", buffer.getvalue())
    assert table.headers == ["URL", "Discovery date", "Count"]
    assert table.rows == [(2, ["tokobudi.id", "2026-11-20", "3"])]


def test_read_xlsx_prefers_candidates_sheet():
    wb = Workbook()
    wb.active.title = "Instructions"
    wb.active.append(["Read me"])
    data = wb.create_sheet("Candidates")
    data.append(["URL"])
    data.append(["tokobudi.id"])
    buffer = io.BytesIO()
    wb.save(buffer)
    assert read_table("t.xlsx", buffer.getvalue()).rows == [(2, ["tokobudi.id"])]


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("list.txt", b"URL\na.id\n", "unsupported_file_type"),
        ("list.csv", b"", "empty_file"),
        ("list.xlsx", b"not a zip", "unreadable_file"),
    ],
)
def test_read_rejects_bad_files(name, content, code):
    with pytest.raises(AppError) as exc_info:
        read_table(name, content)
    assert exc_info.value.code == code


def test_read_enforces_row_limit():
    content = ("URL\n" + "a.id\n" * 11).encode()
    with pytest.raises(AppError) as exc_info:
        read_table("list.csv", content, max_rows=10)
    assert exc_info.value.code == "too_many_rows"
