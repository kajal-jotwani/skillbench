from datetime import timedelta

import pytest
from iso_duration import parse_iso_duration


def test_basic_components():
    assert parse_iso_duration("P1DT2H30M") == timedelta(days=1, hours=2, minutes=30)
    assert parse_iso_duration("PT36H") == timedelta(hours=36)
    assert parse_iso_duration("P10D") == timedelta(days=10)
    assert parse_iso_duration("PT0S") == timedelta(0)
    assert parse_iso_duration("P0D") == timedelta(0)


def test_minutes_after_t_only():
    assert parse_iso_duration("PT1M") == timedelta(minutes=1)
    assert parse_iso_duration("P1DT1M") == timedelta(days=1, minutes=1)


def test_weeks_alone():
    assert parse_iso_duration("P2W") == timedelta(weeks=2)


def test_fractional_seconds():
    assert parse_iso_duration("PT1.5S") == timedelta(seconds=1, microseconds=500000)
    assert parse_iso_duration("PT0,25S") == timedelta(microseconds=250000)
    assert parse_iso_duration("PT2.000001S") == timedelta(seconds=2, microseconds=1)
    assert parse_iso_duration("PT1H2M3.004S") == timedelta(
        hours=1, minutes=2, seconds=3, milliseconds=4
    )


def test_large_values_not_normalised_away():
    assert parse_iso_duration("PT90M") == timedelta(minutes=90)
    assert parse_iso_duration("PT100000S") == timedelta(seconds=100000)
    assert parse_iso_duration("P1DT25H") == timedelta(hours=49)


@pytest.mark.parametrize("bad", ["P1Y", "P1M", "P1Y2M3D", "P1Y1DT1H", "P1M1D"])
def test_years_and_months_rejected(bad):
    with pytest.raises(ValueError):
        parse_iso_duration(bad)


@pytest.mark.parametrize("bad", ["P1W2D", "P1WT1H", "P1D1W", "P1W1W"])
def test_week_cannot_be_combined(bad):
    with pytest.raises(ValueError):
        parse_iso_duration(bad)


@pytest.mark.parametrize(
    "bad", ["", "P", "PT", "P1DT", "1D", "T1H", "PT1H2D", "PT1S1M", "P1D1D", "PT1H1H"]
)
def test_structure_errors(bad):
    with pytest.raises(ValueError):
        parse_iso_duration(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "pt1h",
        "p1d",
        "PT1h",
        "-PT1H",
        "+PT1H",
        " PT1H",
        "PT1H ",
        "PT 1H",
        "P1.5D",
        "PT1.5M",
        "PT1.5H",
    ],
)
def test_case_sign_whitespace_and_fraction_errors(bad):
    with pytest.raises(ValueError):
        parse_iso_duration(bad)


@pytest.mark.parametrize("bad", ["PT.5S", "PT1.S", "PT1.1234567S", "PT1,S", "PT1.5.5S", "PT1S5"])
def test_bad_second_fractions(bad):
    with pytest.raises(ValueError):
        parse_iso_duration(bad)


def test_non_ascii_digits_rejected():
    with pytest.raises(ValueError):
        parse_iso_duration("PT" + chr(0x661) + "H")
