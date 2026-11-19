"""Strict regular-session intraday bars; never fill prices or model inputs."""

from __future__ import annotations

import numpy as np
import pandas as pd

from config import intraday as policy
from src import markets
from src.intraday_calendar import aware_utc


OHLCV = ["Open", "High", "Low", "Close", "Volume"]
COLUMNS = ["Ticker", "Timestamp", *OHLCV, "BarEnd", "SessionDate", "IsComplete",
           "Provider", "RetrievedAt", "Interval", "PriceBasis"]


def empty_bars() -> pd.DataFrame:
    frame = pd.DataFrame(columns=COLUMNS)
    for name in ("Timestamp", "BarEnd", "RetrievedAt"):
        frame[name] = pd.Series([], dtype="datetime64[ns, UTC]")
    for name in OHLCV:
        frame[name] = pd.Series([], dtype=float)
    frame["IsComplete"] = pd.Series([], dtype=bool)
    return frame


def normalize_intraday(raw: pd.DataFrame, ticker: str, retrieved_at, now=None) -> tuple[pd.DataFrame, dict]:
    """Normalize a raw yfinance-style aware index or explicit Timestamp column.

    Duplicate timestamps within one response are deterministically revised by
    the last returned row; their count is audited. A malformed row is excluded
    with a reason; an entirely invalid response is rejected. Missing scheduled
    intervals are reported as gaps, not filled or automatically called corrupt.
    """
    ticker = policy.checked_ticker(ticker)
    retrieved = aware_utc(retrieved_at)
    instant = aware_utc(retrieved if now is None else now)
    if not isinstance(raw, pd.DataFrame) or raw.empty:
        raise ValueError("The provider returned an empty intraday response.")
    if isinstance(raw.columns, pd.MultiIndex) or raw.columns.has_duplicates:
        raise ValueError("Intraday columns are ambiguous; expected one ticker's OHLCV.")
    if not set(OHLCV).issubset(raw.columns):
        raise ValueError("Intraday response lacks required OHLCV fields.")
    if "Ticker" in raw and (raw["Ticker"].isna().any() or set(raw["Ticker"].astype(str)) != {ticker}):
        raise ValueError("The intraday response does not belong exclusively to the selected ticker.")
    source = raw[OHLCV].copy()
    timestamp_values = raw["Timestamp"] if "Timestamp" in raw else raw.index
    try:
        timestamps = pd.DatetimeIndex(timestamp_values)
        if timestamps.tz is None or timestamps.isna().any():
            raise ValueError("timezone or timestamp missing")
        timestamps = timestamps.tz_convert("UTC")
    except Exception as exc:
        raise ValueError("Intraday bar timestamps must be valid and timezone-aware.") from exc
    source = source.reset_index(drop=True)
    source.insert(0, "Timestamp", timestamps)
    original_ordered = timestamps.is_monotonic_increasing
    duplicate_count = int(source.duplicated("Timestamp", keep="last").sum())
    # A response's final observation for a timestamp wins before validation, so
    # an invalid revision is never silently replaced with an earlier valid row.
    source = source.drop_duplicates("Timestamp", keep="last").sort_values("Timestamp", kind="stable").reset_index(drop=True)
    for name in OHLCV:
        source[name] = pd.to_numeric(source[name], errors="coerce")
    market = markets.market_for(ticker)
    dates = source["Timestamp"].dt.tz_convert(market.timezone).dt.date
    schedule = markets.session_schedule(market, dates.min(), dates.max())
    session_map = {pd.Timestamp(label).date(): row for label, row in schedule.iterrows()}
    reasons, kept = {}, []
    for index, row in source.iterrows():
        reason = None
        values = row[OHLCV].to_numpy(dtype=float)
        if not np.isfinite(values).all():
            reason = "nonfinite_ohlcv"
        elif (row[["Open", "High", "Low", "Close"]] <= 0).any():
            reason = "nonpositive_price"
        elif row["Volume"] < 0:
            reason = "negative_volume"
        elif row["High"] < max(row["Open"], row["Low"], row["Close"]) or row["Low"] > min(row["Open"], row["High"], row["Close"]):
            reason = "inconsistent_ohlc"
        elif row["Timestamp"] > instant + pd.Timedelta(seconds=policy.FUTURE_TOLERANCE_SECONDS):
            reason = "future_timestamp"
        session_date = dates.iloc[index]
        session = session_map.get(session_date)
        if reason is None and (session is None or not (session["market_open"] <= row["Timestamp"] < session["market_close"])):
            reason = "outside_regular_session"
        pause = markets.lunch_break_utc(market, session_date)
        if pause and pause[0] <= row["Timestamp"] < pause[1]:
            # Yahoo returns empty placeholder rows for Bursa's lunch break: no trading, not a data error.
            reason = "lunch_break"
        if reason is None and (row["Timestamp"] - session["market_open"]).total_seconds() % (policy.BAR_MINUTES * 60) != 0:
            reason = "off_interval_grid"
        if reason is not None:
            reasons[reason] = reasons.get(reason, 0) + 1
            continue
        end = min(row["Timestamp"] + pd.Timedelta(minutes=policy.BAR_MINUTES), session["market_close"])
        if pause and row["Timestamp"] < pause[0]:
            end = min(end, pause[0])
        kept.append({"Ticker": ticker, "Timestamp": row["Timestamp"],
                     **{name: float(row[name]) for name in OHLCV}, "BarEnd": end,
                     "SessionDate": session_date.isoformat(), "IsComplete": bool(end <= instant),
                     "Provider": policy.PROVIDER, "RetrievedAt": retrieved,
                     "Interval": policy.INTERVAL, "PriceBasis": policy.PRICE_BASIS})
    if not kept:
        raise ValueError("No valid regular-session intraday bars remain. " + ", ".join(f"{k}={v}" for k, v in sorted(reasons.items())))
    result = pd.DataFrame(kept, columns=COLUMNS)
    for name in ("Timestamp", "BarEnd", "RetrievedAt"):
        result[name] = pd.to_datetime(result[name], utc=True).astype("datetime64[ns, UTC]")
    result["IsComplete"] = result["IsComplete"].astype(bool)
    sessions = sorted(result["SessionDate"].unique())[-policy.RETAIN_SESSIONS:]
    pruned = int((~result["SessionDate"].isin(sessions)).sum())
    result = result.loc[result["SessionDate"].isin(sessions)].reset_index(drop=True)
    gap_report = []
    for date_text, group in result.groupby("SessionDate", sort=True):
        session = session_map[pd.Timestamp(date_text).date()]
        available_until = min(instant, session["market_close"])
        expected = pd.date_range(session["market_open"], session["market_close"], freq=f"{policy.BAR_MINUTES}min", inclusive="left")
        pause = markets.lunch_break_utc(market, pd.Timestamp(date_text).date())
        if pause:   # no trading in Bursa's lunch break, so those intervals are not "missing"
            expected = expected[(expected < pause[0]) | (expected >= pause[1])]
        # Only elapsed intervals count as absent; a provisional latest bar may
        # also be present, without inventing future candles to the close.
        elapsed = expected[expected + pd.Timedelta(minutes=policy.BAR_MINUTES) <= available_until]
        missing = elapsed.difference(pd.DatetimeIndex(group["Timestamp"]))
        if len(missing):
            gap_report.append({"session_date": date_text, "missing_elapsed_bar_count": len(missing),
                               "first_missing_bar_utc": missing[0].isoformat(),
                               "interpretation": "provider coverage or absent trades; no synthetic bars inserted"})
    lunch_rows = reasons.pop("lunch_break", 0)
    quality = {"status": "usable_with_exclusions" if reasons else "usable", "lunch_break_rows_skipped": lunch_rows,
               "original_rows": len(raw), "valid_rows": len(result), "excluded_rows": sum(reasons.values()),
               "exclusion_reasons": reasons, "duplicate_revisions": duplicate_count,
               "original_timestamp_ordered": bool(original_ordered), "retention_pruned_rows": pruned,
               "provisional_bars": int((~result["IsComplete"]).sum()), "gaps": gap_report,
               "timestamp_semantics": "bar_start", "feed_delay": policy.FEED_DELAY,
               "price_basis": policy.PRICE_BASIS,
               "completeness_basis": "scheduled bar interval elapsed; completed bars may still be revised by provider"}
    return result, quality


def upsert_bars(previous: pd.DataFrame, incoming: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Latest retrieved revision wins; bound storage to five recent sessions."""
    if incoming.empty:
        raise ValueError("An empty response cannot replace valid intraday cache data.")
    if list(incoming.columns) != COLUMNS or not set(COLUMNS).issubset(previous.columns):
        raise ValueError("Intraday merge schema does not match the canonical bar definition.")
    for frame in (previous, incoming):
        if not frame.empty and (frame["Timestamp"].dt.tz is None or frame["RetrievedAt"].dt.tz is None):
            raise ValueError("Intraday revisions require timezone-aware timestamps.")
    if not previous.empty:
        for name in ("Ticker", "Provider", "Interval", "PriceBasis"):
            if set(previous[name]) != set(incoming[name]) or len(set(incoming[name])) != 1:
                raise ValueError(f"Intraday merge would mix incompatible {name} values.")
    old = previous.set_index(["Ticker", "Timestamp"])
    new = incoming.set_index(["Ticker", "Timestamp"])
    overlapping = old.index.intersection(new.index)
    changed = 0
    for key in overlapping:
        if not old.loc[key, OHLCV].equals(new.loc[key, OHLCV]):
            changed += 1
    combined = pd.concat([previous, incoming], ignore_index=True)
    combined = combined.sort_values(["RetrievedAt", "Timestamp"], kind="stable").drop_duplicates(["Ticker", "Timestamp"], keep="last")
    sessions = sorted(combined["SessionDate"].unique())[-policy.RETAIN_SESSIONS:]
    result = combined.loc[combined["SessionDate"].isin(sessions), COLUMNS].sort_values("Timestamp", kind="stable").reset_index(drop=True)
    return result, {"overlap_bars": len(overlapping), "revised_ohlcv_bars": changed,
                    "new_bars": len(new.index.difference(old.index)), "retained_rows": len(result),
                    "retained_sessions": list(sessions)}
