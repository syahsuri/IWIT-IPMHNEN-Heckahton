from datetime import datetime, timedelta, timezone

from app.models.candidate import Candidate
from app.services.duplicate_detector import duplicate_annotations, duplicate_groups

T0 = datetime(2026, 11, 30, 9, 0, tzinfo=timezone(timedelta(hours=7)))


def cand(id_, url, created):
    return Candidate(id=id_, original_url=url, created_at=created)


def test_groups_by_normalized_url_ordered_by_creation_time():
    earlier_higher_id = cand("CAN-000002", "https://www.TokoBudi.id/", T0)
    later_lower_id = cand("CAN-000001", "tokobudi.id", T0 + timedelta(hours=1))
    other = cand("CAN-000003", "lain.id", T0)
    groups = duplicate_groups([later_lower_id, earlier_higher_id, other])
    assert len(groups) == 1
    group = groups[0]
    assert group.normalized_url == "tokobudi.id"
    assert group.first_record_id == "CAN-000002"
    assert [r.id for r in group.records] == ["CAN-000002", "CAN-000001"]


def test_path_case_makes_urls_distinct():
    groups = duplicate_groups(
        [cand("CAN-000001", "tokobudi.id/Produk", T0), cand("CAN-000002", "tokobudi.id/produk", T0)]
    )
    assert groups == []


def test_same_timestamp_falls_back_to_id_order():
    groups = duplicate_groups([cand("CAN-000009", "a.id", T0), cand("CAN-000003", "a.id", T0)])
    assert groups[0].first_record_id == "CAN-000003"


def test_annotations_mark_first_and_later_records():
    first = cand("CAN-000001", "tokobudi.id", T0)
    second = cand("CAN-000002", "www.tokobudi.id", T0 + timedelta(minutes=5))
    alone = cand("CAN-000003", "lain.id", T0)
    info = duplicate_annotations([first, second, alone])
    assert info["CAN-000001"].is_duplicate is True
    assert info["CAN-000001"].is_first is True
    assert info["CAN-000002"].is_first is False
    assert info["CAN-000002"].first_record_id == "CAN-000001"
    assert info["CAN-000002"].group_size == 2
    assert info["CAN-000003"].is_duplicate is False
    assert info["CAN-000003"].first_record_id is None
    assert info["CAN-000003"].group_size == 1
