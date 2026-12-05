from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import InputModel


class ImportColumnOut(BaseModel):
    column: str
    field: str | None
    note: str


class ImportRowError(BaseModel):
    field: str
    message: str


class ImportChangeOut(BaseModel):
    field: str
    old: str
    new: str


class ImportRowOut(BaseModel):
    row: int
    status: Literal["new", "update", "duplicate_existing", "duplicate_in_file", "invalid"]
    original_url: str
    normalized_url: str | None
    values: dict[str, str | None]
    errors: list[ImportRowError]
    warnings: list[str]
    existing_id: str | None
    first_row: int | None
    changes: list[ImportChangeOut] = []


class ImportPreviewOut(BaseModel):
    token: str
    file_name: str
    sheet: str | None
    total_rows: int
    counts: dict[str, int]
    columns: list[ImportColumnOut]
    rows: list[ImportRowOut]


class ImportCommitIn(InputModel):
    token: str = Field(min_length=1, max_length=64)
    include_duplicates: bool = Field(
        default=False, description="Also create rows whose normalized URL is already recorded (flagged as internal duplicates)."
    )
    update_existing: bool = Field(
        default=False, description="Merge newer information from the file into candidates already recorded (teammate exchange)."
    )


class ImportResultOut(BaseModel):
    created: int
    skipped_duplicates: int
    skipped_invalid: int
    created_ids: list[str]
    file_name: str
    updated: int = 0
    unchanged: int = 0
    updated_ids: list[str] = []


class ReportOut(BaseModel):
    key: str
    title: str
    description: str
    group: str
    formats: list[str]
