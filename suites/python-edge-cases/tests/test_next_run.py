from datetime import datetime, timedelta, timezone

import pytest
from next_run import next_run


def test_basic_alignment():
    assert next_run(datetime(2024, 5, 1, 12, 7, 30), 15) == datetime(2024, 5, 1, 12, 15)
    assert next_run(datetime(2024, 5, 1, 12, 44, 59), 15) == datetime(2024, 5, 1, 12, 45)
    assert next_run(datetime(2024, 5, 1, 12, 0, 1), 20) == datetime(2024, 5, 1, 12, 20)


def test_strictly_after_when_exactly_on_a_run():
    assert next_run(datetime(2024, 5, 1, 12, 15), 15) == datetime(2024, 5, 1, 12, 30)
    assert next_run(datetime(2024, 5, 1, 12, 0), 60) == datetime(2024, 5, 1, 13, 0)
    assert next_run(datetime(2024, 5, 1, 12, 0), 1) == datetime(2024, 5, 1, 12, 1)


def test_microseconds_count():
    assert next_run(datetime(2024, 5, 1, 12, 15, 0, 1), 15) == datetime(2024, 5, 1, 12, 30)
    assert next_run(datetime(2024, 5, 1, 12, 14, 59, 999999), 15) == datetime(2024, 5, 1, 12, 15)


def test_result_has_zero_seconds_and_microseconds():
    r = next_run(datetime(2024, 5, 1, 12, 1, 23, 456789), 5)
    assert (r.second, r.microsecond) == (0, 0)
    assert r == datetime(2024, 5, 1, 12, 5)


def test_hour_rollover_and_midnight():
    assert next_run(datetime(2024, 5, 1, 12, 59, 30), 30) == datetime(2024, 5, 1, 13, 0)
    assert next_run(datetime(2024, 5, 1, 23, 45), 15) == datetime(2024, 5, 2, 0, 0)
    assert next_run(datetime(2024, 5, 1, 23, 31), 60) == datetime(2024, 5, 2, 0, 0)


def test_month_year_and_leap_day_rollover():
    assert next_run(datetime(2023, 12, 31, 23, 59, 30), 15) == datetime(2024, 1, 1, 0, 0)
    assert next_run(datetime(2024, 2, 28, 23, 50), 10) == datetime(2024, 2, 29, 0, 0)
    assert next_run(datetime(2023, 2, 28, 23, 50), 10) == datetime(2023, 3, 1, 0, 0)


def test_all_divisors_of_sixty_are_accepted():
    for n in (1, 2, 3, 4, 5, 6, 10, 12, 15, 20, 30, 60):
        r = next_run(datetime(2024, 5, 1, 12, 7, 11), n)
        assert r.minute % n == 0 or n == 60
        assert (
            datetime(2024, 5, 1, 12, 7, 11)
            < r
            <= datetime(2024, 5, 1, 12, 7, 11) + timedelta(minutes=n)
        )


def test_aware_keeps_tzinfo_and_uses_local_wall_clock():
    tz = timezone(timedelta(hours=5, minutes=30))
    r = next_run(datetime(2024, 5, 1, 12, 7, tzinfo=tz), 15)
    assert r == datetime(2024, 5, 1, 12, 15, tzinfo=tz)
    assert r.tzinfo is tz
    r = next_run(datetime(2024, 5, 1, 23, 50, tzinfo=tz), 30)
    assert r == datetime(2024, 5, 2, 0, 0, tzinfo=tz)
    assert r.utcoffset() == timedelta(hours=5, minutes=30)


@pytest.mark.parametrize("bad", [0, -5, 7, 8, 9, 25, 45, 61, 90, 120, 2.5, 15.0, True, "15", None])
def test_invalid_interval_raises(bad):
    with pytest.raises(ValueError):
        next_run(datetime(2024, 5, 1, 12, 0), bad)
