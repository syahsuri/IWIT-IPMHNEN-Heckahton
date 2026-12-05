"""T1.11: Lampiran C checklist + integrity checks."""

from __future__ import annotations

from app.services import ai_service, presubmit_service
from tests.api.test_dossier_api import _png, ready_case  # noqa: F401 - fixture reuse

SUBMIT = "2026-12-05T01:30:00+07:00"


def _items(result: dict) -> dict[str, dict]:
    return {item["id"]: item for item in result["items"]}


def _log_ai():
    from app.dependencies import get_storage

    ai_service._log_usage(get_storage().settings, timestamp="2026-12-05T00:10:00+07:00", task="assess", model="m", ok="1")


def _run(client, case_id: str, **body) -> dict:
    response = client.post(f"/api/cases/{case_id}/presubmit", json={"planned_submit_at": SUBMIT, **body})
    assert response.status_code == 200, response.text
    return response.json()


def test_complete_case_passes_after_dossier(client, ready_case):  # noqa: F811
    _log_ai()
    client.post(f"/api/cases/{ready_case['id']}/dossier")
    result = _run(client, ready_case["id"])
    items = _items(result)
    assert items["C1"]["status"] == "pass" and items["C2"]["status"] == "pass"
    assert items["C4"]["status"] == "pass" and items["C5"]["status"] == "pass", items["C5"]
    assert items["C9"]["status"] == "pass" and items["C10"]["status"] == "na" and items["C11"]["status"] == "pass"
    assert items["C12"]["status"] == "pass"
    assert items["C8"]["status"] == "pass", items["C8"]  # the BCA account is a displayed payment account
    # the seed was checked hours before the planned submit in real time -> only C3 may warn
    assert result["errors"] == 0, [i for i in result["items"] if i["status"] == "fail"]


def test_missing_dossier_ai_and_stale_found_at_fail(client, ready_case):  # noqa: F811
    result = _run(client, ready_case["id"], planned_submit_at="2026-12-06T08:00:00+07:00")
    items = _items(result)
    assert items["C2"]["status"] == "fail" and "maks 24 jam" in items["C2"]["detail"]
    assert items["C4"]["status"] == "fail"
    assert items["C5"]["status"] == "fail" and "dossier belum dibuat" in items["C5"]["detail"]
    assert items["C11"]["status"] == "fail"
    assert result["ok"] is False


def test_stale_dossier_and_unsupported_claim(client, ready_case):  # noqa: F811
    _log_ai()
    client.post(f"/api/cases/{ready_case['id']}/dossier")
    claims = ready_case["claims"] + [{"item_code": "ADS_STORE", "evidence_ref": "trust me"}]
    client.patch(f"/api/cases/{ready_case['id']}", json={"claims": claims})
    detail = _items(_run(client, ready_case["id"]))["C5"]["detail"]
    assert "ADS_STORE" in detail and "buat ulang" in detail


def test_screenshot_after_submit_and_sensitive_data(client, ready_case):  # noqa: F811
    client.post(f"/api/cases/{ready_case['id']}/screenshots",
                data={"domain": "mirror-z.com", "url_shown": "https://mirror-z.com/", "taken_at": "2026-12-05T02:00:00+07:00"},
                files={"file": ("late.png", _png(seed=99), "image/png")})
    client.patch(f"/api/cases/{ready_case['id']}", json={
        "notes": "Admin WA 0813-9999-1234, NIK 3174051208900001, db_password=hunter22, user budi@gmail.com",
    })
    items = _items(_run(client, ready_case["id"]))
    assert items["X1"]["status"] == "fail" and "setelah waktu submit" in items["X1"]["detail"]
    c8 = items["C8"]
    assert c8["status"] == "fail"
    for kind in ("NIK", "phone number", "password / secret", "e-mail"):
        assert kind in c8["detail"]


def test_ticket_provider_mismatch_warns(client, ready_case):  # noqa: F811
    claims = [c if c["item_code"] != "ACT_TICKET" else {**c, "note": "Tiket dari Hostinger abuse"} for c in ready_case["claims"]]
    client.patch(f"/api/cases/{ready_case['id']}", json={"claims": claims})
    c12 = _items(_run(client, ready_case["id"]))["C12"]
    assert c12["status"] == "warn" and "hostinger" in c12["detail"] and "(L3)" in c12["detail"]


def test_sensitive_scan_allows_payment_accounts_and_contacts():
    findings = presubmit_service.sensitive_scan(
        ["Deposit DANA 081234567890, hubungi abuse@registrar.example", "WA +62 811-2222-3333"],
        allowed_numbers={"081234567890"}, allowed_emails={"abuse@registrar.example"},
    )
    assert [f["kind"] for f in findings] == ["phone number"] and findings[0]["value"].startswith("08112")
