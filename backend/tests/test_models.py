from datetime import date, timedelta

import pytest
from pydantic import ValidationError

from app.models.candidate import Candidate
from app.models.enums import (
    EvidenceQuality,
    InternalStatus,
    OfficialStatus,
    Priority,
    SubmissionStatus,
)
from app.models.evidence import Evidence
from app.models.submission import Submission
from app.models.team import TeamMember


def test_candidate_derives_normalized_url_and_domain():
    candidate = Candidate(original_url="https://www.TokoBudi.id/Produk?utm=x")
    assert candidate.normalized_url == "tokobudi.id/Produk"
    assert candidate.domain == "tokobudi.id"


def test_candidate_ignores_client_supplied_normalized_url():
    candidate = Candidate(original_url="tokobudi.id", normalized_url="lain.id", domain="lain.id")
    assert candidate.normalized_url == "tokobudi.id"
    assert candidate.domain == "tokobudi.id"


def test_candidate_rejects_invalid_url():
    with pytest.raises(ValidationError, match="port"):
        Candidate(original_url="https://tokobudi.id:8080")


def test_candidate_defaults():
    candidate = Candidate(original_url="tokobudi.id")
    assert candidate.internal_status is InternalStatus.NEW
    assert candidate.priority is Priority.MEDIUM
    assert candidate.submission_status is SubmissionStatus.NOT_SUBMITTED
    assert candidate.created_at.tzinfo is not None


def test_blank_csv_cells_fall_back_to_defaults_or_none():
    candidate = Candidate.model_validate(
        {
            "original_url": "tokobudi.id",
            "discovery_date": "",
            "submission_timestamp": "",
            "evidence_quality": "",
            "priority": "",
            "created_at": "",
        }
    )
    assert candidate.discovery_date is None
    assert candidate.submission_timestamp is None
    assert candidate.evidence_quality is None
    assert candidate.priority is Priority.MEDIUM
    assert candidate.created_at is not None


def test_naive_timestamps_get_configured_timezone():
    submission = Submission(
        submitted_url="tokobudi.id", submitted_by="Ani", submitted_at="2026-11-30T10:15:00"
    )
    assert submission.submitted_at.utcoffset() == timedelta(hours=7)


def test_aware_timestamps_are_kept():
    submission = Submission(
        submitted_url="tokobudi.id", submitted_by="Ani", submitted_at="2026-11-30T03:15:00Z"
    )
    assert submission.submitted_at.utcoffset() == timedelta(0)


def test_submission_normalizes_submitted_url():
    submission = Submission(
        submitted_url="https://www.TokoBudi.id/", submitted_by="Ani", submitted_at="2026-11-30T10:15:00"
    )
    assert submission.normalized_url == "tokobudi.id"
    assert submission.official_status is OfficialStatus.PENDING


def test_to_row_serializes_every_value_as_string():
    candidate = Candidate(
        original_url="tokobudi.id",
        discovery_date=date(2026, 11, 30),
        evidence_quality=EvidenceQuality.STRONG,
    )
    row = candidate.to_row()
    assert all(isinstance(value, str) for value in row.values())
    assert row["discovery_date"] == "2026-11-30"
    assert row["evidence_quality"] == "Strong"
    assert row["priority"] == "Medium"
    assert row["submission_timestamp"] == ""
    assert list(row) == Candidate.csv_columns()


def test_bool_serialization():
    member = TeamMember(name="Ani", active=False)
    assert member.to_row()["active"] == "false"
    assert TeamMember.model_validate({"name": "Ani", "active": "true"}).active is True


@pytest.mark.parametrize("bad", ["javascript:alert(1)", "ftp://x.id/file", "not a url"])
def test_evidence_url_must_be_http(bad):
    with pytest.raises(ValidationError):
        Candidate(original_url="tokobudi.id", evidence_url=bad)


def test_evidence_requires_candidate_and_description():
    with pytest.raises(ValidationError):
        Evidence(candidate_id="", description="")
    evidence = Evidence(candidate_id="CAN-000001", description="Promo page offers betting")
    assert evidence.quality is EvidenceQuality.WEAK


def test_team_member_name_required():
    with pytest.raises(ValidationError):
        TeamMember(name="   ")


def test_official_status_values_match_competition():
    assert {s.value for s in OfficialStatus} == {"Pending", "Valid", "Rejected", "Duplicate"}
