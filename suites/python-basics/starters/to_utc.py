from datetime import datetime


def to_utc(dt: datetime) -> datetime:
    """Convert an aware datetime to UTC; raise ValueError for a naive datetime."""
    raise NotImplementedError
