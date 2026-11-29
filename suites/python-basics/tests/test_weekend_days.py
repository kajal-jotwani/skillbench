from datetime import date

import pytest
from weekend_days import count_weekend_days


def test_one_full_week():
    assert count_weekend_days(date(2024, 6, 10), date(2024, 6, 16)) == 2


def test_single_weekday():
    assert count_weekend_days(date(2024, 6, 12), date(2024, 6, 12)) == 0


def test_single_saturday():
    assert count_weekend_days(date(2024, 6, 15), date(2024, 6, 15)) == 1


def test_starts_on_sunday():
    assert count_weekend_days(date(2024, 6, 16), date(2024, 6, 17)) == 1


def test_long_range():
    assert count_weekend_days(date(2024, 1, 1), date(2024, 12, 31)) == 104


def test_start_after_end():
    with pytest.raises(ValueError):
        count_weekend_days(date(2024, 6, 2), date(2024, 6, 1))
