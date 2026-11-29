import pytest
from format_duration import format_duration


def test_all_units():
    assert format_duration(3661) == "1h 1m 1s"


def test_seconds_only():
    assert format_duration(45) == "45s"


def test_zero_units_omitted():
    assert format_duration(7200) == "2h"
    assert format_duration(3605) == "1h 5s"
    assert format_duration(65) == "1m 5s"


def test_zero():
    assert format_duration(0) == "0s"


def test_over_a_day():
    assert format_duration(90000) == "25h"


def test_negative_raises():
    with pytest.raises(ValueError):
        format_duration(-1)
