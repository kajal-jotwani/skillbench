import pytest
from days_between import days_between


def test_same_day():
    assert days_between("2024-05-01", "2024-05-01") == 0


def test_forward():
    assert days_between("2024-05-01", "2024-05-11") == 10


def test_negative():
    assert days_between("2024-05-11", "2024-05-01") == -10


def test_across_leap_day():
    assert days_between("2024-02-28", "2024-03-01") == 2
    assert days_between("2023-02-28", "2023-03-01") == 1


def test_year_boundary():
    assert days_between("2023-12-31", "2024-01-01") == 1


def test_invalid_raises():
    with pytest.raises(ValueError):
        days_between("2024-02-30", "2024-03-01")
    with pytest.raises(ValueError):
        days_between("2024-03-01", "not a date")
