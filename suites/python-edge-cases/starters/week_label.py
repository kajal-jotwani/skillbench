from datetime import date


def iso_week_label(d: date) -> str:
    """Return the ISO week label of d, formatted like '2020-W53'."""
    raise NotImplementedError


def weeks_in_year(year: int) -> int:
    """Return the number of ISO weeks (52 or 53) in the ISO week-year `year`."""
    raise NotImplementedError


def week_dates(label: str) -> tuple[date, date]:
    """Return (monday, sunday) of the ISO week named by label like '2020-W53'; raise ValueError if invalid."""
    raise NotImplementedError
