from datetime import date


def add_months(d: date, months: int) -> date:
    """Return d shifted by `months` calendar months, clamping the day to the target month's length."""
    raise NotImplementedError


def whole_months_between(start: date, end: date) -> int:
    """Return the largest k such that add_months(start, k) <= end; raise ValueError if end < start."""
    raise NotImplementedError
