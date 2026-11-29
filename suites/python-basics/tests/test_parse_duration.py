import pytest
from parse_duration import parse_duration


def test_hours_and_minutes():
    assert parse_duration("2h30m") == 9000


def test_single_units():
    assert parse_duration("1h") == 3600
    assert parse_duration("90m") == 5400
    assert parse_duration("45s") == 45


def test_spaces_and_case():
    assert parse_duration("1h 5m 10s") == 3910
    assert parse_duration("2H30M") == 9000


def test_empty_raises():
    with pytest.raises(ValueError):
        parse_duration("")
    with pytest.raises(ValueError):
        parse_duration("   ")


def test_missing_unit_raises():
    with pytest.raises(ValueError):
        parse_duration("90")


def test_unknown_unit_raises():
    with pytest.raises(ValueError):
        parse_duration("5d")


def test_malformed_raises():
    for bad in ["h", "1h30", "abc", "1m1h", "1h1h", "-5m"]:
        with pytest.raises(ValueError):
            parse_duration(bad)
