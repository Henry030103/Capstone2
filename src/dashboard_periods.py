"""Pure period-return calculations for the stock header tiles (1 day ... All time).

Only saved adjusted closes are used. Nothing is downloaded, filled or rounded here.
A period is withheld (None) when the saved history does not reach back far enough,
rather than quietly using a shorter window.
"""

from __future__ import annotations

import math

import pandas as pd

from src.dashboard_metrics import _dated_history, _number


# label, calendar offset (None = special handling)
CALENDAR_PERIODS = (
    ("1 month", pd.DateOffset(months=1)),
    ("3 months", pd.DateOffset(months=3)),
    ("6 months", pd.DateOffset(months=6)),
)
LONG_PERIODS = (
    ("1 year", pd.DateOffset(years=1)),
    ("5 years", pd.DateOffset(years=5)),
)
FIVE_SESSION_MAX_GAP_DAYS = 10     # 5 sessions can never span more than this without a data gap


def _pct(latest: float, base: float | None) -> float | None:
    if base is None or base <= 0:
        return None
    result = (latest / base - 1.0) * 100.0
    return result if math.isfinite(result) else None


def _close_on_or_before(history: pd.DataFrame, target: pd.Timestamp) -> float | None:
    """Close on the last saved session at or before target, only if history reaches target."""
    if history["Date"].iloc[0] > target:
        return None
    return _number(history.loc[history["Date"] <= target, "Close"].iloc[-1])


def period_changes(frame: pd.DataFrame, one_day_pct: float | None = None) -> list[dict]:
    """Return [{'label', 'pct'}] for the header tiles, in display order.

    one_day_pct should be the exchange-calendar-verified session change from
    latest_session_summary; when it is None the 1 day tile reads 'n/a'.
    """
    history = _dated_history(frame)
    latest_date = history["Date"].iloc[-1]
    latest = _number(history["Close"].iloc[-1])
    if latest is None or latest <= 0:
        raise ValueError("The latest saved adjusted close must be finite and positive.")

    tiles = [{"label": "1 day", "pct": one_day_pct}]

    five = None
    if len(history) >= 6:
        window = history.iloc[-6]
        if (latest_date - window["Date"]).days <= FIVE_SESSION_MAX_GAP_DAYS:
            five = _pct(latest, _number(window["Close"]))
    tiles.append({"label": "5 days", "pct": five})

    for label, offset in CALENDAR_PERIODS:
        tiles.append({"label": label, "pct": _pct(latest, _close_on_or_before(history, latest_date - offset))})

    ytd_base = _close_on_or_before(history, pd.Timestamp(year=latest_date.year - 1, month=12, day=31))
    tiles.append({"label": "Year to date", "pct": _pct(latest, ytd_base)})

    for label, offset in LONG_PERIODS:
        tiles.append({"label": label, "pct": _pct(latest, _close_on_or_before(history, latest_date - offset))})

    tiles.append({"label": "All time", "pct": _pct(latest, _number(history["Close"].iloc[0]))
                  if len(history) > 1 else None})
    return tiles


def format_pct(value: float | None) -> str:
    if value is None:
        return "n/a"
    if abs(value) >= 1000:
        return f"{value / 1000:+,.2f}K%"
    return f"{value:+.2f}%"
