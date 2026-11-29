from datetime import date

import pytest
from age import age_on


def test_day_before_birthday():
    assert age_on(date(2000, 6, 15), date(2024, 6, 14)) == 23


def test_on_birthday():
    assert age_on(date(2000, 6, 15), date(2024, 6, 15)) == 24


def test_born_today():
    assert age_on(date(2024, 6, 15), date(2024, 6, 15)) == 0


def test_leap_day_birth_in_non_leap_year():
    assert age_on(date(2000, 2, 29), date(2023, 2, 28)) == 22
    assert age_on(date(2000, 2, 29), date(2023, 3, 1)) == 23


def test_leap_day_birth_in_leap_year():
    assert age_on(date(2000, 2, 29), date(2024, 2, 28)) == 23
    assert age_on(date(2000, 2, 29), date(2024, 2, 29)) == 24


def test_year_boundary():
    assert age_on(date(1999, 12, 31), date(2000, 1, 1)) == 0


def test_future_birth_raises():
    with pytest.raises(ValueError):
        age_on(date(2025, 1, 1), date(2024, 12, 31))
