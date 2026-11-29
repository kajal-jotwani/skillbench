from datetime import date

import pytest
from month_end import month_end


def test_thirty_one_day_month():
    assert month_end(2024, 1) == date(2024, 1, 31)


def test_thirty_day_month():
    assert month_end(2024, 4) == date(2024, 4, 30)


def test_february_leap():
    assert month_end(2024, 2) == date(2024, 2, 29)


def test_february_non_leap_and_century():
    assert month_end(2023, 2) == date(2023, 2, 28)
    assert month_end(1900, 2) == date(1900, 2, 28)
    assert month_end(2000, 2) == date(2000, 2, 29)


def test_december():
    assert month_end(2024, 12) == date(2024, 12, 31)


def test_invalid_month():
    for bad in (0, 13, -1):
        with pytest.raises(ValueError):
            month_end(2024, bad)
