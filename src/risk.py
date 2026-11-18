"""Risk outlook: how large a stock's daily moves are likely to be over the next 20 trading sessions.

This forecasts the *size* of price moves (volatility), not their direction. The
estimator is deliberately simple and transparent, because in the pilot a
machine-learning model did no better:

    expected typical daily move = standard deviation of the last 20 daily
                                  returns of the adjusted close (in percent)

The stock's *usual* level is the same measure over its last 250 sessions.
Two plain labels are derived:

* **Risk level** (Low / Medium / High) from fixed cut-offs on the expected
  daily move, chosen from training-period data before any testing
  (``config.risk_model``);
* **compared with usual** (lower than usual / about usual / higher than usual)
  from the ratio of the recent to the usual level.

All values use completed daily data only; nothing is downloaded here.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd

from config.risk_model import (HIGHER_THAN_USUAL, HORIZON_SESSIONS, LEVEL_CUTOFFS, LOWER_THAN_USUAL,
                               RECENT_SESSIONS, USUAL_MIN_SESSIONS, USUAL_SESSIONS)


class RiskUnavailable(ValueError):
    """Not enough valid history to estimate the risk outlook."""


def daily_returns(frame: pd.DataFrame) -> pd.Series:
    if not isinstance(frame, pd.DataFrame) or frame.empty or not {"Date", "Close"} <= set(frame.columns):
        raise RiskUnavailable("No saved daily prices are available.")
    ordered = frame.sort_values("Date")
    close = pd.to_numeric(ordered["Close"], errors="coerce")
    if (close <= 0).any():
        raise RiskUnavailable("The saved prices contain non-positive values.")
    return close.pct_change().dropna().reset_index(drop=True)


def level_for(expected_move: float) -> str:
    low, high = LEVEL_CUTOFFS
    return "Low" if expected_move < low else "High" if expected_move > high else "Medium"


def comparison_for(ratio: float | None) -> str | None:
    if ratio is None:
        return None
    if ratio < LOWER_THAN_USUAL:
        return "lower than usual"
    if ratio > HIGHER_THAN_USUAL:
        return "higher than usual"
    return "about usual"


def risk_outlook(frame: pd.DataFrame) -> dict:
    """Risk outlook for the latest saved session of one stock."""
    returns = daily_returns(frame)
    if len(returns) < RECENT_SESSIONS:
        raise RiskUnavailable(f"At least {RECENT_SESSIONS + 1} saved sessions are needed; only "
                              f"{len(returns) + 1} are available.")
    recent = float(returns.iloc[-RECENT_SESSIONS:].std(ddof=1)) * 100
    if not math.isfinite(recent):
        raise RiskUnavailable("The recent price moves could not be measured.")
    usual = None
    if len(returns) >= USUAL_MIN_SESSIONS:
        usual = float(returns.iloc[-USUAL_SESSIONS:].std(ddof=1)) * 100
    ratio = recent / usual if usual else None
    latest = pd.Timestamp(frame["Date"].max()).date()
    return {
        "status": "available", "as_of": latest.isoformat(), "horizon_sessions": HORIZON_SESSIONS,
        "expected_daily_move_pct": recent, "usual_daily_move_pct": usual,
        "ratio_to_usual": ratio, "level": level_for(recent), "compared_with_usual": comparison_for(ratio),
        "recent_sessions": RECENT_SESSIONS, "usual_sessions": min(USUAL_SESSIONS, len(returns)) if usual else None,
    }


def realised_move(returns: pd.Series, start: int, sessions: int = HORIZON_SESSIONS) -> float:
    """Standard deviation (percent) of the `sessions` returns after position `start` (for evaluation)."""
    window = returns.iloc[start + 1:start + 1 + sessions]
    return float(window.std(ddof=1)) * 100 if len(window) == sessions else float("nan")


def rolling_estimates(frame: pd.DataFrame) -> pd.DataFrame:
    """Per-session expected move, usual move and realised next-20-session move (evaluation helper)."""
    ordered = frame.sort_values("Date").reset_index(drop=True)
    close = pd.to_numeric(ordered["Close"], errors="coerce")
    returns = close.pct_change()
    expected = returns.rolling(RECENT_SESSIONS).std(ddof=1) * 100
    usual = returns.rolling(USUAL_SESSIONS, min_periods=USUAL_MIN_SESSIONS).std(ddof=1) * 100
    future = returns[::-1].rolling(HORIZON_SESSIONS).std(ddof=1)[::-1].shift(-1) * 100
    return pd.DataFrame({"Date": pd.to_datetime(ordered["Date"]).dt.date, "expected": expected,
                         "usual": usual, "realised": future}).replace([np.inf, -np.inf], np.nan)
