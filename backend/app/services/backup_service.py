"""Versioned file backups under ``data/backups/<table>/``.

Backup ids look like ``candidates/20261130T101500123456Z__delete.csv`` and are
always resolved inside the backups directory (no path traversal).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from app.services.errors import BackupNotFoundError
from app.utils.atomic import atomic_write_bytes

_TABLE_RE = re.compile(r"^[a-z][a-z0-9_]{0,63}$")
_FILE_RE = re.compile(r"^(\d{8}T\d{12}Z)__([a-z0-9\-]{1,40})(?:~\d+)?\.csv$")
_TS_FORMAT = "%Y%m%dT%H%M%S%fZ"
_STAMP_RE = re.compile(r"^\d{8}T\d{12}Z$")


@dataclass(frozen=True, slots=True)
class BackupInfo:
    id: str
    table: str
    filename: str
    created_at: datetime
    reason: str
    size: int
    snapshot: str  # timestamp shared by all tables backed up together


class BackupService:
    def __init__(self, root: Path, retention: int = 50) -> None:
        self.root = Path(root)
        self.retention = max(1, retention)

    @staticmethod
    def new_stamp() -> str:
        return datetime.now(timezone.utc).strftime(_TS_FORMAT)

    def create_backup(self, source: Path, table: str, reason: str, stamp: str | None = None) -> BackupInfo | None:
        """Copy ``source`` into the backup store. Returns ``None`` if it does not exist.

        Pass the same ``stamp`` for several tables to make them one restorable snapshot.
        """
        source = Path(source)
        if not source.exists():
            return None
        if not _TABLE_RE.match(table):
            raise ValueError(f"Invalid table name for backup: {table!r}")
        slug = _slug(reason)
        stamp = stamp if stamp and _STAMP_RE.match(stamp) else self.new_stamp()
        folder = self.root / table
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{stamp}__{slug}.csv"
        counter = 1
        while dest.exists():
            dest = folder / f"{stamp}__{slug}~{counter}.csv"
            counter += 1
        atomic_write_bytes(dest, source.read_bytes())
        self.prune(table)
        return self._info(dest)

    def list_backups(self, table: str | None = None) -> list[BackupInfo]:
        if not self.root.exists():
            return []
        folders = [self.root / table] if table else [p for p in self.root.iterdir() if p.is_dir()]
        infos: list[BackupInfo] = []
        for folder in folders:
            if not folder.is_dir() or not _TABLE_RE.match(folder.name):
                continue
            for path in folder.iterdir():
                if path.is_file() and _FILE_RE.match(path.name):
                    infos.append(self._info(path))
        infos.sort(key=lambda b: (b.created_at, b.filename), reverse=True)
        return infos

    def path_for(self, backup_id: str) -> Path:
        """Resolve a backup id to its file, refusing anything outside the store."""
        parts = (backup_id or "").replace("\\", "/").split("/")
        if len(parts) != 2 or not _TABLE_RE.match(parts[0]) or not _FILE_RE.match(parts[1]):
            raise BackupNotFoundError(f"Unknown backup id: {backup_id!r}")
        root = self.root.resolve()
        path = (root / parts[0] / parts[1]).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            raise BackupNotFoundError(f"Unknown backup id: {backup_id!r}")
        return path

    def prune(self, table: str) -> None:
        backups = self.list_backups(table)
        for stale in backups[self.retention:]:
            (self.root / stale.id).unlink(missing_ok=True)

    def _info(self, path: Path) -> BackupInfo:
        match = _FILE_RE.match(path.name)
        assert match is not None
        created = datetime.strptime(match.group(1), _TS_FORMAT).replace(tzinfo=timezone.utc)
        return BackupInfo(
            id=f"{path.parent.name}/{path.name}",
            table=path.parent.name,
            filename=path.name,
            created_at=created,
            reason=match.group(2),
            size=path.stat().st_size,
            snapshot=match.group(1),
        )


def _slug(reason: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", (reason or "").lower()).strip("-")[:40].strip("-")
    return slug or "manual"
