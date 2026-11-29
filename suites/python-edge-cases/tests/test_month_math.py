from datetime import date, datetime

import pytest
from month_math import add_months, whole_months_between


def test_end_of_month_clamping():
    assert add_months(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert add_months(date(2023, 1, 31), 1) == date(2023, 2, 28)
    assert add_months(date(2024, 1, 31), 2) == date(2024, 3, 31)
    assert add_months(date(2024, 1, 31), 3) == date(2024, 4, 30)


def test_century_leap_rules():
    assert add_months(date(1900, 1, 31), 1) == date(1900, 2, 28)
    assert add_months(date(2000, 1, 31), 1) == date(2000, 2, 29)


def test_negative_months_and_year_rollover():
    assert add_months(date(2024, 3, 31), -1) == date(2024, 2, 29)
    assert add_months(date(2024, 1, 15), -1) == date(2023, 12, 15)
    assert add_months(date(2024, 1, 15), -13) == date(2022, 12, 15)
    assert add_months(date(2024, 12, 31), 2) == date(2025, 2, 28)


def test_zero_and_whole_years():
    assert add_months(date(2024, 2, 29), 0) == date(2024, 2, 29)
    assert add_months(date(2024, 2, 29), 12) == date(2025, 2, 28)
    assert add_months(date(2024, 2, 29), 48) == date(2028, 2, 29)


def test_no_drift_from_start_date():
    assert add_months(date(2024, 1, 31), 13) == date(2025, 2, 28)


def test_year_out_of_range_raises():
    with pytest.raises(ValueError):
        add_months(date(9999, 12, 31), 1)
    with pytest.raises(ValueError):
        add_months(date(1, 1, 1), -1)
    assert add_months(date(9999, 11, 30), 1) == date(9999, 12, 30)


def test_bad_argument_types_raise():
    with pytest.raises(ValueError):
        add_months(date(2024, 1, 1), 1.0)
    with pytest.raises(ValueError):
        add_months(date(2024, 1, 1), True)
    with pytest.raises(ValueError):
        add_months(datetime(2024, 1, 1, 12, 0), 1)


def test_whole_months_between():
    assert whole_months_between(date(2024, 1, 31), date(2024, 2, 29)) == 1
    assert whole_months_between(date(2023, 1, 31), date(2023, 2, 28)) == 1
    assert whole_months_between(date(2024, 1, 31), date(2024, 2, 28)) == 0
    assert whole_months_between(date(2024, 1, 15), date(2024, 2, 14)) == 0
    assert whole_months_between(date(2024, 1, 15), date(2024, 2, 15)) == 1
    assert whole_months_between(date(2020, 2, 29), date(2021, 2, 28)) == 12
    assert whole_months_between(date(2020, 2, 29), date(2024, 2, 29)) == 48
    assert whole_months_between(date(2024, 5, 5), date(2024, 5, 5)) == 0


def test_whole_months_between_end_before_start_raises():
    with pytest.raises(ValueError):
        whole_months_between(date(2024, 2, 2), date(2024, 2, 1))
