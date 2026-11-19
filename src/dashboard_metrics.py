"""Pure daily-summary and calendar-range calculations for the monitoring UI.

These helpers only inspect saved data. They never download, fill, round, or
change prices. Summary cards must receive the full selected-stock history,
while chart filters use the separately calculated range.
"""

from __future__ import annotations

from datetime import date, timedelta
import math

import pandas as pd

from src import markets


PERIODS = ("1M", "3M", "6M", "YTD", "1Y", "All", "Custom")


def _dated_history(frame: pd.DataFrame) -> pd.DataFrame:
    """Return a sorted copy with exchange dates; refuse ambiguous input."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("No saved daily observations are available.")
    if "Date" not in frame:
        raise ValueError("The saved history has no trading-date column.")
    result = frame.copy()
    try:
        result["Date"] = pd.to_datetime(result["Date"], errors="raise")
        if result["Date"].isna().any():
            raise ValueError("A saved trading date is missing.")
        if result["Date"].dt.tz is not None:
            result["Date"] = result["Date"].dt.tz_convert("America/New_York").dt.tz_localize(None)
        result["Date"] = result["Date"].dt.normalize()
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError(f"The saved trading dates could not be interpreted: {exc}") from exc
    if "Ticker" in result:
        tickers = result["Ticker"].dropna().astype(str).unique()
        if result["Ticker"].isna().any() or len(tickers) != 1:
            raise ValueError("Summary and range helpers require one selected stock.")
    if result["Date"].duplicated().any():
        raise ValueError("The saved history contains duplicate trading dates.")
    return result.sort_values("Date", kind="stable").reset_index(drop=True)


def quick_date_range(frame: pd.DataFrame, period: str) -> tuple[date, date]:
    """Return inclusive bounds anchored to the last available trading date.

    1M/3M/6M subtract calendar months, 1Y subtracts one calendar year, YTD starts
    on January 1 of the endpoint's year, and All starts at saved coverage.
    Every start is clipped to available history. Custom requires user dates.
    """
    history = _dated_history(frame)
    first, last = history["Date"].min(), history["Date"].max()
    if period in {"1M", "3M", "6M"}:
        start = last - pd.DateOffset(months=int(period[:-1]))
    elif period == "1Y":
        start = last - pd.DateOffset(years=1)
    elif period == "YTD":
        start = pd.Timestamp(year=last.year, month=1, day=1)
    elif period == "All":
        start = first
    elif period == "Custom":
        raise ValueError("Choose both endpoints for a custom date range.")
    else:
        raise ValueError(f"Unknown chart period: {period}")
    return max(first, start).date(), last.date()


def _number(value) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def latest_session_summary(frame: pd.DataFrame) -> dict:
    """Describe the latest stored session, independently of chart filtering.

    Daily change requires the immediately preceding expected session on the
    stock's own exchange (Nasdaq calendar for US stocks, Bursa for Malaysian).
    The previous available row is deliberately not used when that session is
    missing. A calendar failure leaves the price/volume/date visible, while
    withholding change rather than guessing a weekday comparison.
    """
    history = _dated_history(frame)
    if not {"Close", "Volume"}.issubset(history.columns):
        raise ValueError("The saved history lacks adjusted close or volume.")
    latest = history.iloc[-1]
    latest_date = latest["Date"].date()
    latest_close, latest_volume = _number(latest["Close"]), _number(latest["Volume"])
    if latest_close is None or latest_close <= 0:
        raise ValueError("The latest saved adjusted close must be finite and positive.")
    if latest_volume is None or latest_volume < 0:
        raise ValueError("The latest saved volume must be finite and nonnegative.")
    result = {
        "latest_date": latest_date, "latest_close": latest_close,
        "latest_volume": latest_volume, "previous_session": None,
        "previous_close": None, "change_usd": None, "change_pct": None,
        "change_reason": None,
    }
    try:
        market = markets.market_for(str(history["Ticker"].iloc[0]) if "Ticker" in history else "")
        sessions = markets.expected_sessions(market, latest_date - timedelta(days=30), latest_date)
        if latest_date not in sessions or sessions.index(latest_date) == 0:
            result["change_reason"] = "The preceding trading session could not be verified from the exchange calendar."
            return result
        previous_session = sessions[sessions.index(latest_date) - 1]
        result["previous_session"] = previous_session
    except Exception as exc:
        result["change_reason"] = f"Daily change is unavailable because the exchange calendar could not be checked: {exc}"
        return result
    previous = history.loc[history["Date"].dt.date.eq(previous_session)]
    if previous.empty:
        result["change_reason"] = (
            f"The previous expected trading session ({previous_session.isoformat()}) "
            "is missing, so a one-session change is unavailable."
        )
        return result
    previous_close = _number(previous.iloc[0]["Close"])
    if previous_close is None or previous_close <= 0:
        result["change_reason"] = "The previous session's adjusted close is missing, non-finite, or not positive."
        return result
    change = latest_close - previous_close
    percentage = change / previous_close * 100.0
    if not math.isfinite(change) or not math.isfinite(percentage):
        result["change_reason"] = "The saved prices cannot produce a finite one-session change."
        return result
    result.update(previous_close=previous_close, change_usd=change, change_pct=percentage)
    return result
