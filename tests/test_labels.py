"""Synthetic label examples: expected exchange sessions and strict comparisons."""

import numpy as np
import pandas as pd
import pytest

from src import labels
from src.market_calendar import MarketCalendarError


def synthetic_history(dates=("2024-07-01", "2024-07-02", "2024-07-03"), closes=(100, 110, 105), ticker="AAPL"):
    values = np.asarray(closes, dtype=float)
    return pd.DataFrame({
        "Date": pd.to_datetime(dates), "Ticker": ticker, "Open": values,
        "High": values + 1, "Low": values - 1, "Close": values,
        "Volume": np.full(len(values), 1000.0),
    })


def test_next_expected_session_labels_dates_and_final_na():
    result = labels.generate_labels(synthetic_history())
    assert result.loc[0, "Label"] == 1
    assert result.loc[1, "Label"] == 0
    assert result.loc[:1, "LabelStatus"].eq("labelled").all()
    assert pd.isna(result.loc[2, "Label"])
    assert result.loc[2, "LabelStatus"] == "final_without_target"
    # Independence Day is not a trading session; target after July 3 is July 5.
    assert result.loc[2, "TargetDate"] == pd.Timestamp("2024-07-05")
    assert result.loc[0, "RowId"] == "AAPL:2024-07-01"
    assert str(result["Label"].dtype) == "Int64"
    assert result.loc[0, "CurrentClose"] == 100
    assert result.loc[0, "NextClose"] == 110


def test_early_close_weekend_and_holiday_alignment():
    source = synthetic_history(
        dates=["2024-07-03", "2024-07-05", "2024-07-08"], closes=[100, 101, 102])
    result = labels.generate_labels(source)
    assert result["TargetDate"].tolist() == list(pd.to_datetime(["2024-07-05", "2024-07-08", "2024-07-09"]))
    assert result.loc[:1, "Label"].tolist() == [1, 1]


def test_missing_expected_session_is_never_replaced_with_a_later_row():
    source = synthetic_history(dates=["2024-07-01", "2024-07-03", "2024-07-05"], closes=[100, 130, 120])
    result = labels.generate_labels(source)
    assert result.loc[0, "TargetDate"] == pd.Timestamp("2024-07-02")
    assert pd.isna(result.loc[0, "NextClose"])
    assert pd.isna(result.loc[0, "Label"])
    assert result.loc[0, "LabelStatus"] == "missing_next_session"
    assert result.loc[1, "Label"] == 0


def test_equal_close_excluded_but_small_full_precision_change_kept():
    higher = np.nextafter(100.0, np.inf)
    source = synthetic_history(closes=[100, 100, higher])
    result = labels.generate_labels(source)
    assert pd.isna(result.loc[0, "Label"])
    assert result.loc[0, "LabelStatus"] == "equal_close"
    assert result.loc[1, "Label"] == 1
    assert result.loc[1, "NextClose"] == higher


@pytest.mark.parametrize("bad", [np.nan, np.inf, -np.inf, 0, -1])
def test_invalid_current_or_target_is_not_bearish(bad):
    source = synthetic_history(closes=[100, bad, 110])
    result = labels.generate_labels(source)
    assert pd.isna(result.loc[0, "Label"])
    assert result.loc[0, "LabelStatus"] == "invalid_target_close"
    assert pd.isna(result.loc[1, "Label"])
    assert result.loc[1, "LabelStatus"] == "invalid_current_close"
    assert pd.isna(result.loc[2, "Label"])


def test_ticker_isolation_sorting_and_input_preservation():
    source = pd.concat([
        synthetic_history(closes=[110, 100, 90], ticker="MSFT").iloc[::-1],
        synthetic_history().iloc[::-1],
    ], ignore_index=True)
    before = source.copy(deep=True)
    result = labels.generate_labels(source)
    pd.testing.assert_frame_equal(source, before)
    assert result[result["Ticker"].eq("AAPL")]["Label"].iloc[:2].tolist() == [1, 0]
    assert result[result["Ticker"].eq("MSFT")]["Label"].iloc[:2].tolist() == [0, 0]
    assert result.groupby("Ticker")["Label"].last().tolist() == [0, 0]
    assert result.groupby("Ticker").tail(1)["Label"].isna().all()
    assert result["RowId"].is_unique


def test_research_endpoint_cannot_obtain_a_label_from_monitoring_data():
    research = synthetic_history(dates=["2025-12-30", "2025-12-31"], closes=[100, 101])
    result = labels.generate_labels(research)
    assert result.iloc[-1]["TargetDate"] == pd.Timestamp("2026-01-02")
    assert pd.isna(result.iloc[-1]["NextClose"])
    assert pd.isna(result.iloc[-1]["Label"])
    assert result.iloc[-1]["LabelStatus"] == "final_without_target"


def test_exchange_timezone_keys_and_ambiguous_input_rejection():
    source = synthetic_history(dates=["2024-07-02 00:30:00+00:00", "2024-07-03 00:30:00+00:00"], closes=[100, 101])
    result = labels.generate_labels(source)
    assert result.loc[0, "Date"] == pd.Timestamp("2024-07-01")
    assert result.loc[0, "TargetDate"] == pd.Timestamp("2024-07-02")
    with pytest.raises(ValueError, match="Duplicate ticker/date"):
        labels.generate_labels(pd.concat([source, source]))


def test_unexpected_non_session_date_and_calendar_failure_fail_closed(monkeypatch):
    source = synthetic_history(dates=["2024-07-06"], closes=[100])
    with pytest.raises(MarketCalendarError, match="next expected"):
        labels.generate_labels(source)
    def broken_calendar(*args):
        raise MarketCalendarError("Synthetic calendar unavailable")
    monkeypatch.setattr(labels, "expected_sessions", broken_calendar)
    with pytest.raises(MarketCalendarError, match="unavailable"):
        labels.generate_labels(synthetic_history())


def test_empty_labels_have_nullable_integer_schema_and_no_rows():
    result = labels.generate_labels(synthetic_history(dates=[], closes=[]))
    assert result.empty
    assert result.columns.tolist() == labels.LABEL_COLUMNS
    assert str(result["Label"].dtype) == "Int64"
