"""T1.9 + T1.10: dossier PDF (text layer, real evidence pages, page x / N, <= 25 MB, archived) and claims.json."""

from __future__ import annotations

import io
import json
import os

import httpx
import pytest
from pypdf import PdfReader

from app.config import PROJECT_DIR
from app.services import claims_service, site_check_service as sc
from tests.conftest import create_candidate

PAGE = """<html><head><title>Slot Gacor</title>
<script>gtag('config','G-QQQ111');</script></head><body>
<p>Situs slot gacor maxwin, RTP live, deposit pulsa. Link alternatif:</p>
<a href="https://mirror-one.com/">1</a><a href="https://mirror-two.net/">2</a>
<table><tr><td>BCA</td><td>1234567890</td><td>a.n. Budi Santoso</td></tr></table>
<p>Licensed by PAGCOR. 18+</p></body></html>"""


def _png(width: int = 1200, height: int = 800, noise: bool = False, seed: int = 0) -> bytes:
    from PIL import Image

    if noise:
        img = Image.frombytes("RGB", (width, height), os.urandom(width * height * 3))
    else:
        img = Image.new("RGB", (width, height), (seed % 255, 120, 200))
    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def ready_case(client, monkeypatch):
    monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])
    monkeypatch.setattr(sc, "http_client", lambda s: httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(200, headers={"content-type": "text/html", "server": "cloudflare", "cf-ray": "1-SIN"}, text=PAGE)),
        follow_redirects=False))
    client.put("/api/cases/profile", json={"team": "Developer Dadakan", "contact": "ketua@example.org", "extra_tools": ["Firefox"]})
    candidate = create_candidate(client, "slot-gacor-x.com", category="Judi Online")
    client.post(f"/api/candidates/{candidate['id']}/site-check")
    client.post(f"/api/candidates/{candidate['id']}/signals", json={"favicon": False, "dns": False, "rdap": False, "certs": False})
    case = client.post(f"/api/cases/from-candidate/{candidate['id']}").json()
    client.post(f"/api/cases/{case['id']}/screenshots", data={"url_shown": "https://slot-gacor-x.com/", "taken_at": "2026-12-05T01:00:00+07:00"},
                files={"file": ("home.png", _png(), "image/png")})
    client.post(f"/api/cases/{case['id']}/screenshots", data={"url_shown": "https://slot-gacor-x.com/deposit", "caption": "halaman deposit",
                                                              "taken_at": "2026-12-05T01:02:00+07:00"},
                files={"file": ("deposit.png", _png(seed=7), "image/png")})
    claims = [
        {"item_code": "EVID_BASIC", "evidence_ref": "screenshot"},
        {"item_code": "EVID_KEYWORD", "evidence_ref": "body"},
        {"item_code": "LINK_ALT", "evidence_ref": "link alt"},
        {"item_code": "PAY_BANK", "evidence_ref": "deposit page", "quote": "<td>BCA</td><td>1234567890</td>",
         "raw_sha256": _sha(client, candidate["id"])},
        {"item_code": "LEGAL_CLAIM", "evidence_ref": "footer"},
        {"item_code": "ACT_TICKET", "ref_id": "CF-ABUSE-778812", "evidence_ref": "e-mail"},
    ]
    updated = client.patch(f"/api/cases/{case['id']}", json={
        "summary": "Situs slot gacor dengan rekening BCA dan halaman link alternatif.", "found_at": "2026-12-05T00:30:00+07:00",
        "claims": claims,
    })
    assert updated.status_code == 200, updated.text
    return updated.json()


def _sha(client, candidate_id: str) -> str:
    from app.dependencies import get_storage
    from app.services import intel_service

    return intel_service.load_intel(get_storage(), candidate_id)["site"].raw_sha256


def test_dossier_has_text_real_evidence_pages_and_page_numbers(client, ready_case):
    response = client.post(f"/api/cases/{ready_case['id']}/dossier")
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["validation"]["errors"] == [], result["validation"]
    pdf = client.get(f"/api/cases/{ready_case['id']}/dossiers/{result['id']}/pdf").content
    if os.environ.get("IWIT_DUMP_PDF"):  # manual visual check
        with open(os.environ["IWIT_DUMP_PDF"], "wb") as handle:
            handle.write(pdf)
    reader = PdfReader(io.BytesIO(pdf))
    pages = [page.extract_text() for page in reader.pages]
    assert len(pages) == result["pages"] and result["size"] == len(pdf) <= 25 * 1024 * 1024
    for number, text in enumerate(pages, start=1):
        assert f"Halaman {number} / {len(pages)}" in text  # never "/ ??" (L10)
    claims = result["claims"]
    for claim in claims["claims"]:
        page = claim["evidence_page"]
        assert 1 <= page <= len(pages)
        assert "Bukti untuk item:" in pages[page - 1] and claim["item_code"] in pages[page - 1], (claim, pages[page - 1][:300])
    everything = "\n".join(pages)
    for section in ("Sampul", "claims.json", "Bukti aktif", "Pembayaran", "Metode", "Pernyataan penutup"):
        assert section in everything
    assert not any(line.split(". ", 1)[-1].startswith("Akses lebih dalam") for line in everything.splitlines())
    assert not any(c["item_code"].startswith("DEEP_") for c in claims["claims"])
    assert "CF-ABUSE-778812" in everything and "G-QQQ111" in everything
    # the claims.json printed in the PDF is the same document that was archived
    archived = client.get(f"/api/cases/{ready_case['id']}/dossiers/{result['id']}/claims.json").json()
    assert archived == claims


def test_claims_json_shape_matches_the_official_example(client, ready_case):
    result = client.post(f"/api/cases/{ready_case['id']}/dossier").json()
    sample = json.loads((PROJECT_DIR / "docs/hackathon-303/source/contoh-claims.json").read_text(encoding="utf-8"))
    claims = result["claims"]
    assert list(claims) == [k for k in sample if k != "submission_id"]  # no submission id yet (Q7)
    assert claims["team"] == "Developer Dadakan" and claims["contact"] == "ketua@example.org"
    assert claims["seed_domain"] == "slot-gacor-x.com" and claims["found_at"] == "2026-12-05T00:30:00+07:00"
    assert claims["ai_used"] == ["deepseek/deepseek-v4.1-flash:uncensored via api.netra.sh"]
    assert "Firefox" in claims["tools_used"] and claims["tools_used"][0].startswith("IWIT ")
    ticket = next(c for c in claims["claims"] if c["item_code"] == "ACT_TICKET")
    assert ticket["ref_id"] == "CF-ABUSE-778812"
    with_id = client.post(f"/api/cases/{ready_case['id']}/dossier", params={"submission_id": "SUB-000777"}).json()
    assert list(with_id["claims"]) == list(sample)


def test_versions_are_archived_never_overwritten(client, ready_case):
    first = client.post(f"/api/cases/{ready_case['id']}/dossier").json()
    second = client.post(f"/api/cases/{ready_case['id']}/dossier").json()
    versions = client.get(f"/api/cases/{ready_case['id']}/dossiers").json()
    assert {v["id"] for v in versions} >= {first["id"], second["id"]}
    assert client.get(f"/api/cases/{ready_case['id']}/dossiers/..%2F..%2Fx/pdf").status_code == 404


def test_large_screenshots_stay_under_25_mb(client, ready_case):
    for i in range(3):
        response = client.post(
            f"/api/cases/{ready_case['id']}/screenshots",
            data={"domain": f"mirror-{i}.com", "url_shown": f"https://mirror-{i}.com/", "taken_at": "2026-12-05T01:05:00+07:00"},
            files={"file": (f"big{i}.png", _png(2400, 1600, noise=True), "image/png")},
        )
        assert response.status_code == 200, response.text
    result = client.post(f"/api/cases/{ready_case['id']}/dossier").json()
    assert result["size"] <= 25 * 1024 * 1024


def test_validator_catches_the_sample_mistakes():
    sample = json.loads((PROJECT_DIR / "docs/hackathon-303/source/contoh-claims.json").read_text(encoding="utf-8"))
    result = claims_service.validate(sample, page_count=8)
    errors = " | ".join(result["errors"])
    assert "DEEP_ENV is not supported" in errors
    assert "ACT_TICKET: evidence_page 9 but the dossier has 8 page(s)" in errors  # L1
    bad = {**sample, "seed_domain": "WWW.Contoh-Slot123.xyz/path", "claims": [{"item_code": "ACT_ADUAN", "evidence_page": 2},
                                                                             {"item_code": "MADE_UP", "evidence_page": 1}],
           "ai_used": ["chatgpt"], "contact": "nope"}
    errors = " | ".join(claims_service.validate(bad)["errors"])
    for expected in ("not normalized", "ACT_ADUAN needs ref_id", "Unknown item code 'MADE_UP'", "ai_used must name", "contact must be"):
        assert expected in errors
    from datetime import datetime, timezone

    late = claims_service.validate({**sample, "claims": [{"item_code": "EVID_BASIC", "evidence_page": 1}]},
                                   submitted_at=datetime(2026, 12, 7, tzinfo=timezone.utc))
    assert any("more than 24 hours" in e for e in late["errors"])


def test_validate_endpoint_accepts_text(client):
    response = client.post("/api/cases/validate-claims", json={"claims_json": "{not json"})
    assert response.json()["errors"][0].startswith("Not valid JSON")


def test_profile_contact_must_be_an_email(client):
    assert client.put("/api/cases/profile", json={"team": "T", "contact": "not-an-email"}).status_code == 422
    assert client.get("/api/cases/profile").json() == {"team": "", "contact": "", "extra_tools": []}
