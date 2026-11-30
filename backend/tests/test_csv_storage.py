import os
import threading

import pytest
from filelock import FileLock
from pydantic import Field, field_validator

import app.utils.atomic as atomic
from app.models.common import CSVModel, Timestamp, now
from app.services.backup_service import BackupService
from app.services.csv_storage import CSVStore, TableSpec
from app.services.errors import (
    DuplicateIdError,
    RecordNotFoundError,
    RecordValidationError,
    StorageBusyError,
    StorageError,
)


class Note(CSVModel):
    id: str = ""
    title: str = Field(min_length=1, max_length=200)
    body: str = ""
    score: int = 0
    created_at: Timestamp = Field(default_factory=now)


NOTES = TableSpec(name="notes", filename="notes.csv", model=Note, id_prefix="NTE")
HEADER = "id,title,body,score,created_at\n"
TS = "2026-11-30T10:00:00+07:00"


@pytest.fixture
def store(tmp_path):
    data_dir = tmp_path / "data"
    backups = BackupService(data_dir / "backups", retention=50)
    csv_store = CSVStore(NOTES, data_dir=data_dir, backups=backups, lock_timeout=0.5)
    csv_store.ensure_file()
    return csv_store


def file_text(store: CSVStore) -> str:
    return store.path.read_text(encoding="utf-8")


def backup_reasons(store: CSVStore) -> list[str]:
    return [b.reason for b in store.backups.list_backups("notes")]


# --- initialization -------------------------------------------------------

def test_ensure_file_creates_header_only_file(store):
    assert file_text(store) == HEADER


def test_ensure_file_does_not_overwrite_existing_data(store):
    store.create({"title": "keep me"})
    store.ensure_file()
    assert "keep me" in file_text(store)


# --- create / read --------------------------------------------------------

def test_create_assigns_sequential_ids(store):
    first = store.create({"title": "a"})
    second = store.create(Note(title="b"))
    assert (first.id, second.id) == ("NTE-000001", "NTE-000002")
    assert store.get("NTE-000002").title == "b"


def test_next_id_follows_highest_existing_id(store):
    store.path.write_text(HEADER + f"NTE-000007,x,,0,{TS}\nlegacy-id,y,,0,{TS}\n", encoding="utf-8")
    assert store.create({"title": "z"}).id == "NTE-000008"


def test_create_with_explicit_duplicate_id_is_rejected(store):
    store.create({"id": "NTE-000001", "title": "a"})
    before = file_text(store)
    with pytest.raises(DuplicateIdError):
        store.create({"id": "NTE-000001", "title": "b"})
    assert file_text(store) == before


def test_invalid_record_is_not_written(store):
    with pytest.raises(RecordValidationError) as exc_info:
        store.create({"title": ""})
    assert exc_info.value.errors[0]["field"] == "title"
    assert file_text(store) == HEADER


def test_get_missing_returns_none(store):
    assert store.get("NTE-999999") is None


def test_utf8_and_csv_special_characters_round_trip(store):
    body = 'Situs judi daring — ñ 日本\nline two, with "quotes"'
    note = store.create({"title": "unicode", "body": body})
    assert store.get(note.id).body == body
    assert "日本" in store.path.read_bytes().decode("utf-8")


def test_reads_file_written_with_bom(store):
    store.path.write_bytes(b"\xef\xbb\xbf" + (HEADER + f"NTE-000001,bom,,0,{TS}\n").encode("utf-8"))
    snapshot = store.snapshot()
    assert list(snapshot.frame["id"]) == ["NTE-000001"]
    assert snapshot.issues == []


def test_reads_non_utf8_file_with_fallback_and_reports_it(store):
    store.path.write_bytes((HEADER + f"NTE-000001,caf\xe9,,0,{TS}\n").encode("cp1252"))
    snapshot = store.snapshot()
    assert snapshot.frame.loc[0, "title"] == "café"
    assert any(issue.kind == "encoding_fallback" for issue in snapshot.issues)


# --- update / delete ------------------------------------------------------

def test_update_changes_fields_and_keeps_id(store):
    note = store.create({"title": "a", "score": 1})
    updated = store.update(note.id, {"score": 5})
    assert updated.id == note.id
    assert store.get(note.id).score == 5
    assert store.get(note.id).title == "a"


def test_update_unknown_id_raises(store):
    with pytest.raises(RecordNotFoundError):
        store.update("NTE-404404", {"title": "x"})


def test_update_cannot_change_id(store):
    note = store.create({"title": "a"})
    with pytest.raises(StorageError):
        store.update(note.id, {"id": "NTE-000099"})


def test_update_with_invalid_value_leaves_file_untouched(store):
    note = store.create({"title": "a"})
    before = file_text(store)
    with pytest.raises(RecordValidationError):
        store.update(note.id, {"score": "not-a-number"})
    assert file_text(store) == before


def test_delete_removes_row_and_creates_backup(store):
    keep = store.create({"title": "keep"})
    gone = store.create({"title": "gone"})
    removed = store.delete(gone.id)
    assert removed["title"] == "gone"
    assert store.get(gone.id) is None
    assert store.get(keep.id) is not None
    assert "delete" in backup_reasons(store)


def test_delete_unknown_id_raises(store):
    with pytest.raises(RecordNotFoundError):
        store.delete("NTE-404404")


# --- bulk -----------------------------------------------------------------

def test_bulk_create_is_all_or_nothing(store):
    with pytest.raises(RecordValidationError) as exc_info:
        store.bulk_create([{"title": "ok"}, {"title": ""}, {"title": "ok too"}])
    assert exc_info.value.errors[0]["index"] == 1
    assert file_text(store) == HEADER


def test_bulk_create_assigns_unique_ids_and_backs_up(store):
    store.create({"title": "existing"})
    created = store.bulk_create([{"title": "a"}, {"title": "b"}])
    assert [n.id for n in created] == ["NTE-000002", "NTE-000003"]
    assert "bulk-create" in backup_reasons(store)


def test_bulk_create_rejects_duplicate_ids_within_batch(store):
    with pytest.raises(DuplicateIdError):
        store.bulk_create([{"id": "NTE-000001", "title": "a"}, {"id": "NTE-000001", "title": "b"}])


def test_replace_all_backs_up_and_replaces(store):
    store.create({"title": "old"})
    store.replace_all([{"title": "new"}], reason="import-replace")
    titles = [n.title for n in store.all()]
    assert titles == ["new"]
    assert "import-replace" in backup_reasons(store)


# --- malformed data -------------------------------------------------------

def test_malformed_rows_are_skipped_and_reported(store):
    store.path.write_text(
        HEADER + f"NTE-000001,ok,,1,{TS}\nNTE-000002,bad,x,1,{TS},EXTRA\n", encoding="utf-8"
    )
    snapshot = store.snapshot()
    assert list(snapshot.frame["id"]) == ["NTE-000001"]
    issue = next(i for i in snapshot.issues if i.kind == "malformed_row")
    assert issue.line == 3
    assert "EXTRA" in issue.raw


def test_writing_over_malformed_file_backs_up_original_first(store):
    store.path.write_text(
        HEADER + f"NTE-000001,ok,,1,{TS}\nNTE-000002,bad,x,1,{TS},EXTRA\n", encoding="utf-8"
    )
    store.create({"title": "new"})
    repair = next(b for b in store.backups.list_backups("notes") if b.reason == "pre-repair")
    assert "EXTRA" in store.backups.path_for(repair.id).read_text(encoding="utf-8")


def test_short_rows_are_padded(store):
    store.path.write_text(HEADER + "NTE-000001,short\n", encoding="utf-8")
    snapshot = store.snapshot()
    assert snapshot.frame.loc[0, "body"] == ""
    assert any(i.kind == "short_row" for i in snapshot.issues)


def test_missing_columns_are_added(store):
    store.path.write_text("id,title\nNTE-000001,only two\n", encoding="utf-8")
    snapshot = store.snapshot()
    assert snapshot.frame.loc[0, "body"] == ""
    assert any(i.kind == "missing_columns" for i in snapshot.issues)


def test_unknown_columns_are_preserved_on_write(store):
    store.path.write_text(HEADER.strip() + ",legacy\n" + f"NTE-000001,a,,0,{TS},keep-me\n", encoding="utf-8")
    store.update("NTE-000001", {"title": "b"})
    text = file_text(store)
    assert text.splitlines()[0].endswith(",legacy")
    assert "keep-me" in text


def test_duplicate_ids_in_file_are_reported(store):
    store.path.write_text(HEADER + f"NTE-000001,a,,0,{TS}\nNTE-000001,b,,0,{TS}\n", encoding="utf-8")
    assert any(i.kind == "duplicate_id" for i in store.snapshot().issues)


def test_invalid_rows_are_reported_by_parse_all(store):
    store.path.write_text(HEADER + f"NTE-000001,a,,0,{TS}\nNTE-000002,b,,oops,{TS}\n", encoding="utf-8")
    models, errors = store.parse_all()
    assert [m.id for m in models] == ["NTE-000001"]
    assert errors[0]["id"] == "NTE-000002"
    assert errors[0]["line"] == 3


# --- validated views / multi-row operations --------------------------------

def test_view_returns_valid_rows_aligned_with_models(store):
    store.path.write_text(
        HEADER + f"NTE-000001,a,,0,{TS}\nNTE-000002,b,,oops,{TS}\nNTE-000003,c,,2,{TS}\n", encoding="utf-8"
    )
    view = store.view()
    assert list(view.frame["id"]) == ["NTE-000001", "NTE-000003"]
    assert [m.id for m in view.models] == ["NTE-000001", "NTE-000003"]
    assert list(view.frame.index) == [0, 1]
    assert view.invalid_count == 1


def test_view_models_are_cached_until_file_changes(store):
    store.create({"title": "a"})
    first, second = store.view(), store.view()
    assert first.models[0] is second.models[0]
    store.create({"title": "b"})
    assert [m.title for m in store.view().models] == ["a", "b"]


VALIDATED: list[str] = []


class CountedNote(CSVModel):
    id: str = ""
    title: str = Field(min_length=1)

    @field_validator("title")
    @classmethod
    def _count(cls, value: str) -> str:
        VALIDATED.append(value)
        return value


def test_reparse_after_a_write_only_validates_changed_rows(tmp_path):
    data_dir = tmp_path / "data"
    store = CSVStore(TableSpec("counted", "counted.csv", CountedNote, "CNT"), data_dir, BackupService(data_dir / "backups"))
    store.bulk_create([{"title": f"t{i}"} for i in range(50)])
    store.view()
    VALIDATED.clear()

    store.create({"title": "new"})
    store.view()
    # once when creating, once when the new row is parsed - the other 50 rows are reused
    assert VALIDATED == ["new", "new"]

    VALIDATED.clear()
    store.update("CNT-000003", {"title": "changed"})
    view = store.view()
    assert VALIDATED == ["changed", "changed"]
    assert next(m for m in view.models if m.id == "CNT-000003").title == "changed"


def test_reparse_revalidates_rows_edited_by_hand(tmp_path):
    data_dir = tmp_path / "data"
    store = CSVStore(TableSpec("counted", "counted.csv", CountedNote, "CNT"), data_dir, BackupService(data_dir / "backups"))
    store.bulk_create([{"title": "a"}, {"title": "b"}])
    store.view()
    store.path.write_text("id,title\nCNT-000001,a\nCNT-000002,\n", encoding="utf-8")
    stat = store.path.stat()
    os.utime(store.path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
    view = store.view()
    assert [m.id for m in view.models] == ["CNT-000001"]
    assert view.errors[0]["id"] == "CNT-000002"


def test_update_rows_applies_different_changes_in_one_write(store):
    a = store.create({"title": "a"})
    b = store.create({"title": "b"})
    updated = store.update_rows({a.id: {"score": 1}, b.id: {"title": "bb"}}, reason="repair")
    assert {(n.id, n.title, n.score) for n in updated} == {(a.id, "a", 1), (b.id, "bb", 0)}
    assert "repair" in backup_reasons(store)


WRITER = """
import sys
sys.path.insert(0, sys.argv[1])
from pathlib import Path
from app.services.backup_service import BackupService
from app.services.csv_storage import CSVStore
from tests.test_csv_storage import NOTES
data = Path(sys.argv[2])
store = CSVStore(NOTES, data_dir=data, backups=BackupService(data / "backups"), lock_timeout=30)
for i in range(int(sys.argv[3])):
    store.create({"title": f"{sys.argv[4]}-{i}"})
"""


def test_concurrent_writes_from_separate_processes(tmp_path):
    import subprocess
    import sys
    from pathlib import Path

    backend = str(Path(__file__).resolve().parent.parent)
    data_dir = tmp_path / "data"
    procs = [
        subprocess.Popen([sys.executable, "-c", WRITER, backend, str(data_dir), "15", name], cwd=backend)
        for name in ("p1", "p2", "p3")
    ]
    assert [p.wait(timeout=120) for p in procs] == [0, 0, 0]
    store = CSVStore(NOTES, data_dir=data_dir, backups=BackupService(data_dir / "backups"))
    notes = store.all()
    assert len(notes) == 45
    assert len({n.id for n in notes}) == 45
    assert store.snapshot().issues == []


def test_update_many_applies_to_all_ids_and_backs_up(store):
    a = store.create({"title": "a"})
    b = store.create({"title": "b"})
    updated = store.update_many([a.id, b.id], {"score": 3})
    assert [n.score for n in updated] == [3, 3]
    assert [n.score for n in store.all()] == [3, 3]
    assert "bulk-update" in backup_reasons(store)


def test_update_many_is_all_or_nothing(store):
    a = store.create({"title": "a"})
    before = file_text(store)
    with pytest.raises(RecordNotFoundError):
        store.update_many([a.id, "NTE-404404"], {"score": 3})
    with pytest.raises(RecordValidationError):
        store.update_many([a.id], {"score": "x"})
    assert file_text(store) == before


def test_delete_where_removes_matching_rows(store):
    store.bulk_create([{"title": "x"}, {"title": "x"}, {"title": "y"}])
    reasons_before = len(backup_reasons(store))
    assert store.delete_where("title", "x") == 2
    assert [n.title for n in store.all()] == ["y"]
    assert len(backup_reasons(store)) == reasons_before + 1
    assert store.delete_where("title", "nothing") == 0
    assert len(backup_reasons(store)) == reasons_before + 1


def test_replace_values_rewrites_exact_matches(store):
    store.bulk_create([{"title": "t", "body": "Ani"}, {"title": "t", "body": "Budi"}, {"title": "t", "body": "Ani"}])
    assert store.replace_values("body", "Ani", "Ana") == 2
    assert sorted(n.body for n in store.all()) == ["Ana", "Ana", "Budi"]
    assert store.replace_values("body", "Zed", "Zara") == 0


# --- caching / external edits ---------------------------------------------

def test_external_edits_are_picked_up(store):
    store.create({"title": "a"})
    store.snapshot()
    store.path.write_text(HEADER + f"NTE-000001,edited by hand,,0,{TS}\n", encoding="utf-8")
    stat = store.path.stat()
    os.utime(store.path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 2_000_000_000))
    assert store.get("NTE-000001").title == "edited by hand"


def test_snapshot_frame_is_a_copy(store):
    store.create({"title": "a"})
    snapshot = store.snapshot()
    snapshot.frame.loc[0, "title"] = "mutated"
    assert store.get("NTE-000001").title == "a"


# --- atomicity / locking --------------------------------------------------

def test_failed_replace_leaves_original_file_and_no_temp_files(store, monkeypatch):
    store.create({"title": "original"})
    before = file_text(store)

    def boom(src, dst):
        raise OSError("disk on fire")

    monkeypatch.setattr(atomic.os, "replace", boom)
    with pytest.raises(StorageError):
        store.create({"title": "lost"})
    monkeypatch.undo()
    assert file_text(store) == before
    assert [p.name for p in store.path.parent.glob("*.tmp")] == []


def test_replace_retries_when_file_is_temporarily_locked(store, monkeypatch):
    real_replace = os.replace
    calls = {"n": 0}

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("locked by Excel")
        return real_replace(src, dst)

    monkeypatch.setattr(atomic.os, "replace", flaky)
    monkeypatch.setattr(atomic, "RETRY_DELAY_SECONDS", 0.001)
    store.create({"title": "eventually"})
    assert calls["n"] == 3
    assert "eventually" in file_text(store)


def test_concurrent_creates_produce_unique_ids(store):
    errors = []

    def worker(i):
        try:
            store.create({"title": f"note {i}"})
        except Exception as exc:  # pragma: no cover - surfaced below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    ids = [n.id for n in store.all()]
    assert len(ids) == 20
    assert len(set(ids)) == 20


def test_write_times_out_when_another_process_holds_the_lock(store):
    holder_ready = threading.Event()
    release = threading.Event()

    def hold():
        with FileLock(str(store.lock_path)):
            holder_ready.set()
            release.wait(5)

    thread = threading.Thread(target=hold)
    thread.start()
    holder_ready.wait(5)
    try:
        with pytest.raises(StorageBusyError):
            store.create({"title": "blocked"})
    finally:
        release.set()
        thread.join()
    assert store.create({"title": "after"}).id == "NTE-000001"
