from datetime import UTC, datetime, timedelta, timezone

import pytest
from to_utc import to_utc


def test_positive_offset():
    dt = datetime(2024, 6, 1, 12, 0, tzinfo=timezone(timedelta(hours=2)))
    assert to_utc(dt) == datetime(2024, 6, 1, 10, 0, tzinfo=UTC)


def test_negative_offset_crosses_day():
    dt = datetime(2024, 12, 31, 22, 30, tzinfo=timezone(timedelta(hours=-5)))
    result = to_utc(dt)
    assert result.replace(tzinfo=None) == datetime(2025, 1, 1, 3, 30)


def test_result_tzinfo_is_utc():
    dt = datetime(2024, 6, 1, 12, 0, tzinfo=timezone(timedelta(hours=-3)))
    assert to_utc(dt).tzinfo is UTC


def test_already_utc():
    dt = datetime(2024, 6, 1, 12, 0, tzinfo=UTC)
    assert to_utc(dt) == dt


def test_half_hour_offset():
    dt = datetime(2024, 6, 1, 5, 30, tzinfo=timezone(timedelta(hours=5, minutes=30)))
    assert to_utc(dt) == datetime(2024, 6, 1, 0, 0, tzinfo=UTC)


def test_naive_raises():
    with pytest.raises(ValueError):
        to_utc(datetime(2024, 6, 1, 12, 0))
