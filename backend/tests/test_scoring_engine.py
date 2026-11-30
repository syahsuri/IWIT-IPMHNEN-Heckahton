from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from app.models.enums import OfficialStatus as S
from app.models.submission import Submission
from app.services.scoring_engine import compute_score, daily_timeline

WIB = timezone(timedelta(hours=7))
T0 = datetime(2026, 11, 30, 9, 0, tzinfo=WIB)
H = timedelta(hours=1)


def sub(id_, url, status, at, by="Ani", reviewed=None):
    return Submission(
        id=id_,
        submitted_url=url,
        submitted_by=by,
        submitted_at=at,
        official_status=status,
        status_updated_at=reviewed,
    )


def test_empty_score():
    score = compute_score([])
    assert score.total_points == 0
    assert score.total_submissions == 0
    assert score.validation_success_rate is None
    assert score.last_valid_submission is None
    assert score.chronology == []


def test_only_valid_entries_earn_points():
    score = compute_score(
        [
            sub("SUB-1", "a.id", S.VALID, T0),
            sub("SUB-2", "b.id", S.PENDING, T0 + H),
            sub("SUB-3", "c.id", S.REJECTED, T0 + 2 * H),
            sub("SUB-4", "d.id", S.DUPLICATE, T0 + 3 * H),
            sub("SUB-5", "e.id", S.VALID, T0 + 4 * H),
        ]
    )
    assert score.total_points == 2
    assert (score.valid, score.pending, score.rejected, score.duplicate) == (2, 1, 1, 1)
    assert score.total_submissions == 5


def test_success_rate_excludes_pending():
    score = compute_score(
        [
            sub("SUB-1", "a.id", S.VALID, T0),
            sub("SUB-2", "b.id", S.VALID, T0 + H),
            sub("SUB-3", "c.id", S.REJECTED, T0 + H),
            sub("SUB-4", "d.id", S.DUPLICATE, T0 + H),
            sub("SUB-5", "e.id", S.PENDING, T0 + H),
        ]
    )
    assert score.validation_success_rate == 0.5


def test_final_point_uses_submission_time_not_review_time():
    early_but_reviewed_late = sub("SUB-1", "a.id", S.VALID, T0, reviewed=T0 + 10 * H)
    later_submission = sub("SUB-2", "b.id", S.VALID, T0 + H, reviewed=T0 + 2 * H)
    score = compute_score([early_but_reviewed_late, later_submission])
    assert score.last_valid_submission.id == "SUB-2"
    assert score.last_valid_submission.submitted_at == T0 + H


def test_chronology_sorted_with_cumulative_points():
    score = compute_score(
        [
            sub("SUB-3", "c.id", S.VALID, T0 + 2 * H),
            sub("SUB-1", "a.id", S.VALID, T0),
            sub("SUB-2", "b.id", S.REJECTED, T0 + H),
        ]
    )
    assert [e.id for e in score.chronology] == ["SUB-1", "SUB-2", "SUB-3"]
    assert [e.points_awarded for e in score.chronology] == [1, 0, 1]
    assert [e.cumulative_points for e in score.chronology] == [1, 1, 2]


def test_same_normalized_url_valid_twice_counts_once():
    score = compute_score(
        [
            sub("SUB-2", "https://www.TokoBudi.id/", S.VALID, T0 + H),
            sub("SUB-1", "tokobudi.id", S.VALID, T0),
        ]
    )
    assert score.total_points == 1
    assert score.duplicate_valid_records == 1
    assert score.counted_submission_ids == ["SUB-1"]
    assert score.last_valid_submission.id == "SUB-1"


def test_daily_timeline_groups_by_local_date():
    jakarta = ZoneInfo("Asia/Jakarta")
    late = datetime(2026, 11, 29, 23, 30, tzinfo=jakarta)
    after_midnight = datetime(2026, 11, 30, 0, 30, tzinfo=jakarta)
    score = compute_score(
        [
            sub("SUB-1", "a.id", S.VALID, late),
            sub("SUB-2", "b.id", S.PENDING, after_midnight),
            sub("SUB-3", "c.id", S.VALID, after_midnight + H),
        ]
    )
    timeline = daily_timeline(score.chronology, jakarta)
    assert [p.date for p in timeline] == [date(2026, 11, 29), date(2026, 11, 30)]
    assert [p.submitted for p in timeline] == [1, 2]
    assert [p.valid for p in timeline] == [1, 1]
    assert [p.pending for p in timeline] == [0, 1]
    assert [p.cumulative_points for p in timeline] == [1, 2]
