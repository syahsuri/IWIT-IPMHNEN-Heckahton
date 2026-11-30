from app.services.consistency import check_consistency
from app.services.submission_service import sync_candidate
from tests.conftest import write_rows


def codes(report, severity=None):
    return [i.code for i in report.issues if severity is None or i.severity == severity]


def test_clean_storage_is_ok(storage):
    candidate = storage.candidates.create({"original_url": "tokobudi.id"})
    storage.submissions.create(
        {
            "candidate_id": candidate.id,
            "submitted_url": "tokobudi.id",
            "submitted_by": "Ani",
            "submitted_at": "2026-11-30T10:00:00+07:00",
        }
    )
    sync_candidate(storage, candidate.id)  # what the submission service does after every change
    storage.evidence.create({"candidate_id": candidate.id, "description": "Betting page"})
    report = check_consistency(storage)
    assert report.ok is True
    assert report.issues == []
    assert report.tables["candidates"] == 1


def test_duplicate_ids_are_errors(storage):
    write_rows(
        storage.candidates,
        [
            {"id": "CAN-000001", "original_url": "a.id", "normalized_url": "a.id", "domain": "a.id"},
            {"id": "CAN-000001", "original_url": "b.id", "normalized_url": "b.id", "domain": "b.id"},
        ],
    )
    report = check_consistency(storage)
    assert "duplicate_id" in codes(report, "error")
    assert report.ok is False


def test_invalid_rows_are_errors_with_line_numbers(storage):
    write_rows(
        storage.candidates,
        [{"id": "CAN-000001", "original_url": "a.id", "normalized_url": "a.id", "domain": "a.id", "priority": "Urgent"}],
    )
    report = check_consistency(storage)
    issue = next(i for i in report.issues if i.code == "invalid_row")
    assert issue.record_id == "CAN-000001"
    assert issue.line == 2
    assert issue.severity == "error"


def test_normalized_url_mismatch_is_warning(storage):
    write_rows(
        storage.candidates,
        [{"id": "CAN-000001", "original_url": "https://TokoBudi.id/", "normalized_url": "TokoBudi.id", "domain": "tokobudi.id"}],
    )
    report = check_consistency(storage)
    assert "normalized_url_mismatch" in codes(report, "warning")
    assert report.ok is True


def test_orphan_references_are_errors(storage):
    storage.submissions.create(
        {
            "candidate_id": "CAN-999999",
            "submitted_url": "tokobudi.id",
            "submitted_by": "Ani",
            "submitted_at": "2026-11-30T10:00:00+07:00",
        }
    )
    storage.evidence.create({"candidate_id": "CAN-888888", "description": "x"})
    report = check_consistency(storage)
    orphans = [i for i in report.issues if i.code == "orphan_reference"]
    assert {i.table for i in orphans} == {"submissions", "evidence"}


def test_internal_duplicates_are_warnings(storage):
    a = storage.candidates.create({"original_url": "https://www.TokoBudi.id/"})
    b = storage.candidates.create({"original_url": "tokobudi.id"})
    report = check_consistency(storage)
    issue = next(i for i in report.issues if i.code == "internal_duplicate")
    assert issue.severity == "warning"
    assert a.id in issue.message and b.id in issue.message


def test_malformed_rows_are_errors(storage):
    header = ",".join(storage.candidates.spec.columns)
    storage.candidates.path.write_text(header + "\n" + "x," * 40 + "\n", encoding="utf-8")
    assert "malformed_row" in codes(check_consistency(storage), "error")


def test_submission_status_drift_is_warning(storage):
    write_rows(
        storage.candidates,
        [{"id": "CAN-000001", "original_url": "a.id", "normalized_url": "a.id", "domain": "a.id", "submission_status": "Valid"}],
    )
    report = check_consistency(storage)
    issue = next(i for i in report.issues if i.code == "submission_status_mismatch")
    assert issue.severity == "warning"
    assert issue.record_id == "CAN-000001"
    assert "Not Submitted" in issue.message


def test_missing_evidence_file_is_warning(storage):
    candidate = storage.candidates.create({"original_url": "a.id"})
    storage.evidence.create(
        {"candidate_id": candidate.id, "description": "x", "file_reference": "evidence_files/EVD-000001/shot.png"}
    )
    issue = next(i for i in check_consistency(storage).issues if i.code == "missing_evidence_file")
    assert issue.severity == "warning"
    assert issue.record_id == "EVD-000001"


def test_orphan_evidence_folders_are_info(storage):
    folder = storage.settings.data_dir / "evidence_files" / "EVD-000042"
    folder.mkdir(parents=True)
    (folder / "shot.png").write_bytes(b"x")
    report = check_consistency(storage)
    issue = next(i for i in report.issues if i.code == "orphan_evidence_files")
    assert issue.severity == "info"
    assert "EVD-000042" in issue.message
    assert report.ok is True


def test_team_limit_exceeded(storage):
    write_rows(storage.team_members, [{"id": f"MEM-00000{i}", "name": f"M{i}"} for i in range(1, 6)])
    assert "team_limit_exceeded" in codes(check_consistency(storage), "error")
