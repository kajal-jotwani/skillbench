from datetime import date
from typing import Iterable


def add_workdays(start: date, n: int, holidays: Iterable[date] = ()) -> date:
    """Move n workdays (Mon-Fri, excluding holidays) from start; n may be negative or zero."""
    raise NotImplementedError


def count_workdays(start: date, end: date, holidays: Iterable[date] = ()) -> int:
    """Count workdays in the half-open range [start, end); raise ValueError if end < start."""
    raise NotImplementedError
