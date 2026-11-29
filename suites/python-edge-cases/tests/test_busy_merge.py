from datetime import UTC, datetime, timedelta, timezone

import pytest
from busy_merge import merge_busy


def t(h, m=0, day=1):
    return datetime(2024, 5, day, h, m)


def test_empty():
    assert merge_busy([]) == []


def test_sorts_and_keeps_disjoint():
    got = merge_busy([(t(13), t(14)), (t(9), t(10))])
    assert got == [(t(9), t(10)), (t(13), t(14))]
    assert isinstance(got, list) and isinstance(got[0], tuple)


def test_overlap_and_nested():
    assert merge_busy([(t(9), t(11)), (t(10), t(12))]) == [(t(9), t(12))]
    assert merge_busy([(t(9), t(17)), (t(10), t(11)), (t(12), t(13))]) == [(t(9), t(17))]


def test_touching_intervals_merge():
    assert merge_busy([(t(9), t(10)), (t(10), t(11)), (t(11), t(12))]) == [(t(9), t(12))]
    assert merge_busy([(t(10), t(11)), (t(9), t(10))]) == [(t(9), t(11))]


def test_one_minute_gap_does_not_merge():
    assert merge_busy([(t(9), t(10)), (t(10, 1), t(11))]) == [(t(9), t(10)), (t(10, 1), t(11))]


def test_same_start_takes_latest_end():
    assert merge_busy([(t(9), t(10)), (t(9), t(12)), (t(9), t(11))]) == [(t(9), t(12))]


def test_zero_length_intervals_are_dropped():
    assert merge_busy([(t(9), t(9))]) == []
    assert merge_busy([(t(9), t(10)), (t(12), t(12)), (t(14), t(15))]) == [
        (t(9), t(10)),
        (t(14), t(15)),
    ]
    assert merge_busy([(t(10), t(10)), (t(10), t(11))]) == [(t(10), t(11))]


def test_input_not_mutated():
    data = [(t(13), t(14)), (t(9), t(10)), (t(9, 30), t(11))]
    snapshot = list(data)
    merge_busy(data)
    assert data == snapshot


def test_multi_day():
    got = merge_busy([(t(22, day=1), t(2, day=2)), (t(1, day=2), t(3, day=2))])
    assert got == [(t(22, day=1), t(3, day=2))]


def test_aware_compared_by_instant():
    plus2 = timezone(timedelta(hours=2))
    a = (
        datetime(2024, 5, 1, 10, 0, tzinfo=plus2),
        datetime(2024, 5, 1, 11, 0, tzinfo=plus2),
    )  # 08-09Z
    b = (
        datetime(2024, 5, 1, 9, 0, tzinfo=UTC),
        datetime(2024, 5, 1, 9, 30, tzinfo=UTC),
    )
    got = merge_busy([b, a])
    assert len(got) == 1
    assert got[0][0] == a[0] and got[0][0].utcoffset() == timedelta(hours=2)
    assert got[0][1] == b[1] and got[0][1].utcoffset() == timedelta(0)


def test_start_after_end_raises():
    with pytest.raises(ValueError):
        merge_busy([(t(11), t(10))])
    with pytest.raises(ValueError):
        merge_busy([(t(9), t(10)), (t(12), t(11))])


def test_mixed_naive_and_aware_raises():
    aware = datetime(2024, 5, 1, 9, tzinfo=UTC)
    with pytest.raises(ValueError):
        merge_busy([(t(9), t(10)), (aware, aware + timedelta(hours=1))])
    with pytest.raises(ValueError):
        merge_busy([(t(9), aware + timedelta(hours=1))])
