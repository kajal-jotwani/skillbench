from datetime import date

from quarter import quarter_of


def test_q1():
    assert quarter_of(date(2024, 1, 1)) == "2024-Q1"
    assert quarter_of(date(2024, 3, 31)) == "2024-Q1"


def test_q2():
    assert quarter_of(date(2024, 4, 1)) == "2024-Q2"


def test_q3():
    assert quarter_of(date(2024, 9, 30)) == "2024-Q3"


def test_q4():
    assert quarter_of(date(2023, 10, 1)) == "2023-Q4"
    assert quarter_of(date(2023, 12, 31)) == "2023-Q4"


def test_leap_day():
    assert quarter_of(date(2024, 2, 29)) == "2024-Q1"
