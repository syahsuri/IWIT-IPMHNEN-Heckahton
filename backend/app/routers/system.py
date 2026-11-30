from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Query, status

from app.config import APP_VERSION
from app.dependencies import ActorDep, StorageDep
from app.models.activity_log import ActivityLog
from app.schemas.common import Page
from app.schemas.system import (
    BackupOut,
    BackupRequest,
    ConsistencyIssueOut,
    ConsistencyOut,
    RestoreRequest,
    RestoreResult,
    SystemInfo,
)
from app.services.activity_service import list_activity, log_activity
from app.services.consistency import check_consistency

router = APIRouter(tags=["system"])


@router.get("/api/system/info", response_model=SystemInfo)
def info(storage: StorageDep):
    return SystemInfo(
        version=APP_VERSION,
        data_dir=str(storage.settings.data_dir),
        timezone=storage.settings.timezone,
        backup_retention=storage.settings.backup_retention,
        row_counts={name: len(store.frame()) for name, store in storage.stores.items()},
    )


@router.get("/api/system/consistency", response_model=ConsistencyOut)
def consistency(storage: StorageDep):
    report = check_consistency(storage)
    return ConsistencyOut(
        checked_at=report.checked_at,
        ok=report.ok,
        counts=report.counts(),
        tables=report.tables,
        issues=[ConsistencyIssueOut(**asdict(issue)) for issue in report.issues],
    )


@router.get("/api/system/backups", response_model=list[BackupOut])
def list_backups(storage: StorageDep, table: str | None = Query(None, pattern=r"^[a-z_]+$")):
    return [BackupOut(**asdict(b)) for b in storage.backups.list_backups(table)]


@router.post("/api/system/backups", response_model=list[BackupOut], status_code=status.HTTP_201_CREATED)
def create_backup(storage: StorageDep, actor: ActorDep, body: BackupRequest | None = None):
    reason = (body or BackupRequest()).reason
    backups = storage.backup_all(reason)
    log_activity(storage, actor, "system.backup", "system", "", f"{len(backups)} table backups ({reason})")
    return [BackupOut(**asdict(b)) for b in backups]


@router.post("/api/system/restore", response_model=RestoreResult)
def restore_backup(body: RestoreRequest, storage: StorageDep, actor: ActorDep):
    """Replace one table with a backup. The current file is backed up first (``pre-restore``)."""
    storage.restore(body.backup_id)
    table = body.backup_id.split("/", 1)[0]
    log_activity(storage, actor, "system.restore", "system", table, body.backup_id)
    return RestoreResult(restored=body.backup_id, table=table)


@router.get("/api/activity", response_model=Page[ActivityLog], tags=["activity"])
def activity(
    storage: StorageDep,
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    entity_type: str | None = None,
    entity_id: str | None = None,
    actor: str | None = None,
):
    return list_activity(storage, page, page_size, entity_type, entity_id, actor)
