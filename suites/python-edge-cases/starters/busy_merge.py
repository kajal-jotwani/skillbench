from datetime import datetime


def merge_busy(intervals: list[tuple[datetime, datetime]]) -> list[tuple[datetime, datetime]]:
    """Merge half-open busy intervals [start, end) into a sorted list of disjoint intervals."""
    raise NotImplementedError
