from datetime import date

from parse_iso_dates import parse_iso_dates


def test_single_date():
    assert parse_iso_dates("due 2024-03-15.") == [date(2024, 3, 15)]


def test_multiple_in_order():
    text = "from 2024-05-01 to 2023-12-31, then 2024-01-02"
    assert parse_iso_dates(text) == [
        date(2024, 5, 1),
        date(2023, 12, 31),
        date(2024, 1, 2),
    ]


def test_no_dates():
    assert parse_iso_dates("nothing here 12/05/2024") == []


def test_empty_string():
    assert parse_iso_dates("") == []


def test_invalid_calendar_date_skipped():
    assert parse_iso_dates("2023-02-30 and 2023-13-01 and 2023-02-28") == [date(2023, 2, 28)]


def test_leap_day():
    assert parse_iso_dates("2024-02-29 2023-02-29") == [date(2024, 2, 29)]
