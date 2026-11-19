"""Synthetic-only tests of summary cards and endpoint-anchored chart periods."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from src import dashboard_metrics as metrics


def synthetic_history(dates, closes=None, volumes=None):
    count = len(dates)
    return pd.DataFrame({
        "Date": pd.to_datetime(dates), "Ticker": ["AAPL"] * count,
        "Close": [100.0 + index for index in range(count)] if closes is None else closes,
        "Volume": [1_234_567 + index for index in range(count)] if volumes is None else volumes,
    })


def test_summary_compares_consecutive_sessions_across_weekend_without_rounding():
    frame = synthetic_history(["2026-01-02", "2026-01-05"], [100.123456789, 102.987654321])
    before = frame.copy(deep=True)
    result = metrics.latest_session_summary(frame)
    assert result["latest_date"] == date(2026, 1, 5)
    assert result["previous_session"] == date(2026, 1, 2)
    assert result["latest_close"] == 102.987654321
    assert result["latest_volume"] == 1_234_568
    assert result["change_usd"] == 102.987654321 - 100.123456789
    assert result["change_pct"] == (102.987654321 - 100.123456789) / 100.123456789 * 100
    assert result["change_reason"] is None
    pd.testing.assert_frame_equal(frame, before)


def test_summary_skips_market_holiday_when_finding_previous_session():
    result = metrics.latest_session_summary(synthetic_history(["2025-07-03", "2025-07-07"], [100, 95]))
    assert result["previous_session"] == date(2025, 7, 3)
    assert result["change_usd"] == -5
    assert result["change_pct"] == -5


def test_missing_previous_expected_session_does_not_become_multi_day_change():
    result = metrics.latest_session_summary(synthetic_history(["2025-12-31", "2026-01-05"], [100, 150]))
    assert result["previous_session"] == date(2026, 1, 2)
    assert result["previous_close"] is None
    assert result["change_usd"] is None and result["change_pct"] is None
    assert "2026-01-02" in result["change_reason"]
    assert "missing" in result["change_reason"]


@pytest.mark.parametrize("previous", [0, -1, np.nan, np.inf, "invalid"])
def test_invalid_reference_price_never_divides_or_displays_change(previous):
    result = metrics.latest_session_summary(synthetic_history(["2026-01-02", "2026-01-05"], [previous, 100]))
    assert result["latest_close"] == 100
    assert result["change_usd"] is None and result["change_pct"] is None
    assert result["change_reason"]


def test_one_observation_still_has_price_volume_and_date():
    result = metrics.latest_session_summary(synthetic_history(["2026-01-05"], [123.456789], [0]))
    assert result["latest_close"] == 123.456789
    assert result["latest_volume"] == 0
    assert result["change_usd"] is None


def test_summary_sorts_a_copy_before_choosing_latest_session():
    result = metrics.latest_session_summary(synthetic_history(["2026-01-05", "2026-01-02"], [105, 100]))
    assert result["latest_date"] == date(2026, 1, 5)
    assert result["change_usd"] == 5


def test_calendar_failure_withholds_daily_change_only(monkeypatch):
    def failed_schedule(*args):
        raise RuntimeError("Synthetic calendar failure")

    monkeypatch.setattr(metrics.markets.market_calendar, "expected_sessions", failed_schedule)
    result = metrics.latest_session_summary(synthetic_history(["2026-01-02", "2026-01-05"]))
    assert result["latest_date"] == date(2026, 1, 5)
    assert result["latest_close"] == 101
    assert result["change_usd"] is None
    assert "calendar" in result["change_reason"]


def test_unverified_latest_date_does_not_get_a_weekday_guess():
    result = metrics.latest_session_summary(synthetic_history(["2026-01-02", "2026-01-03"]))
    assert result["change_usd"] is None
    assert result["change_reason"]


@pytest.mark.parametrize("period,expected", [
    ("1M", date(2024, 2, 29)), ("3M", date(2023, 12, 31)),
    ("6M", date(2023, 9, 30)), ("YTD", date(2024, 1, 1)),
    ("1Y", date(2023, 3, 31)), ("All", date(2022, 1, 3)),
])
def test_quick_ranges_use_calendar_offsets_from_saved_endpoint(period, expected):
    frame = synthetic_history(["2022-01-03", "2024-03-31"])
    assert metrics.quick_date_range(frame, period) == (expected, date(2024, 3, 31))


def test_one_year_range_handles_leap_day():
    frame = synthetic_history(["2022-01-03", "2024-02-29"])
    assert metrics.quick_date_range(frame, "1Y") == (date(2023, 2, 28), date(2024, 2, 29))


@pytest.mark.parametrize("period", ["1M", "3M", "6M", "YTD", "1Y", "All"])
def test_ranges_clip_to_actual_coverage(period):
    frame = synthetic_history(["2026-01-02", "2026-01-05"])
    assert metrics.quick_date_range(frame, period) == (date(2026, 1, 2), date(2026, 1, 5))


@pytest.mark.parametrize("period", ["Custom", "2Y", ""])
def test_custom_or_unknown_range_requires_an_explicit_valid_choice(period):
    with pytest.raises(ValueError):
        metrics.quick_date_range(synthetic_history(["2026-01-02"]), period)


def test_empty_or_mixed_stock_input_is_not_summarized():
    with pytest.raises(ValueError, match="No saved"):
        metrics.latest_session_summary(pd.DataFrame())
    frame = synthetic_history(["2026-01-02", "2026-01-05"])
    frame.loc[1, "Ticker"] = "MSFT"
    with pytest.raises(ValueError, match="one selected stock"):
        metrics.latest_session_summary(frame)


def test_invalid_latest_value_is_not_presented_as_a_card():
    with pytest.raises(ValueError, match="finite and positive"):
        metrics.latest_session_summary(synthetic_history(["2026-01-05"], [np.nan]))
