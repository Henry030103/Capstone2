"""Market-aware daily validation and features for monitoring data.

The research functions ``validation.clean_history`` and
``features.compute_features`` are frozen (fingerprinted in the Stage 3
manifest) and always use the US Nasdaq calendar. Here:

* US stocks call those frozen functions directly, so US results are exactly
  the research behaviour;
* Bursa Malaysia stocks use the same rules, written once more below with the
  Bursa calendar passed in. Every helper (normalisation, OHLC checks, the
  indicator formulas) is reused from the frozen modules, so only the
  calendar differs. ``tests/test_market_data.py`` proves the copies match the
  originals exactly when given the US calendar.
"""

from __future__ import annotations

from collections import Counter
from datetime import date
from typing import Any, Callable

import numpy as np
import pandas as pd

from config.features import FEATURE_COLUMNS, MIN_HISTORY_SESSIONS
from src import features, markets, validation
from src.market_calendar import MarketCalendarError
from src.markets import Market
from src.validation import (
    CLEAN_COLUMNS, NUMERIC_COLUMNS, OHLC_ABSOLUTE_TOLERANCE, OHLC_RELATIVE_TOLERANCE,
    PRICE_COLUMNS, UNUSUAL_MOVEMENT_THRESHOLD, NormalizationError, ValidationResult,
)

SessionsFn = Callable[[date, date], list[date]]


def local_dates(raw: pd.DataFrame, market: Market) -> pd.DataFrame:
    """Return a copy whose timezone-aware index is the exchange's own local date.

    Yahoo labels Bursa daily bars as midnight Malaysia time (+08:00). The frozen
    validation converts aware stamps to New York, which would move them to the
    previous day, so they are converted to naive Malaysia dates first.
    """
    if not isinstance(raw, pd.DataFrame) or not isinstance(raw.index, pd.DatetimeIndex) or raw.index.tz is None:
        return raw
    copy = raw.copy()
    copy.index = raw.index.tz_convert(market.timezone).tz_localize(None).normalize().rename(raw.index.name)
    return copy


# --------------------------------------------------------------------------- validation

def clean_history(raw: pd.DataFrame, ticker: str, start: date, end: date,
                  latest_completed: date | None = None) -> ValidationResult:
    market = markets.market_for(ticker)
    if market is markets.US:
        return validation.clean_history(raw, ticker, start, end, latest_completed=latest_completed)
    result = clean_history_with_calendar(
        local_dates(raw, market), ticker, start, end, latest_completed,
        sessions=lambda first, last: markets.expected_sessions(market, first, last),
        completed_fn=lambda: markets.latest_completed_session(market),
    )
    result.report["date_interpretation"] = (
        f"Exchange dates in {market.timezone} ({market.exchange_label} calendar); naive daily labels preserved.")
    result.report["calendar"] = market.calendar_name
    return result


def clean_history_with_calendar(
    raw: pd.DataFrame, ticker: str, start: date, end: date, latest_completed: date | None,
    *, sessions: SessionsFn, completed_fn: Callable[[], date],
) -> ValidationResult:
    """``validation.clean_history`` with the exchange calendar passed in (same rules, same report)."""
    ticker = str(ticker).strip().upper()
    original_count = len(raw) if isinstance(raw, pd.DataFrame) else 0
    report = validation._initial_report(ticker, original_count, start, end)
    try:
        if start > end:
            raise NormalizationError("The requested start date is after the end date.")
        frame = validation.normalize_yfinance(raw, ticker)
    except (NormalizationError, TypeError, ValueError) as exc:
        report["blocking_issues"].append(str(exc))
        report["invalid_row_count"] = original_count
        report["quarantined_row_count"] = original_count
        report["invalid_reasons"] = {"normalization_failed": original_count} if original_count else {}
        report["unresolved_issues"] = list(report["blocking_issues"])
        quarantine = pd.DataFrame({"SourceRow": range(original_count), "Reason": ["normalization_failed"] * original_count})
        return ValidationResult(validation._empty_clean(), quarantine, report)

    try:
        completed = latest_completed if latest_completed is not None else completed_fn()
        all_sessions = set(sessions(start, end))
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
        return ValidationResult(validation._empty_clean(), quarantine, report)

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


# --------------------------------------------------------------------------- features

def compute_features(clean: pd.DataFrame, ticker: str | None = None) -> pd.DataFrame:
    """Frozen research features for US stocks; the same rules on the Bursa calendar for Bursa stocks."""
    if ticker is None and isinstance(clean, pd.DataFrame) and "Ticker" in clean and len(clean):
        ticker = str(clean["Ticker"].iloc[0])
    market = markets.market_for(ticker or "")
    if market is markets.US:
        return features.compute_features(clean)
    return compute_features_with_calendar(
        clean, sessions=lambda first, last: markets.expected_sessions(market, first, last))


def compute_features_with_calendar(clean: pd.DataFrame, *, sessions: SessionsFn) -> pd.DataFrame:
    """``features.compute_features`` with the exchange calendar passed in (same rules, same columns).

    Stored monitoring dates are naive exchange dates, so the frozen New York
    interpretation of timezone-aware dates in ``normalize_clean_input`` is never used here.
    """
    frame = features.normalize_clean_input(clean)
    for column in (*FEATURE_COLUMNS, *features.SUPPORT_COLUMNS):
        frame[column] = np.nan
    frame["SegmentId"] = 0
    frame["HistoryCount"] = 0
    frame["InputValid"] = False
    frame["Warmup"] = False
    frame["FeatureEligible"] = False
    frame["FeatureIssues"] = ""
    frame["GapBefore"] = False
    if frame.empty:
        return frame

    session_list = sessions(frame["Date"].min().date(), frame["Date"].max().date())
    session_dates = set(session_list)
    preceding = {day: session_list[position - 1] if position else None
                 for position, day in enumerate(session_list)}
    issues: dict[int, list[str]] = {}
    for _, stock in frame.groupby("Ticker", sort=False):
        segment_id = 0
        history_count = 0
        active = False
        previous_observed: date | None = None
        previous_invalid = False
        for index, row in stock.iterrows():
            day = row["Date"].date()
            reasons = features._input_issues(row, session_dates)
            valid = not reasons
            gap = previous_observed is not None and day in session_dates and preceding[day] != previous_observed
            frame.at[index, "GapBefore"] = gap
            if gap:
                active = False
                reasons.append("missing_session_before")
            frame.at[index, "InputValid"] = valid
            if valid:
                if not active:
                    segment_id += 1
                    history_count = 0
                    if previous_invalid:
                        reasons.append("restart_after_invalid_input")
                active = True
                history_count += 1
                frame.at[index, "SegmentId"] = segment_id
                frame.at[index, "HistoryCount"] = history_count
                frame.at[index, "Warmup"] = history_count < MIN_HISTORY_SESSIONS
            else:
                active = False
                history_count = 0
            issues[index] = reasons
            previous_invalid = not valid
            if day in session_dates:
                previous_observed = day

        valid_stock = frame.loc[stock.index]
        valid_stock = valid_stock.loc[valid_stock["InputValid"]]
        for _, segment in valid_stock.groupby("SegmentId", sort=False):
            values = features._segment_features(segment)
            frame.loc[segment.index, values.columns] = values

    feature_finite = np.isfinite(frame[list(FEATURE_COLUMNS)].to_numpy(dtype=float)).all(axis=1)
    frame["FeatureEligible"] = frame["InputValid"] & frame["HistoryCount"].ge(MIN_HISTORY_SESSIONS) & feature_finite
    for index in frame.index:
        if frame.at[index, "InputValid"]:
            if frame.at[index, "Warmup"]:
                issues[index].append(f"warmup_history_lt_{MIN_HISTORY_SESSIONS}")
            for column in FEATURE_COLUMNS:
                if not np.isfinite(frame.at[index, column]):
                    issues[index].append(f"undefined:{column}")
        frame.at[index, "FeatureIssues"] = ";".join(issues[index])
    return frame


# --------------------------------------------------------------------------- labels (evaluation only)

def generate_labels(clean: pd.DataFrame, ticker: str | None = None) -> pd.DataFrame:
    """Frozen research labels for US stocks; the same rules on the Bursa calendar for Bursa stocks."""
    from src import labels
    if ticker is None and isinstance(clean, pd.DataFrame) and "Ticker" in clean and len(clean):
        ticker = str(clean["Ticker"].iloc[0])
    market = markets.market_for(ticker or "")
    if market is markets.US:
        return labels.generate_labels(clean)
    return generate_labels_with_calendar(
        clean, sessions=lambda first, last: markets.expected_sessions(market, first, last))


def generate_labels_with_calendar(clean: pd.DataFrame, *, sessions: SessionsFn) -> pd.DataFrame:
    """``labels.generate_labels`` with the exchange calendar passed in (same rules, same columns)."""
    from datetime import timedelta
    from src.labels import LABEL_COLUMNS
    frame = features.normalize_clean_input(clean)
    result = pd.DataFrame({
        "RowId": pd.Series(dtype="str"), "Date": pd.Series(dtype="datetime64[ns]"),
        "Ticker": pd.Series(dtype="str"), "TargetDate": pd.Series(dtype="datetime64[ns]"),
        "CurrentClose": pd.Series(dtype="float64"), "NextClose": pd.Series(dtype="float64"),
        "Label": pd.Series(dtype="Int64"), "LabelStatus": pd.Series(dtype="str"),
    })
    if frame.empty:
        return result[LABEL_COLUMNS]
    session_list = sessions(frame["Date"].min().date(), frame["Date"].max().date() + timedelta(days=30))
    following = {day: session_list[position + 1] for position, day in enumerate(session_list[:-1])}
    records: list[dict] = []
    for ticker, stock in frame.groupby("Ticker", sort=False):
        observations = {row.Date.date(): row for row in stock.itertuples(index=False)}
        final_date = stock["Date"].max().date()
        for row in stock.itertuples(index=False):
            day = row.Date.date()
            if day not in following:
                raise MarketCalendarError(f"No next expected exchange session can be determined for {ticker} on {day}.")
            target = following[day]
            next_row = observations.get(target)
            next_close = np.nan if next_row is None else next_row.Close
            label = pd.NA
            if not np.isfinite(row.Close) or row.Close <= 0:
                status = "invalid_current_close"
            elif next_row is None:
                status = "final_without_target" if day == final_date else "missing_next_session"
            elif not np.isfinite(next_close) or next_close <= 0:
                status = "invalid_target_close"
            elif next_close == row.Close:
                status = "equal_close"
            else:
                status = "labelled"
                label = int(next_close > row.Close)
            records.append({
                "RowId": f"{ticker}:{day.isoformat()}", "Date": row.Date,
                "Ticker": ticker, "TargetDate": pd.Timestamp(target),
                "CurrentClose": row.Close, "NextClose": next_close,
                "Label": label, "LabelStatus": status,
            })
    result = pd.DataFrame.from_records(records, columns=LABEL_COLUMNS)
    result["Label"] = result["Label"].astype("Int64")
    return result
