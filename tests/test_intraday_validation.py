"""Synthetic intraday normalization, revisions and no-filling policy."""

import numpy as np
import pandas as pd
import pytest

from config import intraday as policy
from src.intraday_validation import COLUMNS, OHLCV, empty_bars, normalize_intraday, upsert_bars


NOW = pd.Timestamp("2026-03-09T14:00:00Z")


def bars(timestamps=None):
    times = timestamps or ["2026-03-09T13:30:00Z", "2026-03-09T13:35:00Z", "2026-03-09T13:40:00Z"]
    count = len(times)
    return pd.DataFrame({"Open": [100.] * count, "High": [102.] * count,
                         "Low": [99.] * count, "Close": [101.] * count,
                         "Volume": [1000.] * count}, index=pd.DatetimeIndex(times))


def normalize(raw, now=NOW):
    return normalize_intraday(raw, "AAPL", now, now=now)


def test_normalization_retains_aware_bar_start_end_and_explicit_basis_without_mutation():
    raw = bars()
    original = raw.copy(deep=True)
    frame, quality = normalize(raw)
    pd.testing.assert_frame_equal(raw, original)
    assert list(frame.columns) == COLUMNS
    assert str(frame["Timestamp"].dt.tz) == str(frame["BarEnd"].dt.tz) == "UTC"
    assert frame.iloc[0]["Timestamp"] == pd.Timestamp("2026-03-09T13:30:00Z")
    assert frame.iloc[0]["BarEnd"] == pd.Timestamp("2026-03-09T13:35:00Z")
    assert frame["IsComplete"].all()
    assert set(frame["SessionDate"]) == {"2026-03-09"}
    assert set(frame["PriceBasis"]) == {"provider_unadjusted"}
    assert set(frame["Provider"]) == {policy.PROVIDER}
    assert quality["timestamp_semantics"] == "bar_start"
    assert quality["feed_delay"] == "Delay not verified"
    assert quality["gaps"][0]["missing_elapsed_bar_count"] == 3
    assert len(frame) == len(raw)  # No missing interval is filled.


def test_exchange_timezone_converts_to_utc_without_shifted_wall_clock_assumption():
    raw = bars()
    raw.index = raw.index.tz_convert("America/New_York")
    frame, _ = normalize(raw)
    assert frame.iloc[0]["Timestamp"].hour == 13


def test_current_unfinished_interval_is_explicitly_provisional():
    frame, quality = normalize(bars(), now=pd.Timestamp("2026-03-09T13:42:00Z"))
    assert frame["IsComplete"].tolist() == [True, True, False]
    assert quality["provisional_bars"] == 1
    assert frame.iloc[-1]["BarEnd"] > pd.Timestamp("2026-03-09T13:42:00Z")


def test_duplicate_timestamp_revision_uses_last_response_observation_and_orders():
    raw = bars(["2026-03-09T13:35:00Z", "2026-03-09T13:30:00Z", "2026-03-09T13:30:00Z"])
    raw.iloc[-1, raw.columns.get_loc("Close")] = 101.5
    frame, quality = normalize(raw)
    assert len(frame) == 2 and frame["Timestamp"].is_monotonic_increasing
    assert frame.iloc[0]["Close"] == 101.5
    assert quality["duplicate_revisions"] == 1 and quality["original_timestamp_ordered"] is False


@pytest.mark.parametrize("column,value,reason", [
    ("Open", np.nan, "nonfinite_ohlcv"), ("High", np.inf, "nonfinite_ohlcv"),
    ("Close", 0, "nonpositive_price"), ("Open", -1, "nonpositive_price"),
    ("Volume", -1, "negative_volume"), ("High", 100, "inconsistent_ohlc"),
    ("Low", 101, "inconsistent_ohlc"),
])
def test_invalid_rows_are_excluded_with_reasons_and_never_filled(column, value, reason):
    raw = bars()
    raw.iloc[-1, raw.columns.get_loc(column)] = value
    frame, quality = normalize(raw)
    assert len(frame) == 2 and quality["exclusion_reasons"] == {reason: 1}
    assert np.isfinite(frame[OHLCV].to_numpy()).all()


def test_invalid_latest_duplicate_does_not_restore_an_earlier_valid_revision():
    raw = bars(["2026-03-09T13:30:00Z", "2026-03-09T13:35:00Z", "2026-03-09T13:35:00Z"])
    raw.iloc[-1, raw.columns.get_loc("Close")] = np.nan
    frame, quality = normalize(raw)
    assert len(frame) == 1 and frame.iloc[0]["Timestamp"].minute == 30
    assert quality["duplicate_revisions"] == 1
    assert quality["excluded_rows"] == 1


def test_future_and_off_grid_bars_are_not_accepted_as_current_data():
    raw = bars(["2026-03-09T13:30:00Z", "2026-03-09T13:31:00Z", "2026-03-09T14:05:00Z"])
    frame, quality = normalize(raw)
    assert len(frame) == 1
    assert quality["exclusion_reasons"] == {"off_interval_grid": 1, "future_timestamp": 1}


def test_regular_session_only_rejects_premarket_and_at_close_including_early_close():
    raw = bars(["2026-11-27T14:25:00Z", "2026-11-27T14:30:00Z", "2026-11-27T17:55:00Z", "2026-11-27T18:00:00Z"])
    frame, quality = normalize(raw, now=pd.Timestamp("2026-11-27T20:00:00Z"))
    assert len(frame) == 2 and quality["exclusion_reasons"] == {"outside_regular_session": 2}
    assert frame.iloc[-1]["BarEnd"] == pd.Timestamp("2026-11-27T18:00:00Z")


def test_holiday_bar_cannot_be_presented_as_regular_session():
    with pytest.raises(ValueError, match="outside_regular_session"):
        normalize(bars(["2026-07-03T14:30:00Z"]), now=pd.Timestamp("2026-07-03T18:00:00Z"))


@pytest.mark.parametrize("mutation", ["empty", "missing", "naive", "ticker", "duplicate_columns"])
def test_invalid_response_shapes_fail_explicitly(mutation):
    raw = bars()
    if mutation == "empty":
        raw = raw.iloc[:0]
    elif mutation == "missing":
        raw = raw.drop(columns="Close")
    elif mutation == "naive":
        raw.index = raw.index.tz_localize(None)
    elif mutation == "ticker":
        raw["Ticker"] = "MSFT"
    else:
        raw.columns = ["Open", "High", "Low", "Close", "Close"]
    with pytest.raises(ValueError):
        normalize(raw)


def test_revision_upsert_changes_existing_candle_without_appending_duplicate():
    previous, _ = normalize(bars())
    incoming_raw = bars(["2026-03-09T13:40:00Z", "2026-03-09T13:45:00Z"])
    incoming_raw.iloc[0, incoming_raw.columns.get_loc("Close")] = 101.25
    incoming, _ = normalize(incoming_raw, now=pd.Timestamp("2026-03-09T14:01:00Z"))
    merged, audit = upsert_bars(previous, incoming)
    assert len(merged) == 4 and not merged.duplicated(["Ticker", "Timestamp"]).any()
    assert merged.loc[merged["Timestamp"].eq(pd.Timestamp("2026-03-09T13:40:00Z")), "Close"].item() == 101.25
    assert audit["revised_ohlcv_bars"] == 1 and audit["new_bars"] == 1


def test_older_retrieval_does_not_overwrite_newer_revision():
    newer, _ = normalize(bars(), now=pd.Timestamp("2026-03-09T14:02:00Z"))
    older_raw = bars()
    older_raw["Close"] = 100.5
    older, _ = normalize(older_raw, now=pd.Timestamp("2026-03-09T14:00:00Z"))
    merged, _ = upsert_bars(newer, older)
    assert merged["Close"].eq(101.).all()


def test_empty_prior_cache_is_supported_and_empty_response_cannot_erase_it():
    incoming, _ = normalize(bars())
    first, audit = upsert_bars(empty_bars(), incoming)
    assert len(first) == 3 and audit["new_bars"] == 3
    with pytest.raises(ValueError, match="empty response"):
        upsert_bars(first, empty_bars())


def test_different_ticker_or_price_basis_cannot_be_merged():
    previous, _ = normalize(bars())
    incoming = previous.copy()
    incoming["PriceBasis"] = "adjusted_daily"
    with pytest.raises(ValueError, match="PriceBasis"):
        upsert_bars(previous, incoming)


def test_retention_is_five_recent_actual_sessions():
    timestamps = pd.date_range("2026-03-02", "2026-03-09", freq="B", tz="UTC") + pd.Timedelta(hours=15)
    frame, quality = normalize(bars([t.isoformat() for t in timestamps]), now=pd.Timestamp("2026-03-09T20:00:00Z"))
    assert frame["SessionDate"].nunique() == 5
    assert quality["retention_pruned_rows"] == 1
