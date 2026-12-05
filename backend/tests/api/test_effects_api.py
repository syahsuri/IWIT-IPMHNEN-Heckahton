"""T2.2: effect verification - passive re-checks against the submission baseline (ACT_NXDOMAIN / ACT_BLOCK)."""

from __future__ import annotations

import socket
from datetime import datetime
from zoneinfo import ZoneInfo

import httpx
import pytest

from app.services import abuse_service, effect_service, signals_service as sig, site_check_service as sc
from tests.api.test_dossier_api import ready_case  # noqa: F401 - fixture reuse

WIB = ZoneInfo("Asia/Jakarta")
BLOCK_PAGE = "<html><head><title>Internet Positif</title></head><body><p>Situs ini diblokir. Internet Positif.</p></body></html>"


@pytest.fixture(autouse=True)
def report_clock(monkeypatch):
    monkeypatch.setattr(abuse_service, "now", lambda: datetime(2026, 12, 7, 12, 0, tzinfo=WIB))


def _site(monkeypatch, status: int = 200, text: str = "<p>slot gacor</p>", resolves: bool = True, server: str = "nginx") -> None:
    if resolves:
        monkeypatch.setattr(sc, "_resolve", lambda host: ["93.184.216.34"])
    else:
        def fail(host):
            raise socket.gaierror("Name or service not known")
        monkeypatch.setattr(sc, "_resolve", fail)
    monkeypatch.setattr(sc, "http_client", lambda s: httpx.Client(transport=httpx.MockTransport(
        lambda r: httpx.Response(status, headers={"content-type": "text/html", "server": server}, text=text)), follow_redirects=False))


def _dns(monkeypatch, nxdomain: bool = False) -> None:
    body = {"Status": 3} if nxdomain else {"Status": 0, "Answer": [{"data": "93.184.216.34"}]}
    monkeypatch.setattr(sig, "doh_client", lambda s: httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body))))


def _at(monkeypatch, stamp: str) -> None:
    monkeypatch.setattr(sc, "now", lambda: datetime.fromisoformat(stamp))


def _submit_and_report(client, case_id: str, sent_at: str = "2026-12-05T02:00:00+07:00") -> None:
    version = client.post(f"/api/cases/{case_id}/dossier").json()["id"]
    logged = client.post("/api/submission-log", json={"case_id": case_id, "dossier_version_id": version, "submitted_at": "2026-12-05T01:00:00+07:00"})
    assert logged.status_code in (200, 201), logged.text
    sent = client.post(f"/api/cases/{case_id}/abuse", json={"kind": "cdn", "provider": "Cloudflare", "channel": "form", "sent_at": sent_at})
    assert sent.status_code == 201, sent.text


def _recheck(client, case_id: str, **body) -> dict:
    response = client.post(f"/api/cases/{case_id}/effects/recheck", json=body)
    assert response.status_code == 200, response.text
    return response.json()


def test_no_effect_without_submission_or_action(client, ready_case, monkeypatch):  # noqa: F811
    _site(monkeypatch, resolves=False)
    _dns(monkeypatch, nxdomain=True)
    _at(monkeypatch, "2026-12-06T10:00:00+07:00")
    result = _recheck(client, ready_case["id"])
    assert result["checks"][0]["outcome"] == "nxdomain" and result["effects"] == {}
    assert any("No submission recorded" in m for m in result["missing"])
    assert any("No abuse report" in m for m in result["missing"])


def test_nxdomain_after_action_is_suggested_and_keeps_the_active_proof(client, ready_case, monkeypatch):  # noqa: F811
    _submit_and_report(client, ready_case["id"])
    _site(monkeypatch, resolves=False)
    _dns(monkeypatch, nxdomain=True)
    _at(monkeypatch, "2026-12-06T10:00:00+07:00")
    result = _recheck(client, ready_case["id"])
    assert result["baseline"]["site_status"] == "Live" and result["first_action_at"].startswith("2026-12-05T02:00")
    assert "NXDOMAIN" in result["effects"]["ACT_NXDOMAIN"] and result["missing"] == []
    score = client.get(f"/api/cases/{ready_case['id']}/score").json()
    assert "ACT_NXDOMAIN" in score["evidence"]
    # the candidate's own snapshot (the dossier's "active" proof) is not replaced by the re-check
    case = client.get(f"/api/cases/{ready_case['id']}").json()
    seed = next(m for m in case["members"] if m["role"] == "seed")
    intel = client.get(f"/api/candidates/{seed['candidate_id']}/intel").json()
    assert intel["site"]["status"] == "Live"


def test_dossier_shows_the_before_after_table(client, ready_case, monkeypatch):  # noqa: F811
    import io

    from pypdf import PdfReader

    _submit_and_report(client, ready_case["id"])
    _site(monkeypatch, resolves=False)
    _dns(monkeypatch, nxdomain=True)
    _at(monkeypatch, "2026-12-06T10:00:00+07:00")
    _recheck(client, ready_case["id"])
    version = client.post(f"/api/cases/{ready_case['id']}/dossier").json()["id"]
    pdf = client.get(f"/api/cases/{ready_case['id']}/dossiers/{version}/pdf").content
    text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(pdf)).pages)
    assert "Verifikasi efek" in text and "baseline saat submit" in text and "nxdomain" in text


def test_server_errors_must_be_permanent(client, ready_case, monkeypatch):  # noqa: F811
    _submit_and_report(client, ready_case["id"])
    _site(monkeypatch, status=521, server="cloudflare")
    _dns(monkeypatch)
    _at(monkeypatch, "2026-12-05T10:00:00+07:00")
    once = _recheck(client, ready_case["id"])
    assert once["checks"][-1]["outcome"] == "server_error" and "ACT_NXDOMAIN" not in once["effects"]
    assert any("5xx once" in m for m in once["missing"])
    _at(monkeypatch, "2026-12-05T20:00:00+07:00")
    short = _recheck(client, ready_case["id"])
    assert any("less than 24 h" in m for m in short["missing"])
    _at(monkeypatch, "2026-12-06T11:00:00+07:00")
    permanent = _recheck(client, ready_case["id"])
    assert "HTTP 5xx on 3 checks" in permanent["effects"]["ACT_NXDOMAIN"]
    _site(monkeypatch)  # the site comes back: the run of errors is broken
    _at(monkeypatch, "2026-12-06T12:00:00+07:00")
    back = _recheck(client, ready_case["id"])
    assert back["checks"][-1]["outcome"] == "active" and back["effects"] == {}


def test_block_page_counts_only_from_an_indonesian_connection(client, ready_case, monkeypatch):  # noqa: F811
    _submit_and_report(client, ready_case["id"])
    _site(monkeypatch, text=BLOCK_PAGE)
    _dns(monkeypatch)
    _at(monkeypatch, "2026-12-06T09:00:00+07:00")
    unconfirmed = _recheck(client, ready_case["id"])
    assert unconfirmed["checks"][-1]["outcome"] == "blocked" and "ACT_BLOCK" not in unconfirmed["effects"]
    assert any("Indonesian connection" in m for m in unconfirmed["missing"])
    confirmed = _recheck(client, ready_case["id"], indonesian_network=True, remark="IndiHome, Jakarta")
    assert "block page" in confirmed["effects"]["ACT_BLOCK"] and confirmed["checks"][-1]["remark"] == "IndiHome, Jakarta"


def test_checks_before_the_first_report_do_not_count(client, ready_case, monkeypatch):  # noqa: F811
    _submit_and_report(client, ready_case["id"], sent_at="2026-12-06T12:00:00+07:00")
    _site(monkeypatch, resolves=False)
    _dns(monkeypatch, nxdomain=True)
    _at(monkeypatch, "2026-12-06T10:00:00+07:00")
    result = _recheck(client, ready_case["id"])
    assert result["effects"] == {} and any("after the first abuse report" in m for m in result["missing"])


def test_recheck_submitted_only_touches_submitted_cases(client, ready_case, monkeypatch):  # noqa: F811
    _site(monkeypatch)
    _dns(monkeypatch)
    assert client.post("/api/effects/recheck-submitted", json={}).json()["checked"] == 0
    _submit_and_report(client, ready_case["id"])
    result = client.post("/api/effects/recheck-submitted", json={"remark": "pagi"}).json()
    assert result["checked"] == 1 and result["checks"][0]["case_id"] == ready_case["id"]
    assert client.get(f"/api/cases/{ready_case['id']}/effects").json()["checks"][0]["remark"] == "pagi"


@pytest.mark.parametrize(("dns", "site", "http", "expected"), [
    ("NXDOMAIN", "Down", None, "nxdomain"),
    ("ok", "Blocked", 200, "blocked"),
    ("ok", "Down", 502, "server_error"),
    ("ok", "Protected", 503, "active"),  # a Cloudflare challenge is not an outage
    ("ok", "Down", None, "unreachable"),
    ("ok", "Parked", 200, "parked"),
    ("ok", "Error", 404, "error"),
])
def test_outcome_classification(dns, site, http, expected):
    assert effect_service.outcome(dns, site, http) == expected
