from datetime import date

import pytest
from business_days import add_business_days


def test_zero_returns_start():
    assert add_business_days(date(2024, 6, 14), 0) == date(2024, 6, 14)


def test_within_week():
    assert add_business_days(date(2024, 6, 10), 3) == date(2024, 6, 13)


def test_friday_plus_one_is_monday():
    assert add_business_days(date(2024, 6, 14), 1) == date(2024, 6, 17)


def test_multiple_weeks():
    assert add_business_days(date(2024, 6, 12), 10) == date(2024, 6, 26)


def test_start_on_saturday():
    assert add_business_days(date(2024, 6, 15), 1) == date(2024, 6, 17)
    assert add_business_days(date(2024, 6, 15), 5) == date(2024, 6, 21)


def test_zero_on_weekend_unchanged():
    assert add_business_days(date(2024, 6, 16), 0) == date(2024, 6, 16)


def test_year_boundary():
    assert add_business_days(date(2024, 12, 31), 1) == date(2025, 1, 1)


def test_negative_raises():
    with pytest.raises(ValueError):
        add_business_days(date(2024, 6, 14), -1)
