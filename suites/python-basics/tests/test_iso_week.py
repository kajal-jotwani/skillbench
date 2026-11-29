from datetime import date

from iso_week import iso_week


def test_mid_year():
    assert iso_week(date(2024, 6, 15)) == (2024, 24)


def test_first_day_of_year_in_previous_iso_year():
    assert iso_week(date(2021, 1, 1)) == (2020, 53)


def test_late_december_in_next_iso_year():
    assert iso_week(date(2024, 12, 30)) == (2025, 1)


def test_week_one_starts_monday():
    assert iso_week(date(2024, 1, 1)) == (2024, 1)


def test_sunday_belongs_to_week_ending():
    assert iso_week(date(2024, 6, 16)) == (2024, 24)
    assert iso_week(date(2024, 6, 17)) == (2024, 25)


def test_53_week_year_end():
    assert iso_week(date(2020, 12, 31)) == (2020, 53)
