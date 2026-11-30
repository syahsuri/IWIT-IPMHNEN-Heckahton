"""Spreadsheet I/O for imports, exports and reports.

* XLSX: formatted header row, frozen header, autofilter, sized columns, typed
  cells (datetimes to the second, in the configured local timezone). Text cells
  are always stored as text, so a value like ``=HYPERLINK(...)`` is never a formula.
* CSV: UTF-8 with BOM (Excel opens it correctly). Cells starting with a formula
  trigger character get a leading apostrophe (CSV/formula-injection defence);
  the reader strips it again.
* Reading: CSV (BOM / Windows-1252 fallback, ``,`` ``;`` or tab delimiters) and
  XLSX (first sheet, or one named "Candidates"), with row/column limits.

CSV files remain the source of truth; spreadsheets are only an exchange format.
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, tzinfo
from typing import Any, Literal

from openpyxl import Workbook, load_workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.services.errors import AppError

ColumnKind = Literal["text", "int", "date", "datetime", "percent"]

FORMULA_TRIGGERS = ("=", "+", "-", "@", "\t", "\r")
HEADER_FILL = PatternFill("solid", fgColor="1F4E79")
HEADER_FONT = Font(bold=True, color="FFFFFF")
DATETIME_FORMAT = "yyyy-mm-dd hh:mm:ss"
DATE_FORMAT = "yyyy-mm-dd"
MAX_COLUMN_WIDTH = 60
SUPPORTED_EXTENSIONS = (".csv", ".xlsx")


@dataclass(frozen=True, slots=True)
class Column:
    header: str
    kind: ColumnKind = "text"
    wrap: bool = False


@dataclass(frozen=True, slots=True)
class Typed:
    """A cell value that carries its own kind (for mixed-type columns, e.g. metric/value)."""

    value: Any
    kind: ColumnKind


@dataclass(slots=True)
class Sheet:
    title: str
    columns: list[Column]
    rows: list[list[Any]] = field(default_factory=list)


@dataclass(slots=True)
class Table:
    """Parsed upload: header cells and ``(row_number, cells)`` for each non-blank row."""

    headers: list[str]
    rows: list[tuple[int, list[str]]]
    sheet: str | None = None


# ----------------------------------------------------------------- protection

def protect_cell(text: str) -> str:
    """Prefix values that spreadsheet apps would evaluate as formulas."""
    return "'" + text if text.startswith(FORMULA_TRIGGERS) else text


def unprotect_cell(text: str) -> str:
    """Undo :func:`protect_cell` (only for apostrophes it would have added)."""
    if len(text) > 1 and text[0] == "'" and text[1:].startswith(FORMULA_TRIGGERS):
        return text[1:]
    return text


def safe_sheet_title(title: str) -> str:
    cleaned = re.sub(r"[\[\]:*?/\\]", " ", title).strip()
    return cleaned[:31] or "Sheet"


# ---------------------------------------------------------------------- write

def _local(value: datetime, tz: tzinfo) -> datetime:
    return value.astimezone(tz).replace(tzinfo=None) if value.tzinfo else value


def workbook_bytes(sheets: list[Sheet], tz: tzinfo) -> bytes:
    # Write-only (streaming) mode: several times faster and far lighter on memory for
    # thousands of rows. Layout (widths, freeze, filter) must be set before rows are added.
    wb = Workbook(write_only=True)
    used: set[str] = set()
    for sheet in sheets:
        title = safe_sheet_title(sheet.title)
        base, n = title, 2
        while title in used:
            suffix = f" ({n})"
            title = base[: 31 - len(suffix)] + suffix
            n += 1
        used.add(title)
        _write_sheet(wb.create_sheet(title), sheet, tz)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


_WRAP = Alignment(wrap_text=True, vertical="top")


def _cell_spec(value: Any, column: Column, tz: tzinfo) -> tuple[Any, str | None, int, bool]:
    """(value, number_format, display width, force text) for one cell."""
    if isinstance(value, Typed):
        column, value = Column(column.header, value.kind, column.wrap), value.value
    if value is None or value == "":
        return None, None, 0, False
    if column.kind == "datetime" and isinstance(value, datetime):
        return _local(value, tz), DATETIME_FORMAT, 19, False
    if column.kind == "date" and isinstance(value, date):
        return value, DATE_FORMAT, 10, False
    if column.kind == "percent" and isinstance(value, (int, float)):
        return value, "0.0%", 6, False
    if column.kind == "int" and isinstance(value, (int, float)):
        return value, None, len(str(value)), False
    text = str(value)
    # openpyxl stores a str as a formula only when it starts with "=": force those to text.
    return text, None, max((len(line) for line in text.splitlines()), default=0), text.startswith("=")


def _write_sheet(ws, sheet: Sheet, tz: tzinfo) -> None:
    specs = [[_cell_spec(v, c, tz) for c, v in zip(sheet.columns, row)] for row in sheet.rows]
    widths = [len(column.header) for column in sheet.columns]
    for row in specs:
        for i, (_, _, display, _) in enumerate(row):
            widths[i] = max(widths[i], display)
    for col_index, width in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(col_index)].width = min(width + 2, MAX_COLUMN_WIDTH)
    ws.freeze_panes = "A2"
    last = get_column_letter(max(len(sheet.columns), 1))
    ws.auto_filter.ref = f"A1:{last}{len(sheet.rows) + 1}"

    header = []
    for column in sheet.columns:
        cell = WriteOnlyCell(ws, value=column.header)
        cell.font, cell.fill, cell.alignment = HEADER_FONT, HEADER_FILL, Alignment(vertical="center")
        header.append(cell)
    ws.append(header)

    wrap_columns = [column.wrap for column in sheet.columns]
    for row in specs:
        cells = []
        for (value, number_format, _, force_text), wrap in zip(row, wrap_columns):
            if value is None:
                cells.append(None)
                continue
            if number_format is None and not wrap and not force_text:
                cells.append(value)  # plain numbers need no cell object
                continue
            cell = WriteOnlyCell(ws, value=value)
            if force_text:
                cell.data_type = "s"  # never a formula, whatever the text starts with
            if number_format:
                cell.number_format = number_format
            if wrap:
                cell.alignment = _WRAP
            cells.append(cell)
        ws.append(cells)


def _csv_text(value: Any, column: Column, tz: tzinfo) -> str:
    if isinstance(value, Typed):
        column, value = Column(column.header, value.kind), value.value
    if value is None:
        return ""
    if isinstance(value, datetime):
        return _local(value, tz).strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if column.kind == "percent" and isinstance(value, (int, float)):
        return f"{value * 100:.1f}%"
    return protect_cell(str(value))


def csv_bytes(sheet: Sheet, tz: tzinfo) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([column.header for column in sheet.columns])
    for row in sheet.rows:
        writer.writerow([_csv_text(value, column, tz) for column, value in zip(sheet.columns, row)])
    return ("﻿" + buffer.getvalue()).encode("utf-8")


# ----------------------------------------------------------------------- read

def read_table(filename: str, content: bytes, max_rows: int = 5000, max_columns: int = 60) -> Table:
    name = (filename or "").lower()
    if not name.endswith(SUPPORTED_EXTENSIONS):
        raise AppError("Upload a .csv or .xlsx file.", code="unsupported_file_type", status_code=422)
    if not content.strip():
        raise AppError("The file is empty.", code="empty_file", status_code=422)
    table = _read_xlsx(content) if name.endswith(".xlsx") else _read_csv(content)
    if not any(h.strip() for h in table.headers):
        raise AppError("The first row must contain column headers.", code="empty_file", status_code=422)
    if len(table.headers) > max_columns:
        raise AppError(f"The file has more than {max_columns} columns.", code="too_many_columns", status_code=422)
    if len(table.rows) > max_rows:
        raise AppError(
            f"The file has {len(table.rows)} data rows; the limit is {max_rows} per import.",
            code="too_many_rows",
            status_code=422,
        )
    return table


def _read_csv(content: bytes) -> Table:
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = content.decode("cp1252", errors="replace")
    try:
        delimiter = csv.Sniffer().sniff(text[:4096], delimiters=",;\t").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    headers: list[str] | None = None
    rows: list[tuple[int, list[str]]] = []
    try:
        for record in reader:
            cells = [unprotect_cell(c.strip()) for c in record]
            if headers is None:
                headers = cells
                continue
            if any(cells):
                rows.append((reader.line_num, cells))
    except csv.Error as exc:
        raise AppError(f"The CSV file could not be parsed: {exc}", code="unreadable_file", status_code=422) from exc
    return Table(headers=headers or [], rows=rows)


def _xlsx_cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, datetime):
        return value.date().isoformat() if value.time() == datetime.min.time() else value.isoformat(sep=" ")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return unprotect_cell(str(value).strip())


def _read_xlsx(content: bytes) -> Table:
    try:
        wb = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except Exception as exc:  # zipfile/XML errors from damaged or disguised files
        raise AppError("The Excel file could not be read. Save it as .xlsx and try again.", code="unreadable_file", status_code=422) from exc
    try:
        ws = wb["Candidates"] if "Candidates" in wb.sheetnames else wb.worksheets[0]
        headers: list[str] | None = None
        rows: list[tuple[int, list[str]]] = []
        for number, values in enumerate(ws.iter_rows(values_only=True), start=1):
            cells = [_xlsx_cell(v) for v in values]
            if headers is None:
                headers = cells
                continue
            if any(cells):
                rows.append((number, cells))
        while headers and headers[-1] == "":
            headers.pop()
        rows = [(n, cells[: len(headers or [])]) for n, cells in rows]
        return Table(headers=headers or [], rows=rows, sheet=ws.title)
    finally:
        wb.close()
