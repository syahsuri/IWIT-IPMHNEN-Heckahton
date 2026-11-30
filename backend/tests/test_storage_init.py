from fastapi.testclient import TestClient

from app.config import get_settings
from app.dependencies import get_storage
from app.services.csv_storage import Storage

EXPECTED_FILES = {
    "candidates.csv",
    "submissions.csv",
    "team_members.csv",
    "evidence.csv",
    "research_sources.csv",
    "activity_logs.csv",
}


def test_initialize_creates_all_tables_with_headers(settings):
    storage = Storage(settings)
    storage.initialize()
    assert {p.name for p in settings.data_dir.glob("*.csv")} == EXPECTED_FILES
    assert settings.backups_dir.is_dir()
    for store in storage.stores.values():
        header = store.path.read_text(encoding="utf-8").splitlines()[0]
        assert header.split(",") == store.spec.columns


def test_initialize_is_idempotent(storage, settings):
    storage.candidates.create({"original_url": "tokobudi.id"})
    Storage(settings).initialize()
    assert len(storage.candidates.all()) == 1


def test_health_endpoint_initializes_storage(tmp_path, monkeypatch):
    monkeypatch.setenv("IWIT_DATA_DIR", str(tmp_path / "api-data"))
    get_settings.cache_clear()
    get_storage.cache_clear()
    try:
        from app.main import app

        with TestClient(app) as client:
            response = client.get("/api/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert set(body["tables"]) == {name.removesuffix(".csv") for name in EXPECTED_FILES}
        assert (tmp_path / "api-data" / "candidates.csv").exists()
    finally:
        get_settings.cache_clear()
        get_storage.cache_clear()
