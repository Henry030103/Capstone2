"""Exchange-calendar edges for regular intraday monitoring."""

import pandas as pd
import pytest

from src.intraday_calendar import aware_utc, session_context


@pytest.mark.parametrize("instant,expected_open", [
    ("2026-03-06T15:00:00Z", "2026-03-06T14:30:00+00:00"),
    ("2026-03-09T14:00:00Z", "2026-03-09T13:30:00+00:00"),
    ("2026-11-02T15:00:00Z", "2026-11-02T14:30:00+00:00"),
])
def test_new_york_daylight_saving_changes_actual_utc_open(instant, expected_open):
    context = session_context(pd.Timestamp(instant))
    assert context["is_open"] is True
    assert context["market_open_utc"] == expected_open
    assert context["exchange_timezone"] == "America/New_York"


def test_weekend_shows_last_regular_session_and_next_monday():
    context = session_context(pd.Timestamp("2026-10-31T12:00:00Z"))
    assert context["is_open"] is False
    assert context["session_date"] == "2026-10-30"
    assert context["latest_completed_session"] == "2026-10-30"
    assert context["next_open_utc"] == "2026-11-02T14:30:00+00:00"


def test_observed_independence_day_is_not_a_regular_session():
    context = session_context(pd.Timestamp("2026-07-03T15:00:00Z"))
    assert context["is_open"] is False and context["session_date"] == "2026-07-02"
    assert context["next_open_utc"] == "2026-07-06T13:30:00+00:00"


def test_early_close_and_exact_session_boundaries():
    during = session_context(pd.Timestamp("2026-11-27T17:59:59Z"))
    assert during["is_open"] is True and during["market_close_utc"] == "2026-11-27T18:00:00+00:00"
    closed = session_context(pd.Timestamp("2026-11-27T18:00:00Z"))
    assert closed["is_open"] is False and closed["session_date"] == "2026-11-27"
    opened = session_context(pd.Timestamp("2026-11-27T14:30:00Z"))
    assert opened["is_open"] is True


def test_premarket_and_thanksgiving_are_closed():
    before = session_context(pd.Timestamp("2026-11-27T14:29:59Z"))
    holiday = session_context(pd.Timestamp("2026-11-26T17:00:00Z"))
    assert before["is_open"] is holiday["is_open"] is False
    assert before["session_date"] == holiday["session_date"] == "2026-11-25"


@pytest.mark.parametrize("instant", ["2026-03-09 13:30:00", pd.NaT])
def test_naive_or_missing_time_fails_closed(instant):
    with pytest.raises(ValueError, match="timezone"):
        aware_utc(instant)
