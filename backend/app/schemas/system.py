from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.common import InputModel


class BackupOut(BaseModel):
    id: str
    table: str
    filename: str
    created_at: datetime
    reason: str
    size: int
    snapshot: str


class SnapshotRestoreRequest(InputModel):
    snapshot: str = Field(pattern=r"^\d{8}T\d{12}Z$")


class SnapshotRestoreResult(BaseModel):
    snapshot: str
    tables: list[str]


class RepairRequest(InputModel):
    actions: list[Literal["normalized_urls", "submission_status"]] = Field(min_length=1)


class RepairResult(BaseModel):
    changed: dict[str, int]


class BackupRequest(InputModel):
    reason: str = Field(default="manual", max_length=40)


class RestoreRequest(InputModel):
    backup_id: str = Field(min_length=1, max_length=200)


class RestoreResult(BaseModel):
    restored: str
    table: str


class ConsistencyIssueOut(BaseModel):
    severity: str
    table: str
    code: str
    message: str
    record_id: str | None = None
    line: int | None = None


class ConsistencyOut(BaseModel):
    checked_at: datetime
    ok: bool
    counts: dict[str, int]
    tables: dict[str, int]
    issues: list[ConsistencyIssueOut]


class SystemInfo(BaseModel):
    version: str
    data_dir: str
    timezone: str
    backup_retention: int
    row_counts: dict[str, int]
