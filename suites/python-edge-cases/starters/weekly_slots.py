from datetime import date, datetime


def weekly_slots(tz: str, weekday: int, at: str, start: date, count: int) -> list[datetime]:
    """Return the next `count` weekly occurrences at local wall time `at` in zone `tz`, starting on or after `start`."""
    raise NotImplementedError
