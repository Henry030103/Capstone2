"""Synthetic clock scenarios only; these fixtures are not market observations."""

from datetime import date, datetime, timezone

import pytest

from src import market_calendar as calendar


def test_weekend_and_independence_day_are_not_missing_sessions():
    assert calendar.expected_sessions(date(2024, 7, 3), date(2024, 7, 8)) == [
        date(2024, 7, 3), date(2024, 7, 5), date(2024, 7, 8)
    ]


def test_early_close_and_unfinished_session_boundary():
    # July 3, 2024 closes at 13:00 EDT = 17:00 UTC.
    assert calendar.latest_completed_session(datetime(2024, 7, 3, 16, 59, tzinfo=timezone.utc)) == date(2024, 7, 2)
    assert calendar.latest_completed_session(datetime(2024, 7, 3, 17, 0, tzinfo=timezone.utc)) == date(2024, 7, 3)
    assert calendar.latest_completed_session(datetime(2024, 7, 4, 21, 0, tzinfo=timezone.utc)) == date(2024, 7, 3)


def test_dst_changes_regular_close_utc_time():
    # Friday before US DST closes at 21:00 UTC; Monday after at 20:00 UTC.
    assert calendar.latest_completed_session(datetime(2024, 3, 8, 20, 30, tzinfo=timezone.utc)) == date(2024, 3, 7)
    assert calendar.latest_completed_session(datetime(2024, 3, 11, 20, 0, tzinfo=timezone.utc)) == date(2024, 3, 11)


def test_new_york_date_controls_schedule_lookback():
    # Saturday UTC is still Friday evening in New York.
    assert calendar.latest_completed_session(datetime(2024, 7, 6, 0, 30, tzinfo=timezone.utc)) == date(2024, 7, 5)


def test_naive_clock_and_reversed_bounds_fail_closed():
    with pytest.raises(calendar.MarketCalendarError, match="timezone"):
        calendar.latest_completed_session(datetime(2024, 7, 5, 21))
    with pytest.raises(calendar.MarketCalendarError, match="after"):
        calendar.expected_sessions(date(2024, 7, 8), date(2024, 7, 5))


def test_calendar_failure_does_not_fall_back_to_weekdays(monkeypatch):
    def unavailable(*args, **kwargs):
        raise RuntimeError("synthetic calendar outage")
    calendar._cached_schedule.cache_clear()
    monkeypatch.setattr(calendar.mcal, "get_calendar", unavailable)
    with pytest.raises(calendar.MarketCalendarError, match="synthetic calendar outage"):
        calendar.latest_completed_session(datetime(2024, 1, 3, 22, tzinfo=timezone.utc))
    calendar._cached_schedule.cache_clear()
