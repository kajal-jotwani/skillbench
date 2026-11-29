import pytest
from roman import to_roman


def test_small():
    assert to_roman(1) == "I"
    assert to_roman(3) == "III"


def test_subtractive():
    assert to_roman(4) == "IV"
    assert to_roman(9) == "IX"
    assert to_roman(40) == "XL"
    assert to_roman(90) == "XC"
    assert to_roman(400) == "CD"
    assert to_roman(900) == "CM"


def test_mixed():
    assert to_roman(1994) == "MCMXCIV"
    assert to_roman(2024) == "MMXXIV"


def test_max():
    assert to_roman(3999) == "MMMCMXCIX"


def test_out_of_range():
    for bad in (0, -5, 4000):
        with pytest.raises(ValueError):
            to_roman(bad)
