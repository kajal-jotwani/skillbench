from datetime import UTC, datetime, timedelta, timezone

import pytest
from rel_time import relative_time

NOW = datetime(2024, 6, 15, 12, 0, 0)


def ago(**kw):
    return relative_time(NOW - timedelta(**kw), NOW)


def ahead(**kw):
    return relative_time(NOW + timedelta(**kw), NOW)


def test_just_now_threshold():
    assert ago(seconds=0) == "just now"
    assert ago(seconds=44) == "just now"
    assert ago(seconds=44, microseconds=999999) == "just now"
    assert ahead(seconds=44) == "just now"
    assert ago(seconds=45) == "a minute ago"
    assert ahead(seconds=45) == "in a minute"


def test_minute_boundaries():
    assert ago(seconds=89) == "a minute ago"
    assert ago(seconds=90) == "2 minutes ago"
    assert ago(seconds=149) == "2 minutes ago"
    assert ago(seconds=150) == "3 minutes ago"
    assert ago(minutes=44, seconds=29) == "44 minutes ago"
    assert ago(minutes=44, seconds=59) == "45 minutes ago"
    assert ahead(minutes=10) == "in 10 minutes"


def test_hour_boundaries():
    assert ago(minutes=45) == "an hour ago"
    assert ago(minutes=89, seconds=59) == "an hour ago"
    assert ago(minutes=90) == "2 hours ago"
    assert ago(hours=2, minutes=29) == "2 hours ago"
    assert ago(hours=2, minutes=30) == "3 hours ago"
    assert ago(hours=21, minutes=59, seconds=59) == "22 hours ago"
    assert ahead(hours=5) == "in 5 hours"


def test_day_boundaries():
    assert ago(hours=22) == "a day ago"
    assert ago(hours=35, minutes=59, seconds=59) == "a day ago"
    assert ago(hours=36) == "2 days ago"
    assert ago(days=2, hours=11) == "2 days ago"
    assert ago(days=2, hours=12) == "3 days ago"
    assert ago(days=25, hours=23, minutes=59, seconds=59) == "26 days ago"
    assert ahead(days=3) == "in 3 days"


def test_month_boundaries():
    assert ago(days=26) == "a month ago"
    assert ago(days=44, hours=23, minutes=59, seconds=59) == "a month ago"
    assert ago(days=45) == "2 months ago"
    assert ago(days=74) == "2 months ago"
    assert ago(days=75) == "3 months ago"
    assert ago(days=319) == "11 months ago"
    assert ahead(days=100) == "in 3 months"


def test_year_boundaries():
    assert ago(days=320) == "a year ago"
    assert ago(days=547, hours=23, minutes=59, seconds=59) == "a year ago"
    assert ago(days=548) == "2 years ago"
    assert ago(days=365 * 2 + 182) == "2 years ago"
    assert ago(days=365 * 2 + 183) == "3 years ago"
    assert ahead(days=365 * 10) == "in 10 years"


def test_aware_datetimes_use_instants():
    plus5 = timezone(timedelta(hours=5))
    now = datetime(2024, 6, 15, 12, 0, tzinfo=UTC)
    then = datetime(2024, 6, 15, 16, 0, tzinfo=plus5)  # 11:00 UTC
    assert relative_time(then, now) == "an hour ago"
    assert relative_time(now, then) == "in an hour"


def test_mixed_naive_and_aware_raises():
    aware = datetime(2024, 6, 15, 12, 0, tzinfo=UTC)
    with pytest.raises(ValueError):
        relative_time(NOW, aware)
    with pytest.raises(ValueError):
        relative_time(aware, NOW)
