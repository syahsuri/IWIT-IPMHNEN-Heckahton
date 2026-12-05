import csv
import io
from pathlib import Path

import pytest

from app.config import Settings
from app.services.csv_storage import CSVStore, Storage


@pytest.fixture(autouse=True)
def _default_timezone(monkeypatch):
    monkeypatch.delenv("IWIT_TIMEZONE", raising=False)
    # Never read the developer's backend/.env (it may hold a real AI key) and
    # never reach a real AI service from tests.
    monkeypatch.setenv("IWIT_IGNORE_ENV_FILE", "1")
    for name in ("IWIT_AI_API_KEY", "IWIT_AI_BASE_URL", "IWIT_AI_MODEL", "IWIT_AI_RPM"):
        monkeypatch.delenv(name, raising=False)
    # The AI rate limiter is process-wide: start every test with an empty window.
    from app.services import ai_service

    ai_service.limiter.reset()
    monkeypatch.setattr(ai_service, "sleep", lambda seconds: None)  # 429 back-off is instant in tests


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data", backup_retention=50, lock_timeout_seconds=2.0)


@pytest.fixture
def storage(settings: Settings) -> Storage:
    store = Storage(settings)
    store.initialize()
    return store


@pytest.fixture
def client(tmp_path: Path, monkeypatch):
    """API client backed by an isolated data directory."""
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.dependencies import get_storage

    monkeypatch.setenv("IWIT_DATA_DIR", str(tmp_path / "api-data"))
    get_settings.cache_clear()
    get_storage.cache_clear()
    from app.main import app

    with TestClient(app) as test_client:
        yield test_client
    get_settings.cache_clear()
    get_storage.cache_clear()


def create_candidate(client, url: str = "tokobudi.id", allow_duplicate: bool = False, **fields) -> dict:
    query = "?allow_duplicate=true" if allow_duplicate else ""
    response = client.post(f"/api/candidates{query}", json={"original_url": url, **fields})
    assert response.status_code == 201, response.text
    return response.json()


def create_submission(
    client,
    url: str = "tokobudi.id",
    submitted_by: str = "Ani",
    submitted_at: str = "2026-11-30T10:00:00+07:00",
    allow_duplicate: bool = False,
    **fields,
) -> dict:
    query = "?allow_duplicate=true" if allow_duplicate else ""
    response = client.post(
        f"/api/submissions{query}",
        json={"submitted_url": url, "submitted_by": submitted_by, "submitted_at": submitted_at, **fields},
    )
    assert response.status_code == 201, response.text
    return response.json()


def set_status(client, submission_id: str, status: str, **fields) -> dict:
    response = client.patch(f"/api/submissions/{submission_id}/status", json={"official_status": status, **fields})
    assert response.status_code == 200, response.text
    return response.json()


def write_rows(store: CSVStore, rows: list[dict], header: list[str] | None = None) -> None:
    """Write raw rows straight to a table file, bypassing validation."""
    columns = header or store.spec.columns
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, restval="", lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    store.path.write_text(buffer.getvalue(), encoding="utf-8")
