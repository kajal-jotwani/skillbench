from datetime import date


def date_chunks(start: date, end: date, size: int) -> list[tuple[date, date]]:
    """Split the inclusive range start..end into inclusive chunks of at most size days."""
    raise NotImplementedError
