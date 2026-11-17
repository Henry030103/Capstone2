"""Synthetic fixtures only: independent numerical examples and causal safeguards."""

from datetime import date
from math import sqrt

import numpy as np
import pandas as pd
import pytest

from config.features import FEATURE_COLUMNS, MIN_HISTORY_SESSIONS
from src import features
from src.market_calendar import MarketCalendarError, expected_sessions


def synthetic_history(count=85, *, ticker="AAPL", closes=None, dates=None):
    """Clearly synthetic daily bars; never persisted as downloaded market data."""
    if closes is None:
        closes = 100.0 + np.arange(count, dtype=float)
    else:
        closes = np.asarray(closes, dtype=float)
        count = len(closes)
    if dates is None:
        dates = expected_sessions(date(2023, 1, 3), date(2024, 12, 31))[:count]
    return pd.DataFrame({
        "Date": pd.to_datetime(dates), "Ticker": ticker,
        "Open": closes, "High": closes + 1.0,
        "Low": closes - 1.0, "Close": closes,
        "Volume": 1000.0 + np.arange(count) * 10.0,
    })


def test_exact_ten_features_and_independent_fraction_examples():
    source = synthetic_history(closes=[10, 11, 12, 13, 14, 15] + list(range(16, 36)))
    source["Volume"] = np.arange(1, len(source) + 1) * 100
    result = features.compute_features(source)
    assert len(FEATURE_COLUMNS) == 10
    assert result.loc[1, "return_1d"] == pytest.approx(0.1)
    assert result.loc[0, "price_range"] == pytest.approx(0.2)
    assert result.loc[1, "volume_change"] == pytest.approx(1.0)
    # Closes 10..14 have mean 12; observation 5 is 14.
    assert result.loc[4, "SMA5"] == pytest.approx(12)
    assert result.loc[4, "sma5_distance"] == pytest.approx(1 / 6)
    assert result.loc[5, "momentum_5d"] == pytest.approx(0.5)
    # 10..29 have population variance (20**2 - 1)/12 = 33.25.
    assert result.loc[19, "SMA20"] == pytest.approx(19.5)
    assert result.loc[19, "sma20_distance"] == pytest.approx(9.5 / 19.5)
    lower = 19.5 - 2 * sqrt(33.25)
    assert result.loc[19, "bb_position"] == pytest.approx((29 - lower) / (4 * sqrt(33.25)))


def test_full_window_minimums_and_population_return_volatility():
    # Alternate exactly +100%, -50%; first ten returns have mean .25, std .75.
    result = features.compute_features(synthetic_history(closes=[10, 20] * 15))
    assert result.loc[:9, "volatility_10d"].isna().all()
    assert result.loc[10, "volatility_10d"] == pytest.approx(0.75)
    assert result.loc[:3, "SMA5"].isna().all()
    assert result.loc[:18, "SMA20"].isna().all()
    assert result.loc[:24, "macd"].isna().all()


def test_ema_seed_and_macd_match_closed_form_step_response():
    source = synthetic_history(closes=[10] + [20] * 39)
    result = features.compute_features(source)
    # A step after the seed has EMA_n = 20 - 10*(1-alpha)^n.
    expected12 = 20 - 10 * (11 / 13) ** 25
    expected26 = 20 - 10 * (25 / 27) ** 25
    assert result.loc[25, "EMA12"] == pytest.approx(expected12)
    assert result.loc[25, "EMA26"] == pytest.approx(expected26)
    assert result.loc[25, "macd"] == pytest.approx(expected12 - expected26)
    assert result.loc[:10, "EMA12"].isna().all()
    assert result.loc[11, "EMA12"] == pytest.approx(20 - 10 * (11 / 13) ** 11)


def test_wilder_rsi_textbook_seed_and_following_values():
    # Wilder worked example: first averages are .2385714286 and .1.
    closes = [44.34, 44.09, 44.15, 43.61, 44.33, 44.83, 45.10, 45.42,
              45.84, 46.08, 45.89, 46.03, 45.61, 46.28, 46.28, 46.00,
              46.03, 46.41, 46.22, 45.64, 46.21]
    result = features.compute_features(synthetic_history(closes=closes))
    assert result.loc[:13, "rsi14"].isna().all()
    assert result.loc[14, "rsi14"] == pytest.approx(70.46413502109705)
    assert result.loc[15, "rsi14"] == pytest.approx(66.24961855355505)
    assert result.loc[16, "rsi14"] == pytest.approx(66.48094183471265)


@pytest.mark.parametrize("closes, expected", [
    (np.arange(100, 120), 100.0),
    (np.arange(120, 100, -1), 0.0),
    (np.full(20, 100.0), 50.0),
])
def test_rsi_rising_falling_and_flat_edges(closes, expected):
    result = features.compute_features(synthetic_history(closes=closes))
    assert result.loc[14:, "rsi14"].eq(expected).all()


def test_zero_denominators_and_unclipped_bollinger_position():
    source = synthetic_history(closes=[100] * 25 + [200] + list(range(201, 266)))
    source.loc[63, "Volume"] = 0
    result = features.compute_features(source)
    assert result.loc[19:24, "bb_position"].isna().all()
    assert result.loc[25, "bb_position"] > 1
    assert result.loc[63, "volume_change"] == -1
    assert pd.isna(result.loc[64, "volume_change"])
    assert not result.loc[64, "FeatureEligible"]
    assert "undefined:volume_change" in result.loc[64, "FeatureIssues"]
    assert result.loc[65, "FeatureEligible"]
    assert not np.isinf(result[list(FEATURE_COLUMNS)].to_numpy()).any()


def test_warmup_keeps_early_values_and_final_unlabelled_feature_row():
    result = features.compute_features(synthetic_history())
    assert result["Warmup"].sum() == MIN_HISTORY_SESSIONS - 1
    assert result.loc[1, "return_1d"] > 0
    assert not result.loc[58, "FeatureEligible"]
    assert result.loc[59:, "FeatureEligible"].all()
    assert result.iloc[-1]["FeatureEligible"]
    assert result["HistoryCount"].tolist() == list(range(1, 86))


def test_ticker_isolation_sorting_unique_keys_and_input_immutability():
    apple = synthetic_history(70)
    microsoft = synthetic_history(70, ticker="MSFT", closes=np.arange(300, 370))
    source = pd.concat([microsoft.iloc[::-1], apple.iloc[::-1]], ignore_index=True)
    before = source.copy(deep=True)
    result = features.compute_features(source)
    pd.testing.assert_frame_equal(source, before)
    expected = features.compute_features(apple)
    actual = result[result["Ticker"].eq("AAPL")].reset_index(drop=True)
    pd.testing.assert_frame_equal(expected, actual)
    assert result.groupby("Ticker")["return_1d"].first().loc["MSFT"] == pytest.approx(1 / 300)
    assert not result.duplicated(["Ticker", "Date"]).any()
    assert result.equals(result.sort_values(["Ticker", "Date"]).reset_index(drop=True))


def test_missing_expected_session_resets_all_state_and_sixty_day_history():
    source = synthetic_history(145).drop(index=70).reset_index(drop=True)
    result = features.compute_features(source)
    restart = result.iloc[70]
    assert restart["GapBefore"]
    assert restart["HistoryCount"] == 1
    assert restart["SegmentId"] == 2
    assert pd.isna(restart["return_1d"])
    assert pd.isna(restart["volume_change"])
    assert pd.isna(restart["EMA12"])
    assert pd.isna(restart["rsi14"])
    assert result.loc[70:128, "Warmup"].all()
    assert result.loc[129, "FeatureEligible"]


def test_weekends_holidays_and_early_close_are_consecutive_sessions():
    dates = ["2024-07-03", "2024-07-05", "2024-07-08"]
    result = features.compute_features(synthetic_history(closes=[100, 110, 121], dates=dates))
    assert result["SegmentId"].eq(1).all()
    assert not result["GapBefore"].any()
    assert result.loc[1:, "return_1d"].tolist() == pytest.approx([0.1, 0.1])


@pytest.mark.parametrize("column, value, reason", [
    ("Close", np.nan, "missing_or_nonfinite_ohlc"),
    ("High", np.inf, "missing_or_nonfinite_ohlc"),
    ("Close", 0, "nonpositive_ohlc"),
    ("Volume", -1, "negative_volume"),
    ("Volume", np.inf, "missing_or_nonfinite_volume"),
    ("High", 1, "high_below_ohlc"),
    ("Low", 1000, "low_above_ohlc"),
    ("Open", "unparseable", "missing_or_nonfinite_ohlc"),
])
def test_invalid_records_are_retained_and_break_indicator_state(column, value, reason):
    source = synthetic_history(140)
    if isinstance(value, str):
        source[column] = source[column].astype(object)
    source.loc[70, column] = value
    result = features.compute_features(source)
    assert len(result) == len(source)
    assert not result.loc[70, "InputValid"]
    assert result.loc[70, list(FEATURE_COLUMNS)].isna().all()
    assert reason in result.loc[70, "FeatureIssues"]
    assert result.loc[71, "HistoryCount"] == 1
    assert pd.isna(result.loc[71, "return_1d"])
    assert "restart_after_invalid_input" in result.loc[71, "FeatureIssues"]


def test_small_ohlc_rounding_tolerance_is_not_a_substantive_override():
    source = synthetic_history(3)
    source.loc[0, "High"] = source.loc[0, "Close"] - 1e-9
    source.loc[1, "High"] = source.loc[1, "Close"] - 0.001
    result = features.compute_features(source)
    assert result.loc[0, "InputValid"]
    assert not result.loc[1, "InputValid"]


def test_non_session_row_is_invalid_and_does_not_bridge_indicator_state():
    source = synthetic_history(closes=[100, 101, 102], dates=["2024-07-05", "2024-07-06", "2024-07-08"])
    result = features.compute_features(source)
    assert not result.loc[1, "InputValid"]
    assert "unexpected_non_session_date" in result.loc[1, "FeatureIssues"]
    assert result.loc[2, "HistoryCount"] == 1
    assert not result.loc[2, "GapBefore"]


def test_timezone_handling_preserves_exchange_trading_date():
    source = synthetic_history(2, dates=["2024-07-02 00:30:00+00:00", "2024-07-03 00:30:00+00:00"])
    result = features.compute_features(source)
    assert result["Date"].tolist() == [pd.Timestamp("2024-07-01"), pd.Timestamp("2024-07-02")]
    assert result["Date"].dt.tz is None
    assert result.loc[1, "HistoryCount"] == 2


def test_future_append_and_future_alteration_cannot_change_past_features():
    source = synthetic_history(120)
    past = features.compute_features(source.iloc[:80])
    appended = features.compute_features(source).iloc[:80].reset_index(drop=True)
    changed = source.copy(deep=True)
    changed.loc[80:, ["Open", "High", "Low", "Close"]] *= 3.7
    changed.loc[80:, "Volume"] *= 9
    altered = features.compute_features(changed).iloc[:80].reset_index(drop=True)
    pd.testing.assert_frame_equal(past, appended, check_exact=True)
    pd.testing.assert_frame_equal(past, altered, check_exact=True)


def test_additional_future_columns_cannot_become_feature_inputs():
    source = synthetic_history(70)
    source["NextClose"] = 9999
    source["Label"] = 1
    result = features.compute_features(source)
    assert "NextClose" not in result
    assert "Label" not in result
    assert all(column in result for column in FEATURE_COLUMNS)


def test_ambiguous_keys_and_columns_rejected_and_calendar_fails_closed(monkeypatch):
    source = synthetic_history(2)
    with pytest.raises(ValueError, match="Duplicate ticker/date"):
        features.compute_features(pd.concat([source, source]))
    with pytest.raises(ValueError, match="duplicate column"):
        features.compute_features(pd.concat([source, source[["Close"]]], axis=1))
    with pytest.raises(ValueError, match="Missing cleaned input"):
        features.compute_features(source.drop(columns="Volume"))
    def broken_calendar(*args):
        raise MarketCalendarError("Synthetic unavailable calendar")
    monkeypatch.setattr(features, "expected_sessions", broken_calendar)
    with pytest.raises(MarketCalendarError, match="unavailable"):
        features.compute_features(source)


def test_empty_data_returns_complete_schema_without_fabricated_rows():
    result = features.compute_features(synthetic_history(0))
    assert result.empty
    assert all(column in result for column in (*FEATURE_COLUMNS, *features.SUPPORT_COLUMNS, *features.AUDIT_COLUMNS))
