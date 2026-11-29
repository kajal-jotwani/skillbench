from datetime import date

import pytest
from next_weekday import next_weekday


def test_later_in_same_week():
    assert next_weekday(date(2024, 6, 10), 4) == date(2024, 6, 14)


def test_next_week():
    assert next_weekday(date(2024, 6, 14), 0) == date(2024, 6, 17)


def test_same_weekday_is_a_week_later():
    assert next_weekday(date(2024, 6, 10), 0) == date(2024, 6, 17)


def test_sunday():
    assert next_weekday(date(2024, 6, 10), 6) == date(2024, 6, 16)


def test_year_boundary():
    assert next_weekday(date(2024, 12, 30), 2) == date(2025, 1, 1)


def test_invalid_weekday():
    for bad in (-1, 7):
        with pytest.raises(ValueError):
            next_weekday(date(2024, 6, 10), bad)
