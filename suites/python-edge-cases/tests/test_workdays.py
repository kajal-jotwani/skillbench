from datetime import date

import pytest
from workdays import add_workdays, count_workdays


def test_plain_forward():
    assert add_workdays(date(2024, 5, 3), 1) == date(2024, 5, 6)  # Fri -> Mon
    assert add_workdays(date(2024, 5, 6), 5) == date(2024, 5, 13)
    assert add_workdays(date(2024, 5, 6), 4) == date(2024, 5, 10)


def test_weekend_start_forward():
    assert add_workdays(date(2024, 5, 4), 1) == date(2024, 5, 6)  # Sat
    assert add_workdays(date(2024, 5, 5), 1) == date(2024, 5, 6)  # Sun
    assert add_workdays(date(2024, 5, 4), 2) == date(2024, 5, 7)


def test_zero_rolls_forward_to_workday():
    assert add_workdays(date(2024, 5, 3), 0) == date(2024, 5, 3)
    assert add_workdays(date(2024, 5, 4), 0) == date(2024, 5, 6)
    assert add_workdays(date(2024, 5, 6), 0, [date(2024, 5, 6)]) == date(2024, 5, 7)


def test_backward():
    assert add_workdays(date(2024, 5, 6), -1) == date(2024, 5, 3)  # Mon -> Fri
    assert add_workdays(date(2024, 5, 5), -1) == date(2024, 5, 3)  # Sun -> Fri
    assert add_workdays(date(2024, 5, 8), -3) == date(2024, 5, 3)


def test_holidays_are_skipped():
    hol = [date(2024, 12, 25), date(2024, 12, 26)]
    assert add_workdays(date(2024, 12, 23), 3, hol) == date(2024, 12, 30)
    assert add_workdays(date(2024, 12, 27), -3, hol) == date(2024, 12, 20)
    assert add_workdays(date(2024, 5, 3), 1, [date(2024, 5, 6)]) == date(2024, 5, 7)


def test_weekend_holiday_does_not_count_twice():
    assert add_workdays(date(2024, 5, 3), 1, {date(2024, 5, 4), date(2024, 5, 5)}) == date(
        2024, 5, 6
    )
    assert add_workdays(date(2024, 5, 3), 1, [date(2024, 5, 6)] * 3) == date(2024, 5, 7)


def test_long_span():
    assert add_workdays(date(2024, 1, 1), 260) == date(2024, 12, 30)
    assert add_workdays(date(2024, 12, 30), -260) == date(2024, 1, 1)


def test_count_half_open():
    assert count_workdays(date(2024, 5, 6), date(2024, 5, 13)) == 5
    assert count_workdays(date(2024, 5, 6), date(2024, 5, 6)) == 0
    assert count_workdays(date(2024, 5, 6), date(2024, 5, 7)) == 1
    assert count_workdays(date(2024, 5, 4), date(2024, 5, 6)) == 0


def test_count_with_holidays():
    hol = [date(2024, 5, 8), date(2024, 5, 8), date(2024, 5, 11)]
    assert count_workdays(date(2024, 5, 6), date(2024, 5, 13), hol) == 4
    assert count_workdays(date(2024, 5, 8), date(2024, 5, 9), hol) == 0


def test_invalid_inputs_raise():
    with pytest.raises(ValueError):
        count_workdays(date(2024, 5, 7), date(2024, 5, 6))
    with pytest.raises(ValueError):
        add_workdays(date(2024, 5, 7), 1.5)
    with pytest.raises(ValueError):
        add_workdays(date(2024, 5, 7), True)
