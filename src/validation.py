"""Structural normalization and auditable daily OHLCV validation.

These functions never download, fill, interpolate, round or create prices.
Aware timestamps are instants converted to America/New_York before extracting
the exchange date. Naive daily dates already identify the trading date.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any

import numpy as np
import pandas as pd

from src.market_calendar import (
    MARKET_TIMEZONE,
    MarketCalendarError,
    expected_sessions,
    latest_completed_session,
)


CLEAN_COLUMNS = ["Date", "Ticker", "Open", "High", "Low", "Close", "Volume"]
NUMERIC_COLUMNS = ["Open", "High", "Low", "Close", "Volume"]
PRICE_COLUMNS = ["Open", "High", "Low", "Close"]
OHLC_ABSOLUTE_TOLERANCE = 1e-8
OHLC_RELATIVE_TOLERANCE = 1e-9
UNUSUAL_MOVEMENT_THRESHOLD = 0.30


class NormalizationError(ValueError):
    """A provider response cannot be unambiguously mapped to the requested stock."""


@dataclass
class ValidationResult:
    clean: pd.DataFrame
    quarantine: pd.DataFrame
    report: dict[str, Any]


def _empty_clean() -> pd.DataFrame:
    return pd.DataFrame(
        {"Date": pd.Series(dtype="datetime64[ns]"), "Ticker": pd.Series(dtype="str"),
         **{field: pd.Series(dtype="float64") for field in NUMERIC_COLUMNS}}
    )[CLEAN_COLUMNS]


def _exchange_date(value: Any) -> pd.Timestamp:
    # Numeric labels are not accepted as nanoseconds since 1970.
    if value is None or isinstance(value, (int, float, np.integer, np.floating, bool)):
        return pd.NaT
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp):
            return pd.NaT
        if stamp.tzinfo is not None:
            stamp = stamp.tz_convert(MARKET_TIMEZONE)
        return pd.Timestamp(stamp.date())
    except (TypeError, ValueError, OverflowError):
        return pd.NaT


def normalize_yfinance(raw: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Select one ticker safely from flat or either-order multi-level columns.

    Multi-level price columns must explicitly contain the requested ticker.
    Missing, duplicate or ambiguous required columns are blocking errors. A
    separately supplied Ticker column must agree with the requested ticker.
    The returned frame is a new object; the original response is unchanged.
    """
    if not isinstance(raw, pd.DataFrame):
        raise NormalizationError("The provider response is not a pandas DataFrame.")
    ticker = str(ticker).strip().upper()
    if not ticker:
        raise NormalizationError("A requested ticker is required.")
    if raw.columns.has_duplicates:
        raise NormalizationError("The provider response has duplicate column labels.")
    selected: dict[str, Any] = {}
    multi = isinstance(raw.columns, pd.MultiIndex)
    for field in NUMERIC_COLUMNS:
        if multi:
            matches = [column for column in raw.columns
                       if field.lower() in [str(part).strip().lower() for part in column]
                       and ticker in [str(part).strip().upper() for part in column]]
        else:
            matches = [column for column in raw.columns if str(column).strip().lower() == field.lower()]
        if len(matches) != 1:
            raise NormalizationError(
                f"Expected exactly one {field} column for {ticker}; found {len(matches)}."
            )
        selected[field] = matches[0]

    def field_columns(name: str) -> list[Any]:
        if multi:
            return [column for column in raw.columns
                    if name.lower() in [str(part).strip().lower() for part in column]
                    and all(str(part).strip().lower() in (name.lower(), "", ticker.lower()) for part in column)]
        return [column for column in raw.columns if str(column).strip().lower() == name.lower()]

    date_columns = field_columns("Date") + field_columns("Datetime")
    if len(date_columns) > 1:
        raise NormalizationError("The provider response has ambiguous trading-date columns.")
    if date_columns:
        dates = list(raw[date_columns[0]])
    elif isinstance(raw.index, pd.DatetimeIndex) or (
        not isinstance(raw.index, (pd.RangeIndex, pd.MultiIndex))
        and str(raw.index.name).lower() in ("date", "datetime")
    ):
        dates = list(raw.index)
    else:
        raise NormalizationError("The provider response has no identifiable daily trading dates.")

    ticker_columns = field_columns("Ticker")
    if len(ticker_columns) > 1:
        raise NormalizationError("The provider response has ambiguous ticker columns.")
    if ticker_columns:
        supplied = raw[ticker_columns[0]].astype("string").str.strip().str.upper()
        if supplied.isna().any() or not supplied.eq(ticker).all():
            raise NormalizationError("Ticker values do not all match the requested stock.")
    normalized = pd.DataFrame({
        "Date": pd.to_datetime([_exchange_date(value) for value in dates]),
        "Ticker": [ticker] * len(raw),
        **{field: raw[column].to_numpy(copy=True) for field, column in selected.items()},
    })
    normalized = normalized[CLEAN_COLUMNS]
    # Preserve duplicate identity before coercion: two different invalid strings
    # must not become "exact duplicates" merely because both convert to NaN.
    source_records = pd.DataFrame({
        "Date": dates,
        **{field: raw[column].to_numpy(copy=True) for field, column in selected.items()},
    })
    normalized.attrs["_source_exact_duplicate_mask"] = source_records.duplicated(keep="first").tolist()
    return normalized


def _initial_report(ticker: str, original_count: int, start: date, end: date) -> dict[str, Any]:
    return {
        "ticker": ticker, "status": "failed", "original_row_count": original_count,
        "cleaned_row_count": 0, "first_date": None, "last_date": None,
        "requested_start": start.isoformat(), "requested_end_inclusive": end.isoformat(),
        "missing_values": {}, "non_finite_values": {}, "numeric_conversion_failures": {},
        "exact_duplicate_count": 0, "conflicting_duplicate_count": 0,
        "conflicting_duplicate_key_count": 0, "invalid_row_count": 0,
        "quarantined_row_count": 0, "invalid_reasons": {},
        "missing_expected_sessions": [], "unexpected_dates": [],
        "outside_requested_dates": [], "incomplete_session_dates": [],
        "zero_volume_dates": [], "unusual_movements": [], "warnings": [],
        "blocking_issues": [], "unresolved_issues": [],
        "ohlc_tolerance": {"absolute": OHLC_ABSOLUTE_TOLERANCE,
                           "relative": OHLC_RELATIVE_TOLERANCE},
        "unusual_movement_threshold": UNUSUAL_MOVEMENT_THRESHOLD,
        "date_interpretation": "Exchange dates in America/New_York; naive daily labels preserved.",
        "non_finite_definition": "NaN and positive/negative infinity; missing-value counts overlap.",
    }


def clean_history(
    raw: pd.DataFrame,
    ticker: str,
    start: date,
    end: date,
    latest_completed: date | None = None,
) -> ValidationResult:
    """Validate one daily history and return clean data, exclusions and report.

    Exact duplicate extras are removed deterministically, keeping their first
    occurrence. All rows sharing a conflicting ticker/date key are quarantined.
    Numeric conversion failures, missing/non-finite values, nonpositive prices,
    negative volume, inconsistent OHLC, non-sessions, unfinished sessions and
    out-of-request dates are excluded. Zero volume, missing sessions and moves
    larger than 30% remain review warnings. No rolling-window rows are removed.

    OHLC comparisons allow only ``1e-8 + 1e-9 * max(abs(a), abs(b))`` to cover
    floating-point rounding; this does not repair or change provider values.
    """
    ticker = str(ticker).strip().upper()
    original_count = len(raw) if isinstance(raw, pd.DataFrame) else 0
    report = _initial_report(ticker, original_count, start, end)
    try:
        if start > end:
            raise NormalizationError("The requested start date is after the end date.")
        frame = normalize_yfinance(raw, ticker)
    except (NormalizationError, TypeError, ValueError) as exc:
        report["blocking_issues"].append(str(exc))
        report["invalid_row_count"] = original_count
        report["quarantined_row_count"] = original_count
        report["invalid_reasons"] = {"normalization_failed": original_count} if original_count else {}
        report["unresolved_issues"] = list(report["blocking_issues"])
        quarantine = pd.DataFrame({"SourceRow": range(original_count), "Reason": ["normalization_failed"] * original_count})
        return ValidationResult(_empty_clean(), quarantine, report)

    try:
        completed = latest_completed if latest_completed is not None else latest_completed_session()
        all_sessions = set(expected_sessions(start, end))
        expected = {day for day in all_sessions if day <= completed}
        report["latest_completed_session_bound"] = completed.isoformat()
    except (MarketCalendarError, ValueError, TypeError) as exc:
        message = f"Calendar validation failed; no records accepted: {exc}"
        report["blocking_issues"].append(message)
        report["quarantined_row_count"] = len(frame)
        report["invalid_row_count"] = len(frame)
        report["invalid_reasons"] = {"calendar_unavailable": len(frame)} if len(frame) else {}
        report["unresolved_issues"] = list(report["blocking_issues"])
        quarantine = frame.copy()
        quarantine["Reason"] = "calendar_unavailable"
        return ValidationResult(_empty_clean(), quarantine, report)

    source_exact_duplicates = np.asarray(frame.attrs.pop("_source_exact_duplicate_mask"), dtype=bool)
    frame["SourceRow"] = np.arange(len(frame))
    report["missing_values"]["Date"] = int(frame["Date"].isna().sum())
    report["missing_values"]["Ticker"] = 0
    for field in NUMERIC_COLUMNS:
        source = frame[field]
        converted = pd.to_numeric(source, errors="coerce")
        report["numeric_conversion_failures"][field] = int((source.notna() & converted.isna()).sum())
        frame[field] = converted
        report["missing_values"][field] = int(converted.isna().sum())
        report["non_finite_values"][field] = int((~np.isfinite(converted.to_numpy(dtype="float64", na_value=np.nan))).sum())

    exact_extra = frame.duplicated(subset=CLEAN_COLUMNS, keep="first") & source_exact_duplicates
    report["exact_duplicate_count"] = int(exact_extra.sum())
    frame = frame.loc[~exact_extra].reset_index(drop=True)
    reasons: list[list[str]] = [[] for _ in range(len(frame))]

    def mark(mask: Any, reason: str) -> None:
        for position in np.flatnonzero(np.asarray(mask, dtype=bool)):
            reasons[int(position)].append(reason)

    mark(frame["Date"].isna(), "invalid_or_missing_date")
    for field in NUMERIC_COLUMNS:
        values = frame[field].to_numpy(dtype="float64", na_value=np.nan)
        mark(np.isnan(values), f"missing_or_nonnumeric_{field.lower()}")
        mark(np.isinf(values), f"non_finite_{field.lower()}")
        if field in PRICE_COLUMNS:
            mark(np.isfinite(values) & (values <= 0), f"nonpositive_{field.lower()}")
        else:
            mark(np.isfinite(values) & (values < 0), "negative_volume")

    prices = frame[PRICE_COLUMNS].to_numpy(dtype="float64", na_value=np.nan)
    finite_prices = np.isfinite(prices).all(axis=1)
    high = frame["High"].to_numpy(dtype="float64", na_value=np.nan)
    low = frame["Low"].to_numpy(dtype="float64", na_value=np.nan)
    high_reference = frame[["Open", "Close", "Low"]].to_numpy(dtype="float64", na_value=np.nan).max(axis=1)
    low_reference = frame[["Open", "Close", "High"]].to_numpy(dtype="float64", na_value=np.nan).min(axis=1)
    high_slack = OHLC_ABSOLUTE_TOLERANCE + OHLC_RELATIVE_TOLERANCE * np.maximum(np.abs(high), np.abs(high_reference))
    low_slack = OHLC_ABSOLUTE_TOLERANCE + OHLC_RELATIVE_TOLERANCE * np.maximum(np.abs(low), np.abs(low_reference))
    mark(finite_prices & (high < high_reference - high_slack), "high_below_open_close_or_low")
    mark(finite_prices & (low > low_reference + low_slack), "low_above_open_close_or_high")

    conflicts = frame["Date"].notna() & frame.duplicated(subset=["Ticker", "Date"], keep=False)
    report["conflicting_duplicate_count"] = int(conflicts.sum())
    report["conflicting_duplicate_key_count"] = int(frame.loc[conflicts, ["Ticker", "Date"]].drop_duplicates().shape[0])
    mark(conflicts, "conflicting_duplicate")
    unexpected, outside, incomplete = set(), set(), set()
    for position, stamp in enumerate(frame["Date"]):
        if pd.isna(stamp):
            continue
        day = stamp.date()
        if day < start or day > end:
            reasons[position].append("outside_requested_range")
            outside.add(day.isoformat())
        elif day not in all_sessions:
            reasons[position].append("unexpected_non_session_date")
            unexpected.add(day.isoformat())
        if day > completed:
            reasons[position].append("incomplete_or_future_session")
            incomplete.add(day.isoformat())

    invalid = np.array([bool(row_reasons) for row_reasons in reasons], dtype=bool)
    quarantine = frame.loc[invalid].copy()
    quarantine["Reason"] = [";".join(reason) for reason in reasons if reason]
    clean = frame.loc[~invalid, CLEAN_COLUMNS].sort_values(["Ticker", "Date"], kind="stable").reset_index(drop=True)
    assert not clean.duplicated(subset=["Ticker", "Date"]).any()
    report["invalid_reasons"] = dict(Counter(reason for row_reasons in reasons for reason in row_reasons))
    report["invalid_row_count"] = int(invalid.sum())
    report["quarantined_row_count"] = int(len(quarantine))
    report["cleaned_row_count"] = int(len(clean))
    report["unexpected_dates"] = sorted(unexpected)
    report["outside_requested_dates"] = sorted(outside)
    report["incomplete_session_dates"] = sorted(incomplete)
    observed_dates = set(clean["Date"].dt.date)
    report["missing_expected_sessions"] = [day.isoformat() for day in sorted(expected - observed_dates)]
    report["zero_volume_dates"] = [stamp.date().isoformat() for stamp in clean.loc[clean["Volume"].eq(0), "Date"]]
    if not clean.empty:
        report["first_date"] = clean.iloc[0]["Date"].date().isoformat()
        report["last_date"] = clean.iloc[-1]["Date"].date().isoformat()
        changes = clean["Close"].pct_change(fill_method=None)
        for position in np.flatnonzero(changes.abs().gt(UNUSUAL_MOVEMENT_THRESHOLD).to_numpy()):
            report["unusual_movements"].append({
                "date": clean.iloc[int(position)]["Date"].date().isoformat(),
                "previous_date": clean.iloc[int(position) - 1]["Date"].date().isoformat(),
                "fractional_change": float(changes.iloc[int(position)]),
            })

    warning_fields = [
        ("exact_duplicate_count", "Exact duplicate extras were removed deterministically."),
        ("quarantined_row_count", "Invalid or conflicting records were quarantined; inspect the reasons."),
        ("missing_expected_sessions", "Expected completed exchange sessions are missing from the cleaned data."),
        ("unexpected_dates", "Provider records on non-session dates were excluded."),
        ("outside_requested_dates", "Provider records outside the requested dates were excluded."),
        ("incomplete_session_dates", "Unfinished or future session records were excluded."),
        ("zero_volume_dates", "Zero-volume records need review and were retained."),
        ("unusual_movements", "Large adjusted-close movements need review and were retained."),
    ]
    report["warnings"] = [message for field, message in warning_fields if report[field]]
    if clean.empty:
        report["blocking_issues"].append("No valid completed trading-session records remain.")
        report["status"] = "failed"
    else:
        report["status"] = "usable_with_warnings" if report["warnings"] else "usable"
    report["unresolved_issues"] = report["blocking_issues"] + report["warnings"]
    return ValidationResult(clean, quarantine.reset_index(drop=True), report)
