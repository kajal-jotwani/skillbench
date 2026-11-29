from datetime import datetime


def next_run(now: datetime, every_minutes: int) -> datetime:
    """Return the first run time strictly after `now` for a schedule aligned to the top of the hour."""
    raise NotImplementedError
