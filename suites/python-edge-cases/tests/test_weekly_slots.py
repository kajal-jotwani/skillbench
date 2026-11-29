from datetime import date

import pytest
from weekly_slots import weekly_slots


def iso(slots):
    return [s.isoformat() for s in slots]


def test_simple_weekly_across_spring_forward():
    got = weekly_slots("America/New_York", 6, "10:00", date(2024, 3, 3), 3)
    assert iso(got) == [
        "2024-03-03T10:00:00-05:00",
        "2024-03-10T10:00:00-04:00",
        "2024-03-17T10:00:00-04:00",
    ]


def test_nonexistent_time_shifts_forward_by_gap():
    got = weekly_slots("America/New_York", 6, "02:30", date(2024, 3, 3), 3)
    assert iso(got) == [
        "2024-03-03T02:30:00-05:00",
        "2024-03-10T03:30:00-04:00",
        "2024-03-17T02:30:00-04:00",
    ]


def test_ambiguous_time_uses_first_occurrence():
    got = weekly_slots("America/New_York", 6, "01:30", date(2024, 10, 27), 3)
    assert iso(got) == [
        "2024-10-27T01:30:00-04:00",
        "2024-11-03T01:30:00-04:00",
        "2024-11-10T01:30:00-05:00",
    ]
    assert got[1].utcoffset().total_seconds() == -4 * 3600


def test_europe_gap_and_wall_clock_stays_fixed():
    got = weekly_slots("Europe/London", 6, "01:30", date(2024, 3, 24), 2)
    assert iso(got) == ["2024-03-24T01:30:00+00:00", "2024-03-31T02:30:00+01:00"]


def test_start_date_on_weekday_is_included_and_rolls_forward_otherwise():
    got = weekly_slots("UTC", 2, "09:15", date(2024, 5, 1), 2)  # Wednesday
    assert iso(got) == ["2024-05-01T09:15:00+00:00", "2024-05-08T09:15:00+00:00"]
    got = weekly_slots("UTC", 2, "09:15", date(2024, 5, 2), 1)
    assert iso(got) == ["2024-05-08T09:15:00+00:00"]


def test_midnight_gap_in_sao_paulo_2018():
    got = weekly_slots("America/Sao_Paulo", 6, "00:00", date(2018, 10, 28), 2)
    assert iso(got) == ["2018-10-28T00:00:00-03:00", "2018-11-04T01:00:00-02:00"]


def test_fractional_offset_zone_and_return_types():
    got = weekly_slots("Asia/Kolkata", 0, "23:59", date(2024, 1, 1), 2)
    assert isinstance(got, list)
    assert iso(got) == ["2024-01-01T23:59:00+05:30", "2024-01-08T23:59:00+05:30"]
    assert all(s.tzinfo is not None and s.tzinfo.key == "Asia/Kolkata" for s in got)


def test_count_zero_and_year_boundary():
    assert weekly_slots("UTC", 0, "00:00", date(2024, 1, 1), 0) == []
    got = weekly_slots("UTC", 1, "12:00", date(2024, 12, 25), 2)
    assert iso(got) == ["2024-12-31T12:00:00+00:00", "2025-01-07T12:00:00+00:00"]


@pytest.mark.parametrize("tz", ["Mars/Olympus", "", "new_york"])
def test_bad_timezone_raises(tz):
    with pytest.raises(ValueError):
        weekly_slots(tz, 0, "10:00", date(2024, 1, 1), 1)


@pytest.mark.parametrize("at", ["24:00", "9:30", "09:30:00", "10:60", "", "10-00", " 10:00"])
def test_bad_time_raises(at):
    with pytest.raises(ValueError):
        weekly_slots("UTC", 0, at, date(2024, 1, 1), 1)


@pytest.mark.parametrize("weekday", [7, -1, True, 1.0])
def test_bad_weekday_raises(weekday):
    with pytest.raises(ValueError):
        weekly_slots("UTC", weekday, "10:00", date(2024, 1, 1), 1)


@pytest.mark.parametrize("count", [-1, 1.5, True])
def test_bad_count_raises(count):
    with pytest.raises(ValueError):
        weekly_slots("UTC", 0, "10:00", date(2024, 1, 1), count)
