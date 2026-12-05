"""T2.1: abuse report helper - targets from passive data, drafts, a log that never invents tickets."""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from app.services import abuse_service
from tests.api.test_dossier_api import _png, ready_case  # noqa: F401 - fixture reuse

CLOCK = datetime(2026, 12, 6, 12, 0, tzinfo=ZoneInfo("Asia/Jakarta"))


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    """Report times are refused when in the future: pin the service clock after the test dates."""
    monkeypatch.setattr(abuse_service, "now", lambda: CLOCK)


def _report(client, case_id: str, **body):
    return client.post(f"/api/cases/{case_id}/abuse", json={"kind": "cdn", "provider": "Cloudflare", "channel": "form", **body})


def test_targets_come_from_the_case_data(client, ready_case):  # noqa: F811
    targets = client.get(f"/api/cases/{ready_case['id']}/abuse/targets").json()
    by_provider = {t["provider"]: t for t in targets}
    assert by_provider["Cloudflare"]["kind"] == "cdn" and by_provider["Cloudflare"]["recipient"] == "https://abuse.cloudflare.com/"
    assert by_provider["BCA"]["kind"] == "payment"
    assert by_provider["Komdigi"]["recipient"] == "https://aduankonten.id"
    assert "LiteSpeed" not in by_provider


def test_draft_is_text_only_and_uses_the_case(client, ready_case):  # noqa: F811
    en = client.post(f"/api/cases/{ready_case['id']}/abuse/draft", json={"kind": "cdn", "provider": "Cloudflare"}).json()
    assert en["language"] == "en" and "slot-gacor-x.com" in en["subject"]
    assert "Team Developer Dadakan" in en["body"] and "raw response sha256" in en["body"]
    assert "send it yourself" in en["reminder"]
    idn = client.post(f"/api/cases/{ready_case['id']}/abuse/draft", json={"kind": "komdigi", "provider": "Komdigi"}).json()
    assert idn["language"] == "id" and "judi online" in idn["subject"] and "nomor tiket/aduan" in idn["body"]


def test_ticket_requires_a_sent_report_and_is_locked(client, ready_case):  # noqa: F811
    report = _report(client, ready_case["id"]).json()
    assert report["status"] == "draft" and report["id"] == "ABR-0001"
    early = client.patch(f"/api/abuse/{report['id']}", json={"ticket_number": "CF-1"})
    assert early.status_code == 422 and early.json()["code"] == "not_sent"
    future = client.patch(f"/api/abuse/{report['id']}", json={"sent_at": "2026-12-06T15:00:00+07:00"})
    assert future.status_code == 422 and future.json()["code"] == "time_in_future"
    sent = client.patch(f"/api/abuse/{report['id']}", json={"sent_at": "2026-12-04T20:00:00+07:00"}).json()
    assert sent["status"] == "sent" and sent["warnings"]  # no ticket yet
    with_ticket = client.patch(f"/api/abuse/{report['id']}", json={"ticket_number": " CF-ABUSE-778812 "}).json()
    assert with_ticket["ticket_number"] == "CF-ABUSE-778812"
    assert [w for w in with_ticket["warnings"] if "screenshot" not in w] == []  # only the ticket-screenshot reminder is left
    assert client.patch(f"/api/abuse/{report['id']}", json={"ticket_number": "CF-OTHER"}).status_code == 409
    assert client.patch(f"/api/abuse/{report['id']}", json={"sent_at": "2026-12-04T21:00:00+07:00"}).status_code == 409
    assert client.patch(f"/api/abuse/{report['id']}", json={"status": "draft"}).status_code == 422
    assert client.patch(f"/api/abuse/{report['id']}", json={"body": "edited"}).json()["code"] == "already_sent"


def test_replies_and_evidence_for_the_score(client, ready_case):  # noqa: F811
    cf = _report(client, ready_case["id"], sent_at="2026-12-04T20:00:00+07:00").json()
    client.patch(f"/api/abuse/{cf['id']}", json={"ticket_number": "CF-ABUSE-778812"})
    before = client.post(f"/api/abuse/{cf['id']}/replies", json={"received_at": "2026-12-04T19:00:00+07:00", "summary": "x"})
    assert before.status_code == 422 and before.json()["code"] == "reply_before_send"
    acked = client.post(f"/api/abuse/{cf['id']}/replies",
                        json={"received_at": "2026-12-04T22:00:00+07:00", "summary": "Forwarded to the hosting provider."}).json()
    assert acked["status"] == "acknowledged" and acked["replies"][0]["official"] is True
    kd = _report(client, ready_case["id"], kind="komdigi", provider="Komdigi", channel="portal", sent_at="2026-12-04T20:10:00+07:00").json()
    client.patch(f"/api/abuse/{kd['id']}", json={"ticket_number": "ADU-2026-0099"})
    evidence = client.get(f"/api/cases/{ready_case['id']}/score").json()["evidence"]
    assert "CF-ABUSE-778812" in evidence["ACT_TICKET"] and "ADU-2026-0099" in evidence["ACT_ADUAN"]
    assert "Cloudflare" in evidence["ACT_ACK"] and "cdn" in evidence["ACT_MULTIRAIL"]


def test_presubmit_matches_tickets_to_the_log(client, ready_case):  # noqa: F811
    def x4(planned: str) -> dict:
        result = client.post(f"/api/cases/{ready_case['id']}/presubmit", json={"planned_submit_at": planned}).json()
        return {i["id"]: i for i in result["items"]}["X4"]

    assert x4("2026-12-05T01:30:00+07:00")["status"] == "warn"  # ticket claimed but not in the log
    report = _report(client, ready_case["id"], sent_at="2026-12-05T01:40:00+07:00").json()
    client.patch(f"/api/abuse/{report['id']}", json={"ticket_number": "CF-ABUSE-778812"})
    late = x4("2026-12-05T01:30:00+07:00")
    assert late["status"] == "fail" and "L2" in late["detail"]
    _shot(client, report["id"], _png(seed=51), taken_at="2026-12-05T01:45:00+07:00", url_shown="https://abuse.cloudflare.com/")
    assert x4("2026-12-05T02:00:00+07:00")["status"] == "pass"


def test_report_after_first_submission_is_flagged(client, ready_case):  # noqa: F811
    version = client.post(f"/api/cases/{ready_case['id']}/dossier").json()["id"]
    client.post("/api/submission-log", json={"case_id": ready_case["id"], "dossier_version_id": version,
                                             "submitted_at": "2026-12-05T01:00:00+07:00"})
    report = _report(client, ready_case["id"], sent_at="2026-12-05T02:00:00+07:00").json()
    assert any("evidence update" in w for w in report["warnings"])
    listed = client.get(f"/api/cases/{ready_case['id']}/abuse").json()
    assert listed["first_submission_at"].startswith("2026-12-05T01:00") and listed["reports"][0]["id"] == report["id"]


def test_sent_reports_appear_in_the_dossier(client, ready_case):  # noqa: F811
    import io

    from pypdf import PdfReader

    from app.dependencies import get_storage

    report = _report(client, ready_case["id"], sent_at="2026-12-04T20:00:00+07:00").json()
    client.patch(f"/api/abuse/{report['id']}", json={"ticket_number": "CF-ABUSE-778812"})
    _shot(client, report["id"], _png(seed=21), url_shown="https://abuse.cloudflare.com/ticket/CF-ABUSE-778812")
    version = client.post(f"/api/cases/{ready_case['id']}/dossier").json()["id"]
    path = get_storage().settings.data_dir / "dossiers" / ready_case["id"] / f"{version}.pdf"
    text = "\n".join(page.extract_text() for page in PdfReader(io.BytesIO(path.read_bytes())).pages)
    assert "Log laporan abuse" in text and "Cloudflare" in text
    assert f"Bukti laporan {report['id']}" in text and "abuse.cloudflare.com/ticket" in text


# ------------------------------------------------------------------ ticket screenshots + provider match (L3)

def _shot(client, report_id: str, content: bytes, taken_at: str = "2026-12-04T20:05:00+07:00", url_shown: str = ""):
    return client.post(f"/api/abuse/{report_id}/screenshots", data={"taken_at": taken_at, "url_shown": url_shown},
                       files={"file": ("ticket.png", content, "image/png")})


def test_ticket_screenshot_rules(client, ready_case):  # noqa: F811
    draft = _report(client, ready_case["id"]).json()
    refused = _shot(client, draft["id"], _png(seed=11))
    assert refused.status_code == 422 and refused.json()["code"] == "not_sent"

    sent = _report(client, ready_case["id"], sent_at="2026-12-04T20:00:00+07:00").json()
    client.patch(f"/api/abuse/{sent['id']}", json={"ticket_number": "CF-ABUSE-1"})
    no_time = client.post(f"/api/abuse/{sent['id']}/screenshots", files={"file": ("t.png", _png(seed=12), "image/png")})
    assert no_time.status_code == 422 and no_time.json()["code"] == "taken_at_required"
    early = _shot(client, sent["id"], _png(seed=12), taken_at="2026-12-04T19:00:00+07:00")
    assert early.status_code == 422 and early.json()["code"] == "shot_before_send"
    future = _shot(client, sent["id"], _png(seed=12), taken_at="2026-12-06T18:00:00+07:00")
    assert future.status_code == 422 and future.json()["code"] == "time_in_future"

    ok = _shot(client, sent["id"], _png(seed=12), url_shown="https://abuse.cloudflare.com/")
    assert ok.status_code == 201, ok.text
    body = ok.json()
    assert len(body["screenshots"]) == 1 and not any("screenshot" in w for w in body["warnings"])
    sha = body["screenshots"][0]["sha256"]
    image = client.get(f"/api/abuse/{sent['id']}/screenshots/{sha}")
    assert image.status_code == 200 and image.content == _png(seed=12)

    again = _shot(client, sent["id"], _png(seed=12))
    assert again.status_code == 409 and again.json()["code"] == "screenshot_reused"
    as_site = client.post(f"/api/cases/{ready_case['id']}/screenshots", data={"taken_at": "2026-12-05T01:00:00+07:00"},
                          files={"file": ("x.png", _png(seed=12), "image/png")})
    assert as_site.status_code == 409 and as_site.json()["code"] == "screenshot_reused"
    site_png = _png()  # the fixture's seed screenshot
    reused_site = _shot(client, sent["id"], site_png)
    assert reused_site.status_code == 409

    removed = client.delete(f"/api/abuse/{sent['id']}/screenshots/{sha}")
    assert removed.status_code == 200 and removed.json()["screenshots"] == []
    assert client.get(f"/api/abuse/{sent['id']}/screenshots/{sha}").status_code == 404


def test_screenshot_of_another_provider_is_flagged(client, ready_case):  # noqa: F811
    # The sample dossier's L3 error: a ticket attributed to one provider, screenshot from another.
    report = _report(client, ready_case["id"], sent_at="2026-12-04T20:00:00+07:00", recipient="https://abuse.cloudflare.com/").json()
    wrong = _shot(client, report["id"], _png(seed=31), url_shown="https://hpanel.hostinger.com/tickets/HS-2291-XYZ").json()
    assert any("hostinger.com" in w and "L3" in w for w in wrong["warnings"])
    mail = _shot(client, report["id"], _png(seed=32), url_shown="https://mail.google.com/mail/u/0/#inbox/abc").json()
    assert sum("L3" in w for w in mail["warnings"]) == 1  # the mail client is fine; only the hostinger shot is flagged


def test_registrar_report_must_match_rdap(client, ready_case):  # noqa: F811
    bad = _report(client, ready_case["id"], kind="registrar", provider="IDCloudHost", channel="email",
                  sent_at="2026-12-04T20:00:00+07:00").json()
    assert any("IDCloudHost" in w and "RDAP registrar" in w for w in bad["warnings"])
    cdn = _report(client, ready_case["id"], kind="cdn", provider="Cloudflare, Inc.", sent_at="2026-12-04T20:00:00+07:00").json()
    assert not any("L3" in w for w in cdn["warnings"])  # the response headers show Cloudflare
    akamai = _report(client, ready_case["id"], kind="cdn", provider="Akamai", sent_at="2026-12-04T20:00:00+07:00").json()
    assert any("CDN in the response headers" in w for w in akamai["warnings"])


def test_presubmit_uses_the_ticket_evidence(client, ready_case):  # noqa: F811
    def x4(planned: str) -> dict:
        result = client.post(f"/api/cases/{ready_case['id']}/presubmit", json={"planned_submit_at": planned}).json()
        return {i["id"]: i for i in result["items"]}["X4"]

    report = _report(client, ready_case["id"], sent_at="2026-12-05T01:10:00+07:00").json()
    client.patch(f"/api/abuse/{report['id']}", json={"ticket_number": "CF-ABUSE-778812"})
    no_shot = x4("2026-12-05T02:00:00+07:00")
    assert no_shot["status"] == "warn" and "screenshot tiket" in no_shot["detail"]
    _shot(client, report["id"], _png(seed=41), taken_at="2026-12-05T01:50:00+07:00", url_shown="https://hostinger.com/ticket")
    flagged = x4("2026-12-05T02:00:00+07:00")
    assert flagged["status"] == "warn" and "L3" in flagged["detail"]
    late = x4("2026-12-05T01:40:00+07:00")  # report sent 01:10, but the screenshot at 01:50 is after this submit time
    assert late["status"] == "fail" and "screenshot tiket" in late["detail"]


@pytest.mark.parametrize(("a", "b", "same"), [
    ("PT Pandi", "PANDI", True),
    ("NameCheap, Inc.", "Namecheap", True),
    ("Cloudflare, Inc.", "Cloudflare", True),
    ("IDCloudHost", "Hostinger International", False),
    ("GoDaddy.com, LLC", "Tucows Domains Inc.", False),
])
def test_provider_names_match_loosely(a, b, same):
    assert abuse_service.provider_matches(a, b) is same


@pytest.mark.parametrize(("url", "provider", "recipient", "flagged"), [
    ("https://abuse.cloudflare.com/x", "Cloudflare", "", False),
    ("support.idcloudhost.com/ticket/1", "IDCloudHost", "", False),
    ("https://hpanel.hostinger.com/tickets", "IDCloudHost", "abuse@idcloudhost.com", True),
    ("https://aduankonten.id/aduan/123", "Komdigi", "https://aduankonten.id", False),
    ("https://outlook.live.com/mail/0/inbox", "Namecheap", "abuse@namecheap.com", False),
    ("", "Namecheap", "", False),
])
def test_screenshot_host_check(url, provider, recipient, flagged):
    assert bool(abuse_service.screenshot_host_issue(url, provider, recipient)) is flagged
