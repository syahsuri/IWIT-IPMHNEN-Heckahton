from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter, Query, status
from fastapi.responses import FileResponse

from app.config import APP_VERSION
from app.dependencies import ActorDep, StorageDep
from app.models.activity_log import ActivityLog
from app.schemas.common import Page
from app.schemas.system import (
    BackupOut,
    BackupRequest,
    ConsistencyIssueOut,
    ConsistencyOut,
    RepairRequest,
    RepairResult,
    RestoreRequest,
    RestoreResult,
    SnapshotRestoreRequest,
    SnapshotRestoreResult,
    SystemInfo,
)
from app.services.activity_service import list_activity, log_activity
from app.services.consistency import check_consistency
from app.services.repair_service import run_repairs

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


@router.post("/api/system/restore-snapshot", response_model=SnapshotRestoreResult)
def restore_snapshot(body: SnapshotRestoreRequest, storage: StorageDep, actor: ActorDep):
    """Restore every table of a snapshot (created by "back up all"). Current files are backed up first."""
    restored = storage.restore_snapshot(body.snapshot)
    tables = [b.table for b in restored]
    log_activity(storage, actor, "system.restore_snapshot", "system", body.snapshot, ", ".join(tables))
    return SnapshotRestoreResult(snapshot=body.snapshot, tables=tables)


@router.get("/api/system/backups/{table}/{filename}")
def download_backup(table: str, filename: str, storage: StorageDep):
    path = storage.backups.path_for(f"{table}/{filename}")
    return FileResponse(path, media_type="text/csv; charset=utf-8", filename=f"{table}-{filename}")


@router.post("/api/system/repair", response_model=RepairResult)
def repair(body: RepairRequest, storage: StorageDep, actor: ActorDep):
    """Fix issues found by the data check (backup first; only affected records change)."""
    return RepairResult(changed=run_repairs(storage, list(body.actions), actor))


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
