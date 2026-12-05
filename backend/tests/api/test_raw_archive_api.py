"""T1.4: raw responses are archived by sha256; quotes must be exact substrings of them."""

from __future__ import annotations

import hashlib

import httpx
import pytest

from app.config import Settings
from app.services import raw_archive, site_check_service as sc
from app.services.errors import BusinessRuleError, RecordNotFoundError

PAGE = (
    "<html><head><meta charset='utf-8'><title>SLOT GACOR</title></head>"
    "<body><h1>Daftar Slot Gacor Hari Ini</h1>\n<p>Deposit via DANA a.n. Budi  Santoso</p>"
    "<p>Min deposit Rp 10.000 &amp; bonus 100%</p></body></html>"
)


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(data_dir=tmp_path)


def _client(body: str = PAGE, content_type: str = "text/html; charset=utf-8"):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": content_type, "server": "cloudflare", "cf-ray": "8abc-SIN"}, text=body)

    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


@pytest.fixture(autouse=True)
def public_dns(monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])


def test_site_check_archives_the_exact_bytes_and_headers(settings):
    snap = sc.check_site("slotgacor.id", settings, _client())
    expected = hashlib.sha256(PAGE.encode("utf-8")).hexdigest()
    assert snap.raw_sha256 == expected
    assert (settings.raw_dir / f"{expected}.html").read_bytes() == PAGE.encode("utf-8")
    meta = raw_archive.meta(settings, expected)
    assert meta["size"] == len(PAGE.encode("utf-8")) and meta["charset"] == "utf-8"
    assert meta["first"]["url"] == "https://slotgacor.id" and meta["first"]["http_status"] == 200
    assert meta["first"]["headers"]["cf-ray"] == "8abc-SIN"

    sc.check_site("slotgacor.id", settings, _client())  # same content again: stored once, fetch appended
    assert len(list(settings.raw_dir.glob(f"{expected}.*"))) == 2  # body + meta
    assert len(raw_archive.meta(settings, expected)["fetches"]) == 2


def test_quote_must_be_an_exact_substring(settings):
    sha = sc.check_site("slotgacor.id", settings, _client()).raw_sha256
    ok = raw_archive.check_quote(settings, sha, "Deposit via DANA a.n. Budi  Santoso")
    assert ok.ok and ok.occurrences == 1 and ok.offset == PAGE.index("Deposit via DANA")
    assert "Daftar Slot Gacor" in ok.context
    # the raw HTML has "&amp;": the rendered "&" is not in the raw response
    assert not raw_archive.check_quote(settings, sha, "Rp 10.000 & bonus").ok
    assert raw_archive.check_quote(settings, sha, "Rp 10.000 &amp; bonus").ok
    case = raw_archive.check_quote(settings, sha, "daftar slot gacor hari ini")
    assert not case.ok and "upper/lower case" in case.message
    spacing = raw_archive.check_quote(settings, sha, "Budi Santoso")
    assert not spacing.ok and "spacing" in spacing.message
    assert not raw_archive.check_quote(settings, sha, "Situs resmi berlisensi PAGCOR").ok
    with pytest.raises(BusinessRuleError):
        raw_archive.check_quote(settings, sha, "   ")


def test_tampered_archive_is_detected(settings):
    sha = sc.check_site("slotgacor.id", settings, _client()).raw_sha256
    (settings.raw_dir / f"{sha}.html").write_text(PAGE.replace("Budi", "Andi"), encoding="utf-8")
    with pytest.raises(Exception, match="hash mismatch"):
        raw_archive.check_quote(settings, sha, "Andi")


def test_unknown_or_malformed_ids(settings):
    with pytest.raises(RecordNotFoundError):
        raw_archive.meta(settings, "../../backend/.env")
    with pytest.raises(RecordNotFoundError):
        raw_archive.meta(settings, "0" * 64)


def test_raw_api(client, monkeypatch):
    from app.dependencies import get_storage

    monkeypatch.setattr(sc, "http_client", lambda settings: _client())
    candidate = client.post("/api/candidates", json={"original_url": "slotgacor.id", "category": "Judi Online"}).json()
    client.post(f"/api/candidates/{candidate['id']}/site-check")
    from app.services import intel_service

    sha = intel_service.load_intel(get_storage(), candidate["id"])["site"].raw_sha256
    assert len(sha) == 64

    meta = client.get(f"/api/raw/{sha}").json()
    assert meta["sha256"] == sha and meta["fetches"][0]["final_url"] == "https://slotgacor.id"

    body = client.get(f"/api/raw/{sha}/body")
    assert body.status_code == 200 and body.headers["content-type"].startswith("text/plain")
    assert body.headers["x-content-type-options"] == "nosniff"
    assert body.content == PAGE.encode("utf-8")

    good = client.post(f"/api/raw/{sha}/quote", json={"quote": " Budi  Santoso</p>"}).json()
    assert good["ok"] is True  # leading space kept: not stripped
    bad = client.post(f"/api/raw/{sha}/quote", json={"quote": "Budi Santoso"}).json()
    assert bad["ok"] is False

    hits = client.get(f"/api/raw/{sha}/search", params={"q": "gacor"}).json()
    assert [h["match"] for h in hits] == ["GACOR", "Gacor"]
    assert client.get("/api/raw/" + "f" * 64).status_code == 404
