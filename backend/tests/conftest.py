import csv
import io
from pathlib import Path

import pytest

from app.config import Settings
from app.services.csv_storage import CSVStore, Storage


@pytest.fixture(autouse=True)
def _default_timezone(monkeypatch):
    monkeypatch.delenv("IWIT_TIMEZONE", raising=False)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", backup_retention=50, lock_timeout_seconds=2.0)


@pytest.fixture
def storage(settings: Settings) -> Storage:
    store = Storage(settings)
    store.initialize()
    return store


def write_rows(store: CSVStore, rows: list[dict], header: list[str] | None = None) -> None:
    """Write raw rows straight to a table file, bypassing validation."""
    columns = header or store.spec.columns
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    store.path.write_text(buffer.getvalue(), encoding="utf-8")
