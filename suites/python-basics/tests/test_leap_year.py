import pytest
from leap_year import is_leap_year


def test_ordinary_leap():
    assert is_leap_year(2024) is True


def test_ordinary_non_leap():
    assert is_leap_year(2023) is False


def test_century_not_leap():
    assert is_leap_year(1900) is False
    assert is_leap_year(2100) is False


def test_four_century_leap():
    assert is_leap_year(2000) is True
    assert is_leap_year(1600) is True


def test_year_one():
    assert is_leap_year(1) is False


def test_invalid_year():
    with pytest.raises(ValueError):
        is_leap_year(0)
    with pytest.raises(ValueError):
        is_leap_year(-4)
