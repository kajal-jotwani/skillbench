from datetime import date

import pytest
from date_chunks import date_chunks


def test_exact_multiple():
    assert date_chunks(date(2024, 1, 1), date(2024, 1, 6), 3) == [
        (date(2024, 1, 1), date(2024, 1, 3)),
        (date(2024, 1, 4), date(2024, 1, 6)),
    ]


def test_short_last_chunk():
    assert date_chunks(date(2024, 1, 1), date(2024, 1, 7), 3) == [
        (date(2024, 1, 1), date(2024, 1, 3)),
        (date(2024, 1, 4), date(2024, 1, 6)),
        (date(2024, 1, 7), date(2024, 1, 7)),
    ]


def test_single_day():
    assert date_chunks(date(2024, 1, 1), date(2024, 1, 1), 5) == [
        (date(2024, 1, 1), date(2024, 1, 1))
    ]


def test_size_larger_than_range():
    assert date_chunks(date(2024, 1, 1), date(2024, 1, 3), 10) == [
        (date(2024, 1, 1), date(2024, 1, 3))
    ]


def test_across_leap_day():
    assert date_chunks(date(2024, 2, 27), date(2024, 3, 1), 2) == [
        (date(2024, 2, 27), date(2024, 2, 28)),
        (date(2024, 2, 29), date(2024, 3, 1)),
    ]


def test_invalid_inputs():
    with pytest.raises(ValueError):
        date_chunks(date(2024, 1, 2), date(2024, 1, 1), 3)
    with pytest.raises(ValueError):
        date_chunks(date(2024, 1, 1), date(2024, 1, 2), 0)
