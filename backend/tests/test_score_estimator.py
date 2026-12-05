"""T1.8: deterministic score estimator, table-driven against the handbook rules."""

from __future__ import annotations

import json

import pytest

from app.config import PROJECT_DIR
from app.services import score_service as ss


def test_sample_submission_is_capped_at_20():
    sample = json.loads((PROJECT_DIR / "docs/hackathon-303/source/contoh-claims.json").read_text(encoding="utf-8"))
    est = ss.estimate_claims([c["item_code"] for c in sample["claims"]])
    lines = {line.code: line for line in est.lines}
    assert lines["DEEP_ENV"].counted == 0 and "not supported" in lines["DEEP_ENV"].reason
    assert est.raw_total == 29  # 32 in the sample minus DEEP_ENV's 3, which this team never claims
    assert est.before_cap == 29 and est.total == 20
    assert any("capped at 20" in note for note in est.notes)


@pytest.mark.parametrize(
    ("codes", "total", "zeroed"),
    [
        (["EVID_BASIC"], 1, []),
        (["EVID_BASIC", "EVID_ACTIVE", "EVID_KEYWORD"], 3, []),
        # ACT milestones: the highest only
        (["EVID_BASIC", "ACT_TICKET", "ACT_ACK", "ACT_NXDOMAIN"], 6, ["ACT_TICKET", "ACT_ACK"]),
        # a 5-point item alone does not count
        (["ACT_NXDOMAIN"], 0, ["ACT_NXDOMAIN"]),
        # JURI needs AUTO: PAY_DOSSIER (JURI, 4) with only SEMI items
        (["PAY_BANK", "PAY_DOSSIER"], 4, ["PAY_DOSSIER"]),
        (["PAY_BANK", "PAY_DOSSIER", "EVID_BASIC"], 9, []),
        # unknown and duplicate codes
        (["EVID_BASIC", "EVID_BASIC", "NOPE"], 1, ["EVID_BASIC", "NOPE"]),
        # cap 20
        (["PAY_BANK", "PAY_EWALLET", "PAY_QRIS", "PAY_MAP", "ADS_STORE", "ADS_AUDIT"], 20, []),
    ],
)
def test_rules(codes, total, zeroed):
    est = ss.estimate_claims(codes)
    assert est.total == total
    zero = [line.code for line in est.lines if line.counted == 0]
    assert sorted(zero) == sorted(zeroed)


def test_suggestion_prefers_auto_and_respects_the_cap():
    evidence = {code: "x" for code in ("EVID_BASIC", "EVID_ACTIVE", "EVID_KEYWORD", "EVID_FINGERPRINT", "LINK_ALT",
                                       "ADS_NETWORK", "ADS_STORE", "LEGAL_CLAIM", "PAY_BANK", "PAY_QRIS", "KLASTER_SIG2", "DEEP_ENV")}
    proposal = ss.suggest(evidence)
    assert proposal["total"] == 20
    assert "DEEP_ENV" not in proposal["codes"]
    # all AUTO items (1+1+1+1+2+3+3+2+2 = 16) come before SEMI ones
    auto = ["ADS_NETWORK", "ADS_STORE", "KLASTER_SIG2", "LEGAL_CLAIM", "LINK_ALT", "EVID_ACTIVE", "EVID_BASIC", "EVID_FINGERPRINT", "EVID_KEYWORD"]
    assert set(auto) <= set(proposal["codes"])
    assert proposal["codes"].index("PAY_BANK") > max(proposal["codes"].index(c) for c in auto)


def test_team_score_counts_four_clusters_in_full():
    from datetime import datetime, timezone

    from app.models.case import Case, CaseClaim

    stamp = datetime(2026, 12, 5, tzinfo=timezone.utc)
    cases = [
        Case(id=f"CASE-{i:04d}", seed_domain=f"s{i}.com", created_at=stamp, updated_at=stamp,
             claims=[CaseClaim(item_code=c) for c in ("PAY_BANK", "PAY_QRIS", "ADS_STORE")])  # 11 each
        for i in range(1, 6)
    ]
    result = ss.team_score(None, cases)  # type: ignore[arg-type]
    assert [r["counted"] for r in result["clusters"]] == [11, 11, 11, 11, 5.5]
    assert result["total"] == 49.5
    credit = ss.team_score(None, cases[:1], first_reported={"CASE-0001": False})  # type: ignore[arg-type]
    assert credit["clusters"][0]["counted"] == pytest.approx(1.1)
