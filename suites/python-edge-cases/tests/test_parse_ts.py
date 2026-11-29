from datetime import UTC, datetime

import pytest
from parse_ts import parse_timestamp


def utc(*args, **kw):
    return datetime(*args, tzinfo=UTC, **kw)


def test_z_suffix():
    r = parse_timestamp("2024-02-29T12:30:45Z")
    assert r == utc(2024, 2, 29, 12, 30, 45)
    assert r.utcoffset().total_seconds() == 0


def test_offset_is_converted_to_utc():
    assert parse_timestamp("2024-03-01T00:30:00+05:30") == utc(2024, 2, 29, 19, 0, 0)
    assert parse_timestamp("2023-12-31T23:00:00-02:00") == utc(2024, 1, 1, 1, 0, 0)


def test_result_is_utc_tzinfo():
    for text in (
        "2024-01-01T10:00:00+02:00",
        "2024-01-01 10:00:00",
        "01/02/2024 10:00",
        "1700000000",
    ):
        assert parse_timestamp(text).tzinfo is UTC


def test_space_separated_is_utc():
    assert parse_timestamp("2024-06-15 08:05:09") == utc(2024, 6, 15, 8, 5, 9)


def test_day_first_format():
    assert parse_timestamp("01/02/2024 10:00") == utc(2024, 2, 1, 10, 0)
    assert parse_timestamp("31/12/1999 23:59") == utc(1999, 12, 31, 23, 59)


def test_epoch_seconds_and_millis():
    assert parse_timestamp("1700000000") == utc(2023, 11, 14, 22, 13, 20)
    assert parse_timestamp("1700000000123") == utc(2023, 11, 14, 22, 13, 20, microsecond=123000)
    assert parse_timestamp("0000000000") == utc(1970, 1, 1)


@pytest.mark.parametrize(
    "bad",
    [
        "2024-02-30T10:00:00Z",
        "2023-02-29 10:00:00",
        "29/02/1900 10:00",
        "2024-01-01T24:00:00Z",
        "2024-01-01T00:00:60Z",
        "2024-13-01T00:00:00Z",
        "31/04/2024 10:00",
        "13/13/2024 10:00",
    ],
)
def test_impossible_values_raise(bad):
    with pytest.raises(ValueError):
        parse_timestamp(bad)


@pytest.mark.parametrize(
    "bad",
    [
        "",
        " 2024-01-01T00:00:00Z",
        "2024-01-01T00:00:00Z ",
        "2024-01-01T00:00:00z",
        "2024-01-01T00:00:00",
        "2024-01-01 00:00:00Z",
        "2024-01-01T00:00:00+0100",
        "2024-01-01T00:00:00+01",
        "2024-01-01T00:00:00+24:00",
        "2024-01-01T00:00:00+01:60",
        "2024-01-01T00:00Z",
        "2024-01-01",
        "1/2/2024 10:00",
        "01/02/2024 10:00:00",
        "170000000",
        "17000000001",
        "-1700000000",
    ],
)
def test_malformed_raises(bad):
    with pytest.raises(ValueError):
        parse_timestamp(bad)


def test_non_ascii_digits_raise():
    with pytest.raises(ValueError):
        parse_timestamp("".join(chr(0x660 + int(c)) for c in "1700000000"))
    with pytest.raises(ValueError):
        parse_timestamp("".join(chr(0xFF10 + int(c)) for c in "2024") + "-01-01T00:00:00Z")
