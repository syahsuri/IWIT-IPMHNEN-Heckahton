"""CSV storage engine.

CSV files in ``data/`` are the single source of truth. Guarantees:

* **Atomic writes** - temp file + fsync + rename; a crash never leaves a half-written table.
* **Locking** - a per-table OS file lock (cross-process) plus a thread lock.
* **Validation before write** - every record passes its Pydantic model first;
  bulk operations are all-or-nothing.
* **Backups** - taken before deletes, bulk writes, replacements, restores, and
  before re-saving a file that had unreadable content (``pre-repair``).
* **Tolerant reads** - malformed rows are skipped and reported (never silently
  dropped from disk without a backup), short rows are padded, unknown columns
  are preserved, missing columns are added, non-UTF-8 files are decoded with a
  Windows-1252 fallback.
* **Unique ids** - sequential ``PREFIX-000001`` ids are generated under the lock.
"""

from __future__ import annotations

import csv
import io
import re
import threading
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterable, Iterator

import pandas as pd
from filelock import FileLock, Timeout
from pydantic import BaseModel, ValidationError

from app.config import Settings
from app.models.common import CSVModel, now
from app.models.tables import ALL_TABLES, TableSpec
from app.services.backup_service import BackupInfo, BackupService
from app.services.errors import (
    BackupNotFoundError,
    DuplicateIdError,
    RecordNotFoundError,
    RecordValidationError,
    StorageBusyError,
    StorageError,
)
from app.utils.atomic import atomic_write_bytes, atomic_write_text

__all__ = ["CSVStore", "ReadIssue", "Storage", "TableSnapshot", "TableSpec"]

csv.field_size_limit(16 * 1024 * 1024)

_ID_RE = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")

# Read problems whose data would be lost if the file were re-saved as parsed.
# A byte-for-byte backup is taken before the first write in that situation.
_REPAIR_KINDS = frozenset(
    {"malformed_row", "csv_error", "encoding_fallback", "nul_bytes", "duplicate_header", "unrecognized_header"}
)


@dataclass(frozen=True, slots=True)
class ReadIssue:
    kind: str
    message: str
    line: int | None = None
    raw: str = ""


@dataclass(slots=True)
class TableView:
    """Rows that pass schema validation.

    ``frame`` holds the string cells of valid rows with index ``0..n-1``;
    ``models[i]`` is the parsed record of ``frame`` row ``i``. Treat models as
    read-only: they are shared with the cache.
    """

    frame: pd.DataFrame
    models: list[CSVModel]
    errors: list[dict[str, Any]]

    @property
    def invalid_count(self) -> int:
        return len(self.errors)


@dataclass(slots=True)
class TableSnapshot:
    frame: pd.DataFrame
    line_numbers: list[int]
    issues: list[ReadIssue] = field(default_factory=list)
    extra_columns: list[str] = field(default_factory=list)
    missing_columns: list[str] = field(default_factory=list)
    parsed: TableView | None = None

    @property
    def needs_repair(self) -> bool:
        return any(issue.kind in _REPAIR_KINDS for issue in self.issues)

    def copy(self) -> TableSnapshot:
        return TableSnapshot(
            frame=self.frame.copy(),
            line_numbers=list(self.line_numbers),
            issues=list(self.issues),
            extra_columns=list(self.extra_columns),
            missing_columns=list(self.missing_columns),
        )


class CSVStore:
    """One CSV-backed table."""

    def __init__(
        self,
        spec: TableSpec,
        data_dir: Path,
        backups: BackupService,
        locks_dir: Path | None = None,
        lock_timeout: float = 10.0,
    ) -> None:
        self.spec = spec
        self.path = Path(data_dir) / spec.filename
        self.backups = backups
        self.lock_path = (Path(locks_dir) if locks_dir else Path(data_dir) / ".locks") / f"{spec.filename}.lock"
        self._lock_timeout = lock_timeout
        self._thread_lock = threading.RLock()
        self._file_lock = FileLock(str(self.lock_path), timeout=lock_timeout)
        self._cache: tuple[tuple[int, int, int], TableSnapshot] | None = None
        self._memo: dict[tuple[str, ...], CSVModel] = {}

    # ------------------------------------------------------------------ locking

    @contextmanager
    def locked(self) -> Iterator[None]:
        """Hold this table's lock (thread + cross-process) for a compound operation."""
        with self._thread_lock:
            self.lock_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                self._file_lock.acquire(timeout=self._lock_timeout)
            except Timeout as exc:
                raise StorageBusyError(
                    f"'{self.spec.filename}' is locked by another operation; try again shortly."
                ) from exc
            try:
                yield
            finally:
                self._file_lock.release()

    # -------------------------------------------------------------------- reads

    def ensure_file(self) -> None:
        """Create the file with just a header row if it does not exist."""
        with self.locked():
            if not self.path.exists():
                self._write(self._to_csv(pd.DataFrame(columns=self.spec.columns)))

    def snapshot(self) -> TableSnapshot:
        """Parsed table (string cells) plus any read issues. Safe to mutate."""
        with self.locked():
            return self._load().copy()

    def frame(self) -> pd.DataFrame:
        return self.snapshot().frame

    def get_row(self, record_id: str) -> dict[str, str] | None:
        with self.locked():
            frame = self._load().frame
            matches = frame.index[frame["id"] == record_id]
            return None if len(matches) == 0 else frame.loc[matches[0]].to_dict()

    def get(self, record_id: str) -> CSVModel | None:
        row = self.get_row(record_id)
        return None if row is None else self._validate(row)

    def view(self) -> TableView:
        """Validated rows. Parsing is cached until the file changes."""
        with self.locked():
            parsed = self._parsed(self._load())
        return TableView(parsed.frame.copy(), list(parsed.models), list(parsed.errors))

    def parse_all(self) -> tuple[list[CSVModel], list[dict[str, Any]]]:
        """Validate every row. Returns ``(valid_models, row_errors)``."""
        view = self.view()
        return view.models, view.errors

    def all(self) -> list[CSVModel]:
        """All valid records. Invalid rows are skipped here and surfaced by the
        consistency checker (``parse_all`` returns them explicitly)."""
        return self.parse_all()[0]

    # ------------------------------------------------------------------- writes

    def create(self, data: BaseModel | dict[str, Any]) -> CSVModel:
        model = self._validate(data)
        with self.locked():
            snapshot = self._load()
            self._assign_ids([model], set(snapshot.frame["id"]))
            frame = _concat(snapshot.frame, self._frame_from([model], snapshot.frame.columns))
            self._commit(frame, snapshot)
        return model

    def bulk_create(self, items: Iterable[BaseModel | dict[str, Any]], reason: str = "bulk-create") -> list[CSVModel]:
        models = self._validate_many(items)
        if not models:
            return []
        with self.locked():
            snapshot = self._load()
            self._assign_ids(models, set(snapshot.frame["id"]))
            frame = _concat(snapshot.frame, self._frame_from(models, snapshot.frame.columns))
            self._commit(frame, snapshot, backup_reason=reason)
        return models

    def update(self, record_id: str, changes: dict[str, Any]) -> CSVModel:
        changes = self._prepare_changes(changes, record_id)
        with self.locked():
            snapshot = self._load()
            index = self._index_of(snapshot.frame, record_id)
            current = {column: snapshot.frame.at[index, column] for column in self.spec.columns}
            model = self._validate({**current, **changes})
            frame = snapshot.frame.copy()
            row = model.to_row()
            for column in self.spec.columns:
                frame.at[index, column] = row[column]
            self._commit(frame, snapshot)
        return model

    def update_many(self, record_ids: Iterable[str], changes: dict[str, Any], reason: str = "bulk-update") -> list[CSVModel]:
        """Apply the same changes to several records in one all-or-nothing write."""
        return self.update_rows({record_id: dict(changes) for record_id in dict.fromkeys(record_ids)}, reason)

    def update_rows(self, changes_by_id: dict[str, dict[str, Any]], reason: str = "bulk-update") -> list[CSVModel]:
        """Apply per-record changes in one all-or-nothing write (backup taken first).

        An empty change set still re-validates the record, which recomputes derived
        fields (e.g. normalized URLs) - used by data repairs.
        """
        prepared = {record_id: self._prepare_changes(changes, record_id) for record_id, changes in changes_by_id.items()}
        with self.locked():
            snapshot = self._load()
            frame = snapshot.frame.copy()
            indices = {record_id: self._index_of(frame, record_id) for record_id in prepared}
            models: list[CSVModel] = []
            errors: list[dict[str, Any]] = []
            for position, (record_id, changes) in enumerate(prepared.items()):
                current = {column: frame.at[indices[record_id], column] for column in self.spec.columns}
                try:
                    models.append(self._validate({**current, **changes}, position))
                except RecordValidationError as exc:
                    errors.extend(exc.errors)
            if errors:
                raise RecordValidationError(f"Invalid {self.spec.name} update; nothing was saved.", errors)
            for model in models:
                row = model.to_row()
                for column in self.spec.columns:
                    frame.at[indices[model.id], column] = row[column]
            if models:
                self._commit(frame, snapshot, backup_reason=reason)
        return models

    def delete_where(self, column: str, value: str, reason: str = "delete") -> int:
        """Delete every row whose ``column`` equals ``value``. Returns the count."""
        with self.locked():
            snapshot = self._load()
            mask = snapshot.frame[column] == value
            count = int(mask.sum())
            if count:
                frame = snapshot.frame[~mask].reset_index(drop=True)
                self._commit(frame, snapshot, backup_reason=reason)
        return count

    def replace_values(self, column: str, old: str, new: str, reason: str = "bulk-update") -> int:
        """Replace exact cell matches in one column (e.g. a renamed researcher)."""
        if column not in self.spec.columns:
            raise StorageError(f"Unknown column '{column}' for {self.spec.name}.")
        with self.locked():
            snapshot = self._load()
            mask = snapshot.frame[column] == old
            count = int(mask.sum())
            if count:
                frame = snapshot.frame.copy()
                frame.loc[mask, column] = new
                self._commit(frame, snapshot, backup_reason=reason)
        return count

    def delete(self, record_id: str) -> dict[str, str]:
        with self.locked():
            snapshot = self._load()
            index = self._index_of(snapshot.frame, record_id)
            removed = snapshot.frame.loc[index].to_dict()
            frame = snapshot.frame.drop(index=index).reset_index(drop=True)
            self._commit(frame, snapshot, backup_reason="delete")
        return removed

    def replace_all(self, items: Iterable[BaseModel | dict[str, Any]], reason: str = "replace") -> list[CSVModel]:
        """Replace the whole table (all-or-nothing). The previous file is backed up."""
        models = self._validate_many(items)
        with self.locked():
            snapshot = self._load()
            self._assign_ids(models, set())
            frame = self._frame_from(models, self.spec.columns)
            self._commit(frame, snapshot, backup_reason=reason)
        return models

    def backup(self, reason: str, stamp: str | None = None) -> BackupInfo | None:
        with self.locked():
            return self._backup(reason, stamp)

    def check_restorable(self, source: Path) -> bytes:
        """Return the backup's bytes if it looks like this table; raise otherwise."""
        data = Path(source).read_bytes()
        probe = self._parse(data)
        if "id" in probe.missing_columns or any(i.kind in {"missing_header", "unrecognized_header"} for i in probe.issues):
            raise StorageError(f"'{Path(source).name}' is not a valid {self.spec.name} backup (no id column).")
        return data

    def restore_from(self, source: Path, stamp: str | None = None) -> None:
        """Replace the table with a backup file, after backing up the current file
        (``stamp`` groups the pre-restore backups of a multi-table restore)."""
        data = self.check_restorable(source)
        with self.locked():
            self._backup("pre-restore", stamp)
            try:
                atomic_write_bytes(self.path, data)
            except OSError as exc:
                raise _write_error(self.spec.filename, exc) from exc
            finally:
                self._cache = None

    # ---------------------------------------------------------------- internals

    def _load(self) -> TableSnapshot:
        if not self.path.exists():
            self._write(self._to_csv(pd.DataFrame(columns=self.spec.columns)))
        stat = self.path.stat()
        key = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
        if self._cache is not None and self._cache[0] == key:
            return self._cache[1]
        snapshot = self._parse(self.path.read_bytes())
        self._cache = (key, snapshot)
        return snapshot

    def _parse(self, raw: bytes) -> TableSnapshot:
        issues: list[ReadIssue] = []
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp1252", errors="replace")
            issues.append(
                ReadIssue(
                    "encoding_fallback",
                    "File is not valid UTF-8; decoded as Windows-1252. It will be re-saved as UTF-8 "
                    "(the original is backed up first).",
                )
            )
        if "\x00" in text:
            text = text.replace("\x00", "")
            issues.append(ReadIssue("nul_bytes", "File contained NUL bytes; they were ignored."))

        columns = self.spec.columns
        reader = csv.reader(io.StringIO(text, newline=""))
        try:
            header = next(reader)
        except StopIteration:
            header = []
        except csv.Error as exc:
            header = []
            issues.append(ReadIssue("csv_error", f"Unreadable header: {exc}", line=1))

        if not any(cell.strip() for cell in header):
            issues.append(ReadIssue("missing_header", "File is empty; the header will be recreated.", line=1))
            return TableSnapshot(pd.DataFrame(columns=columns, dtype=str), [], issues, [], [])

        positions: dict[str, int] = {}
        for i, cell in enumerate(header):
            name = cell.strip() or f"unnamed_{i + 1}"
            if name in positions:
                issues.append(ReadIssue("duplicate_header", f"Duplicate column '{name}'; only the first is used.", line=1))
                continue
            positions[name] = i
        missing = [c for c in columns if c not in positions]
        extra = [name for name in positions if name not in columns]
        if len(missing) == len(columns):
            issues.append(
                ReadIssue(
                    "unrecognized_header",
                    "Header row matches no known column; the first line may be data, not a header.",
                    line=1,
                )
            )
        elif missing:
            issues.append(ReadIssue("missing_columns", f"Missing columns added as blank: {', '.join(missing)}.", line=1))
        all_columns = columns + extra

        rows: list[list[str]] = []
        lines: list[int] = []
        while True:
            start_line = reader.line_num + 1
            try:
                record = next(reader)
            except StopIteration:
                break
            except csv.Error as exc:
                issues.append(ReadIssue("csv_error", f"Unreadable row skipped: {exc}", line=start_line))
                continue
            if not any(cell.strip() for cell in record):
                continue
            if len(record) > len(header):
                issues.append(
                    ReadIssue(
                        "malformed_row",
                        f"Row has {len(record)} fields but the header has {len(header)}; row skipped.",
                        line=start_line,
                        raw=_join(record),
                    )
                )
                continue
            if len(record) < len(header):
                issues.append(
                    ReadIssue(
                        "short_row",
                        f"Row has {len(record)} of {len(header)} fields; missing cells treated as blank.",
                        line=start_line,
                    )
                )
                record = record + [""] * (len(header) - len(record))
            rows.append([record[positions[c]] if c in positions else "" for c in all_columns])
            lines.append(start_line)

        frame = pd.DataFrame(rows, columns=all_columns, dtype=str)
        frame["id"] = frame["id"].str.strip()
        issues.extend(_id_issues(frame, lines))
        return TableSnapshot(frame, lines, issues, extra, missing)

    def _parsed(self, snapshot: TableSnapshot) -> TableView:
        """Validate rows into models. Rows whose cells are unchanged since the previous
        parse reuse their model, so a write only costs validation of the rows it touched."""
        if snapshot.parsed is None:
            models: list[CSVModel] = []
            errors: list[dict[str, Any]] = []
            positions: list[int] = []
            memo: dict[tuple[str, ...], CSVModel] = {}
            columns = self.spec.columns
            keys = snapshot.frame[columns].itertuples(index=False, name=None)
            for position, (key, line) in enumerate(zip(keys, snapshot.line_numbers)):
                model = self._memo.get(key)
                if model is None:
                    row = dict(zip(columns, key))
                    try:
                        model = self.spec.model.model_validate(row)
                    except ValidationError as exc:
                        errors.append({"id": row.get("id", ""), "line": line, "errors": _format_errors(exc)})
                        continue
                memo[key] = model
                models.append(model)
                positions.append(position)
            self._memo = memo  # only rows present now; nothing accumulates
            frame = snapshot.frame.iloc[positions].reset_index(drop=True)
            snapshot.parsed = TableView(frame, models, errors)
        return snapshot.parsed

    def _prepare_changes(self, changes: dict[str, Any], record_id: str | None) -> dict[str, Any]:
        changes = dict(changes)
        if "id" in changes:
            if record_id is None or str(changes["id"]).strip() != record_id:
                raise RecordValidationError(
                    "Record ids cannot be changed.",
                    [{"index": None, "field": "id", "message": "Record ids cannot be changed."}],
                )
            changes.pop("id")
        if "updated_at" in self.spec.columns:
            changes.setdefault("updated_at", now())
        return changes

    def _validate(self, data: BaseModel | dict[str, Any], index: int | None = None) -> CSVModel:
        payload = data.model_dump() if isinstance(data, BaseModel) else dict(data)
        try:
            model = self.spec.model.model_validate(payload)
        except ValidationError as exc:
            raise RecordValidationError(
                f"Invalid {self.spec.name} record.", _format_errors(exc, index)
            ) from exc
        if model.id and not _ID_RE.match(model.id):
            raise RecordValidationError(
                f"Invalid {self.spec.name} record.",
                [{"index": index, "field": "id", "message": "Ids may only contain letters, digits, '.', '_' and '-'."}],
            )
        return model

    def _validate_many(self, items: Iterable[BaseModel | dict[str, Any]]) -> list[CSVModel]:
        models: list[CSVModel] = []
        errors: list[dict[str, Any]] = []
        for index, item in enumerate(items):
            try:
                models.append(self._validate(item, index))
            except RecordValidationError as exc:
                errors.extend(exc.errors)
        if errors:
            bad = len({e["index"] for e in errors})
            raise RecordValidationError(f"{bad} invalid {self.spec.name} record(s); nothing was saved.", errors)
        return models

    def _assign_ids(self, models: list[CSVModel], existing: set[str]) -> None:
        taken = {i for i in existing if i}
        for model in models:
            if model.id:
                if model.id in taken:
                    raise DuplicateIdError(f"{self.spec.name} id '{model.id}' already exists.")
                taken.add(model.id)
        pattern = re.compile(rf"^{re.escape(self.spec.id_prefix)}-(\d+)$")
        next_number = max((int(m.group(1)) for i in taken if (m := pattern.match(i))), default=0) + 1
        for model in models:
            if not model.id:
                model.id = f"{self.spec.id_prefix}-{next_number:0{self.spec.id_width}d}"
                taken.add(model.id)
                next_number += 1

    def _index_of(self, frame: pd.DataFrame, record_id: str) -> Any:
        matches = frame.index[frame["id"] == record_id]
        if len(matches) == 0:
            raise RecordNotFoundError(f"No {self.spec.name} record with id '{record_id}'.")
        return matches[0]

    def _frame_from(self, models: list[CSVModel], columns: Iterable[str]) -> pd.DataFrame:
        frame = pd.DataFrame([m.to_row() for m in models], columns=self.spec.columns)
        return frame.reindex(columns=list(columns), fill_value="")

    def _commit(self, frame: pd.DataFrame, snapshot: TableSnapshot, backup_reason: str | None = None) -> None:
        if snapshot.needs_repair:
            self._backup("pre-repair")
        if backup_reason:
            self._backup(backup_reason)
        self._write(self._to_csv(frame))

    def _backup(self, reason: str, stamp: str | None = None) -> BackupInfo | None:
        try:
            return self.backups.create_backup(self.path, table=self.spec.name, reason=reason, stamp=stamp)
        except OSError as exc:
            raise StorageError(f"Could not back up '{self.spec.filename}': {exc}") from exc

    def _write(self, text: str) -> None:
        try:
            atomic_write_text(self.path, text)
        except OSError as exc:
            raise _write_error(self.spec.filename, exc) from exc
        finally:
            self._cache = None

    @staticmethod
    def _to_csv(frame: pd.DataFrame) -> str:
        buffer = io.StringIO()
        writer = csv.writer(buffer, lineterminator="\n")
        writer.writerow(list(frame.columns))
        writer.writerows(frame.fillna("").astype(str).itertuples(index=False, name=None))
        return buffer.getvalue()


class Storage:
    """All IWIT tables plus the shared backup store."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.backups = BackupService(settings.backups_dir, retention=settings.backup_retention)
        self.stores: dict[str, CSVStore] = {
            spec.name: CSVStore(
                spec,
                data_dir=settings.data_dir,
                backups=self.backups,
                locks_dir=settings.locks_dir,
                lock_timeout=settings.lock_timeout_seconds,
            )
            for spec in ALL_TABLES
        }

    @property
    def candidates(self) -> CSVStore:
        return self.stores["candidates"]

    @property
    def submissions(self) -> CSVStore:
        return self.stores["submissions"]

    @property
    def team_members(self) -> CSVStore:
        return self.stores["team_members"]

    @property
    def evidence(self) -> CSVStore:
        return self.stores["evidence"]

    @property
    def research_sources(self) -> CSVStore:
        return self.stores["research_sources"]

    @property
    def activity_logs(self) -> CSVStore:
        return self.stores["activity_logs"]

    def initialize(self) -> None:
        """Create the data directory layout and any missing table files."""
        for folder in (self.settings.data_dir, self.settings.backups_dir, self.settings.locks_dir):
            folder.mkdir(parents=True, exist_ok=True)
        for store in self.stores.values():
            store.ensure_file()

    def backup_all(self, reason: str = "manual") -> list[BackupInfo]:
        """Back up every table under one shared snapshot id (restorable as a set)."""
        stamp = self.backups.new_stamp()
        return [info for store in self.stores.values() if (info := store.backup(reason, stamp)) is not None]

    def restore(self, backup_id: str) -> None:
        path = self.backups.path_for(backup_id)
        table = backup_id.replace("\\", "/").split("/", 1)[0]
        store = self.stores.get(table)
        if store is None:
            raise BackupNotFoundError(f"Backup '{backup_id}' does not belong to a known table.")
        store.restore_from(path)

    # The audit trail is append-only: a snapshot restore rolls back data, not history.
    _NEVER_REWOUND = frozenset({"activity_logs"})

    def restore_snapshot(self, snapshot: str) -> list[BackupInfo]:
        """Restore every data table backed up in one snapshot (the activity log is kept).
        Each table's current file is backed up first; all backup files are validated
        before anything is replaced."""
        members = [
            b
            for b in self.backups.list_backups()
            if b.snapshot == snapshot and b.table in self.stores and b.table not in self._NEVER_REWOUND
        ]
        if not members:
            raise BackupNotFoundError(f"No backups belong to snapshot '{snapshot}'.")
        for info in members:  # validate all before touching any table
            self.stores[info.table].check_restorable(self.backups.path_for(info.id))
        undo_stamp = self.backups.new_stamp()  # the pre-restore backups form one undo snapshot
        for info in members:
            self.stores[info.table].restore_from(self.backups.path_for(info.id), undo_stamp)
        return members


# ------------------------------------------------------------------- helpers

def _concat(base: pd.DataFrame, extra: pd.DataFrame) -> pd.DataFrame:
    if base.empty:
        return extra.reset_index(drop=True)
    return pd.concat([base, extra], ignore_index=True)


def _join(record: list[str]) -> str:
    buffer = io.StringIO()
    csv.writer(buffer, lineterminator="").writerow(record)
    return buffer.getvalue()


def _id_issues(frame: pd.DataFrame, lines: list[int]) -> list[ReadIssue]:
    issues: list[ReadIssue] = []
    ids = frame["id"]
    for position in [i for i, value in enumerate(ids) if value == ""]:
        issues.append(ReadIssue("missing_id", "Row has no id.", line=lines[position]))
    duplicated = ids[(ids != "") & ids.duplicated(keep=False)]
    for value in dict.fromkeys(duplicated):
        positions = [i for i, v in enumerate(ids) if v == value]
        line_list = ", ".join(str(lines[i]) for i in positions)
        issues.append(
            ReadIssue("duplicate_id", f"Id '{value}' appears {len(positions)} times (lines {line_list}).", line=lines[positions[0]])
        )
    return issues


def _format_errors(exc: ValidationError, index: int | None = None) -> list[dict[str, Any]]:
    return [
        {
            "index": index,
            "field": ".".join(str(part) for part in err["loc"]) or "__root__",
            "message": err["msg"].removeprefix("Value error, "),
        }
        for err in exc.errors()
    ]


def _write_error(filename: str, exc: OSError) -> StorageError:
    if isinstance(exc, PermissionError):
        return StorageError(
            f"Could not save '{filename}': the file is open in another program. Close it (e.g. in Excel) and retry."
        )
    return StorageError(f"Could not save '{filename}': {exc}")
