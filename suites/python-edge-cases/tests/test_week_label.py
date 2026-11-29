from datetime import date, datetime

import pytest
from week_label import iso_week_label, week_dates, weeks_in_year


def test_label_week_year_differs_from_calendar_year():
    assert iso_week_label(date(2021, 1, 3)) == "2020-W53"
    assert iso_week_label(date(2016, 1, 1)) == "2015-W53"
    assert iso_week_label(date(2027, 1, 1)) == "2026-W53"
    assert iso_week_label(date(2024, 12, 30)) == "2025-W01"
    assert iso_week_label(date(2019, 12, 31)) == "2020-W01"
    assert iso_week_label(date(2021, 1, 4)) == "2021-W01"


def test_label_zero_padding_and_plain_days():
    assert iso_week_label(date(2024, 1, 1)) == "2024-W01"
    assert iso_week_label(date(2024, 2, 29)) == "2024-W09"
    assert iso_week_label(date(2024, 3, 3)) == "2024-W09"
    assert iso_week_label(date(2024, 3, 4)) == "2024-W10"
    assert iso_week_label(date(1900, 1, 1)) == "1900-W01"


def test_label_rejects_datetime():
    with pytest.raises(ValueError):
        iso_week_label(datetime(2024, 1, 1, 12, 0))


def test_weeks_in_year():
    for y in (2004, 2009, 2015, 2020, 2026, 2032):
        assert weeks_in_year(y) == 53
    for y in (1900, 2000, 2021, 2023, 2024, 2025):
        assert weeks_in_year(y) == 52


def test_weeks_in_year_invalid():
    for bad in (0, -1, 10000, 2024.0, True):
        with pytest.raises(ValueError):
            weeks_in_year(bad)


def test_week_dates_normal_and_boundary():
    assert week_dates("2024-W09") == (date(2024, 2, 26), date(2024, 3, 3))
    assert week_dates("2025-W01") == (date(2024, 12, 30), date(2025, 1, 5))
    assert week_dates("2020-W53") == (date(2020, 12, 28), date(2021, 1, 3))
    assert week_dates("2021-W52") == (date(2021, 12, 27), date(2022, 1, 2))
    assert week_dates("2026-W53") == (date(2026, 12, 28), date(2027, 1, 3))


def test_week_dates_roundtrip_with_label():
    for d in (date(2021, 1, 3), date(2016, 1, 1), date(2024, 12, 30), date(2000, 6, 1)):
        mon, sun = week_dates(iso_week_label(d))
        assert mon <= d <= sun and mon.weekday() == 0 and sun.weekday() == 6


@pytest.mark.parametrize(
    "bad", ["2021-W53", "2023-W53", "2024-W53", "2020-W54", "2020-W00", "0000-W01"]
)
def test_nonexistent_weeks_raise(bad):
    with pytest.raises(ValueError):
        week_dates(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        "2020-W5",
        "2020W53",
        "2020-w53",
        " 2020-W53",
        "2020-W53 ",
        "20-W53",
        "2020-W053",
        "2020-053",
        "2020-W5\n",
    ],
)
def test_malformed_labels_raise(bad):
    with pytest.raises(ValueError):
        week_dates(bad)


def test_non_ascii_digits_raise():
    with pytest.raises(ValueError):
        week_dates("2020-W" + chr(0x665) + chr(0x663))
