import time

import pytest

from app.services.backup_service import BackupService
from app.services.errors import BackupNotFoundError, StorageError


@pytest.fixture
def service(tmp_path):
    return BackupService(tmp_path / "backups", retention=3)


@pytest.fixture
def source(tmp_path):
    path = tmp_path / "notes.csv"
    path.write_bytes(b"id,title\nNTE-000001,a\n")
    return path


def test_create_backup_copies_bytes(service, source):
    info = service.create_backup(source, table="notes", reason="Manual Save!")
    assert info.table == "notes"
    assert info.reason == "manual-save"
    assert info.size == source.stat().st_size
    assert service.path_for(info.id).read_bytes() == source.read_bytes()


def test_backup_of_missing_file_returns_none(service, tmp_path):
    assert service.create_backup(tmp_path / "nope.csv", table="notes", reason="x") is None


def test_backups_listed_newest_first(service, source):
    ids = []
    for i in range(3):
        source.write_bytes(f"id\n{i}\n".encode())
        ids.append(service.create_backup(source, table="notes", reason=f"r{i}").id)
        time.sleep(0.002)
    assert [b.id for b in service.list_backups("notes")] == list(reversed(ids))


def test_retention_prunes_oldest(service, source):
    created = [service.create_backup(source, table="notes", reason=f"r{i}").id for i in range(5)]
    remaining = [b.id for b in service.list_backups("notes")]
    assert remaining == list(reversed(created[-3:]))


def test_list_backups_across_tables(service, source):
    service.create_backup(source, table="notes", reason="a")
    service.create_backup(source, table="other", reason="b")
    assert {b.table for b in service.list_backups()} == {"notes", "other"}


@pytest.mark.parametrize(
    "bad_id", ["", "../notes.csv", "notes/../../notes.csv", "notes/missing.csv", "C:/Windows/win.ini", "notes"]
)
def test_path_for_rejects_unknown_or_escaping_ids(service, source, bad_id):
    service.create_backup(source, table="notes", reason="a")
    with pytest.raises(BackupNotFoundError):
        service.path_for(bad_id)


def test_backup_not_found_is_storage_error():
    assert issubclass(BackupNotFoundError, StorageError)


# --- restore through the storage facade ----------------------------------

def test_restore_replaces_table_and_backs_up_current_state(storage):
    storage.candidates.create({"original_url": "satu.id"})
    backup = next(b for b in storage.backup_all("manual") if b.table == "candidates")
    storage.candidates.create({"original_url": "dua.id"})

    storage.restore(backup.id)

    assert [c.normalized_url for c in storage.candidates.all()] == ["satu.id"]
    pre_restore = next(
        b for b in storage.backups.list_backups("candidates") if b.reason == "pre-restore"
    )
    assert "dua.id" in storage.backups.path_for(pre_restore.id).read_text(encoding="utf-8")


def test_restore_rejects_file_without_id_column(storage):
    storage.candidates.create({"original_url": "satu.id"})
    bogus_dir = storage.backups.root / "candidates"
    bogus_dir.mkdir(parents=True, exist_ok=True)
    (bogus_dir / "20260101T000000000000Z__bogus.csv").write_text("foo,bar\n1,2\n", encoding="utf-8")
    with pytest.raises(StorageError):
        storage.restore("candidates/20260101T000000000000Z__bogus.csv")
    assert [c.normalized_url for c in storage.candidates.all()] == ["satu.id"]


def test_restore_unknown_table_rejected(storage):
    with pytest.raises(BackupNotFoundError):
        storage.restore("unknown/20260101T000000000000Z__x.csv")
