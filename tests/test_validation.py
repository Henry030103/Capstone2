"""Clearly synthetic prices used only to exercise validation safeguards."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from src import validation
from src.market_calendar import MarketCalendarError


def synthetic_history(days=("2024-07-01", "2024-07-02", "2024-07-03")):
    return pd.DataFrame(
        {"Open": [100.0] * len(days), "High": [102.0] * len(days),
         "Low": [99.0] * len(days), "Close": [101.0] * len(days),
         "Volume": [1000] * len(days)},
        index=pd.DatetimeIndex(days, name="Date"),
    )


def clean(raw, start=date(2024, 7, 1), end=date(2024, 7, 3), completed=date(2024, 7, 3)):
    return validation.clean_history(raw, "AAPL", start, end, latest_completed=completed)


@pytest.mark.parametrize("ticker_first", [False, True])
def test_multi_level_columns_select_only_the_requested_ticker(ticker_first):
    raw = synthetic_history()
    other = raw * 5
    multi = pd.concat({"AAPL": raw, "MSFT": other}, axis=1)
    if not ticker_first:
        multi = multi.swaplevel(axis=1)
    result = validation.normalize_yfinance(multi, "AAPL")
    assert result["Close"].tolist() == [101.0] * 3
    assert result["Ticker"].unique().tolist() == ["AAPL"]
    with pytest.raises(validation.NormalizationError):
        validation.normalize_yfinance(multi, "NVDA")


def test_normalization_does_not_mutate_original_and_rejects_ambiguous_schema():
    raw = synthetic_history()
    before = raw.copy(deep=True)
    validation.normalize_yfinance(raw, "AAPL")
    pd.testing.assert_frame_equal(raw, before)
    ambiguous = pd.concat([raw, raw[["Close"]]], axis=1)
    with pytest.raises(validation.NormalizationError, match="duplicate"):
        validation.normalize_yfinance(ambiguous, "AAPL")
    missing = raw.drop(columns="Volume")
    assert clean(missing).report["status"] == "failed"


def test_flat_date_and_ticker_columns_and_wrong_ticker():
    raw = synthetic_history().reset_index()
    raw["Ticker"] = "AAPL"
    assert len(validation.normalize_yfinance(raw, "AAPL")) == 3
    raw.loc[1, "Ticker"] = "MSFT"
    with pytest.raises(validation.NormalizationError, match="match"):
        validation.normalize_yfinance(raw, "AAPL")


def test_timezone_conversion_preserves_new_york_exchange_date():
    raw = synthetic_history(("2024-07-01",))
    raw.index = pd.DatetimeIndex(["2024-07-02 00:30:00"], tz="UTC", name="Date")
    normalized = validation.normalize_yfinance(raw, "AAPL")
    assert normalized.iloc[0]["Date"] == pd.Timestamp("2024-07-01")
    raw.index = pd.DatetimeIndex(["2024-07-01"], tz="America/New_York", name="Date")
    assert validation.normalize_yfinance(raw, "AAPL").iloc[0]["Date"] == pd.Timestamp("2024-07-01")
    raw.index = pd.DatetimeIndex(["2024-07-01"], name="Date")
    assert validation.normalize_yfinance(raw, "AAPL").iloc[0]["Date"] == pd.Timestamp("2024-07-01")


@pytest.mark.parametrize("field,value,reason", [
    ("Open", None, "missing_or_nonnumeric_open"),
    ("High", np.inf, "non_finite_high"),
    ("Low", -np.inf, "non_finite_low"),
    ("Close", 0, "nonpositive_close"),
    ("Volume", -1, "negative_volume"),
    ("High", 98, "high_below_open_close_or_low"),
    ("Low", 103, "low_above_open_close_or_high"),
    ("Open", "not-a-price", "missing_or_nonnumeric_open"),
])
def test_missing_nonfinite_and_invalid_records_are_quarantined(field, value, reason):
    raw = synthetic_history()
    if isinstance(value, str):
        raw[field] = raw[field].astype(object)
    raw.loc[pd.Timestamp("2024-07-02"), field] = value
    result = clean(raw)
    assert result.report["cleaned_row_count"] == 2
    assert result.report["quarantined_row_count"] == 1
    assert reason in result.quarantine.iloc[0]["Reason"]
    assert result.report["missing_expected_sessions"] == ["2024-07-02"]


def test_exact_duplicates_removed_and_all_conflicting_records_quarantined():
    raw = synthetic_history()
    conflicting = raw.iloc[[1]].copy()
    conflicting["Close"] = 100.5
    mixed = pd.concat([raw.iloc[[2]], raw.iloc[[0]], raw.iloc[[0]], raw.iloc[[1]], conflicting])
    result = clean(mixed)
    assert result.report["exact_duplicate_count"] == 1
    assert result.report["conflicting_duplicate_count"] == 2
    assert result.report["conflicting_duplicate_key_count"] == 1
    assert result.clean["Date"].dt.strftime("%Y-%m-%d").tolist() == ["2024-07-01", "2024-07-03"]
    assert result.clean[["Ticker", "Date"]].duplicated().sum() == 0
    assert len(result.clean) + len(result.quarantine) + result.report["exact_duplicate_count"] == len(mixed)


def test_exact_missing_value_duplicates_reconcile_with_original_row_count():
    raw = synthetic_history()
    raw.loc[pd.Timestamp("2024-07-02"), "Open"] = np.nan
    duplicated = pd.concat([raw, raw.iloc[[1]]])
    result = clean(duplicated)
    assert result.report["missing_values"]["Open"] == 2
    assert result.report["non_finite_values"]["Open"] == 2
    assert result.report["exact_duplicate_count"] == 1
    assert result.report["quarantined_row_count"] == 1
    assert len(result.clean) + len(result.quarantine) + result.report["exact_duplicate_count"] == len(duplicated)


def test_different_invalid_values_are_not_misreported_as_exact_duplicates():
    raw = synthetic_history()
    raw["Close"] = raw["Close"].astype(object)
    raw.loc[pd.Timestamp("2024-07-02"), "Close"] = "bad-a"
    conflicting = raw.iloc[[1]].copy()
    conflicting["Close"] = "bad-b"
    result = clean(pd.concat([raw, conflicting]))
    assert result.report["exact_duplicate_count"] == 0
    assert result.report["conflicting_duplicate_count"] == 2
    assert result.report["quarantined_row_count"] == 2


def test_holidays_weekends_and_incomplete_sessions_are_excluded():
    raw = synthetic_history(("2024-07-03", "2024-07-04", "2024-07-05", "2024-07-06", "2024-07-08"))
    result = clean(raw, date(2024, 7, 3), date(2024, 7, 8), date(2024, 7, 5))
    assert result.clean["Date"].dt.strftime("%Y-%m-%d").tolist() == ["2024-07-03", "2024-07-05"]
    assert result.report["unexpected_dates"] == ["2024-07-04", "2024-07-06"]
    assert result.report["missing_expected_sessions"] == []
    assert "2024-07-08" in result.report["incomplete_session_dates"]


def test_zero_volume_and_unusual_moves_are_warnings_not_deleted():
    raw = synthetic_history()
    raw.loc[pd.Timestamp("2024-07-02"), "Volume"] = 0
    raw.loc[pd.Timestamp("2024-07-03"), ["Open", "High", "Low", "Close"]] = [150, 152, 149, 151]
    result = clean(raw)
    assert len(result.clean) == 3
    assert result.report["status"] == "usable_with_warnings"
    assert result.report["zero_volume_dates"] == ["2024-07-02"]
    assert result.report["unusual_movements"][0]["date"] == "2024-07-03"


def test_tolerance_accepts_roundoff_but_rejects_substantive_ohlc_errors():
    raw = synthetic_history()
    raw.loc[pd.Timestamp("2024-07-01"), "High"] = 101 - 1e-8
    raw.loc[pd.Timestamp("2024-07-02"), "High"] = 101 - 0.01
    result = clean(raw)
    assert pd.Timestamp("2024-07-01") in set(result.clean["Date"])
    assert pd.Timestamp("2024-07-02") not in set(result.clean["Date"])


def test_empty_response_and_bad_dates_fail_without_inventing_observations():
    empty = synthetic_history().iloc[:0]
    assert clean(empty).report["status"] == "failed"
    bad = synthetic_history().reset_index()
    bad["Date"] = ["bad", None, 42]
    result = clean(bad)
    assert result.clean.empty
    assert result.report["missing_values"]["Date"] == 3


def test_calendar_failure_accepts_no_records(monkeypatch):
    def unavailable(*args):
        raise MarketCalendarError("synthetic outage")
    monkeypatch.setattr(validation, "expected_sessions", unavailable)
    result = clean(synthetic_history())
    assert result.clean.empty
    assert result.report["status"] == "failed"
    assert "Calendar validation failed" in result.report["blocking_issues"][0]


def test_out_of_range_rows_excluded_and_final_valid_observation_preserved():
    raw = synthetic_history(("2024-06-28", "2024-07-01", "2024-07-02", "2024-07-03"))
    result = clean(raw)
    assert result.report["outside_requested_dates"] == ["2024-06-28"]
    assert result.report["first_date"] == "2024-07-01"
    assert result.report["last_date"] == "2024-07-03"
    assert len(result.clean) == 3
