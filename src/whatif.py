"""Past-price calculations for the "What if I had bought?" tab and the 'Biggest drop in 5 years' card.

Nothing here predicts anything. Every number is plain arithmetic on the saved daily
closing prices (already adjusted for splits and dividends), so the results describe
what happened, ignoring fees, taxes and the exact price a real order would have got.
"""

from __future__ import annotations

from datetime import date

import numpy as np
import pandas as pd

DAYS_PER_MONTH = 30.44
PAIN_YEARS = 5
MIN_SESSIONS = 250          # about one year of trading days: less than this is too short to describe
MIN_YEAR_SESSIONS = 60      # a calendar year needs about three months of sessions to count in the "typical year"


def _prepared(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.loc[:, ["Date", "Close"]].copy()
    result["Date"] = pd.to_datetime(result["Date"])
    return result.sort_values("Date").reset_index(drop=True)


def duration_text(days: float) -> str:
    """'under a month', '11 months' or '2.3 years' for a number of calendar days."""
    months = days / DAYS_PER_MONTH
    if months < 1:
        return "under a month"
    if months < 24:
        count = int(round(months))
        return f"{count} month" + ("" if count == 1 else "s")
    return f"{months / 12:.1f} years"


def period_text(start: pd.Timestamp, end: pd.Timestamp) -> str:
    """'Mar to Oct 2022', 'Nov 2021 to Mar 2022' or 'Mar 2022'."""
    if (start.year, start.month) == (end.year, end.month):
        return end.strftime("%b %Y")
    if start.year == end.year:
        return f"{start.strftime('%b')} to {end.strftime('%b %Y')}"
    return f"{start.strftime('%b %Y')} to {end.strftime('%b %Y')}"


def simulate(frame: pd.DataFrame, buy_date: date, amount: float) -> dict:
    """What an amount put in on (or just after) buy_date would be worth on each later day.

    Raises ValueError for an unusable amount or a date after the last saved session.
    """
    if not np.isfinite(amount) or amount <= 0:
        raise ValueError("The amount must be above zero.")
    data = _prepared(frame)
    data = data[data["Date"] >= pd.Timestamp(buy_date)].reset_index(drop=True)
    if data.empty:
        raise ValueError("There are no saved prices on or after that date.")
    start_price = float(data["Close"].iloc[0])
    if start_price <= 0:
        raise ValueError("The saved price on that date is not usable.")
    values = amount * data["Close"].to_numpy(dtype=float) / start_price
    dates = data["Date"]

    low_position = int(np.argmin(values))
    below = values < amount
    longest_days, longest_ongoing, run_start = 0.0, False, None
    for position, under in enumerate(below):
        if under and run_start is None:
            run_start = position
        if run_start is not None and (not under or position == len(below) - 1):
            ongoing = bool(under)          # still below the starting amount on the last saved day
            days = float((dates.iloc[position] - dates.iloc[run_start]).days)
            if days >= longest_days:
                longest_days, longest_ongoing = days, ongoing
            run_start = None
    return {
        "start_date": dates.iloc[0], "start_price": start_price, "amount": float(amount),
        "final_value": float(values[-1]), "change_pct": float(values[-1] / amount - 1),
        "low_value": float(values[low_position]), "low_date": dates.iloc[low_position],
        "low_pct": float(values[low_position] / amount - 1), "ever_below": bool(below.any()),
        "longest_days": longest_days, "longest_ongoing": longest_ongoing,
        "dates": dates, "values": values,
    }


def _max_drawdown(closes: np.ndarray) -> tuple[float, int, int]:
    """(worst fall as a fraction, position of the peak before it, position of the trough)."""
    running_peak = np.maximum.accumulate(closes)
    falls = closes / running_peak - 1
    trough = int(np.argmin(falls))
    peak = int(np.argmax(closes[: trough + 1]))
    return float(falls[trough]), peak, trough


def pain_test(frame: pd.DataFrame, years: int = PAIN_YEARS) -> dict | None:
    """Worst fall, time to recover and the typical yearly dip over the last `years` years.

    Returns None when the saved history is too short (under about a year).
    """
    data = _prepared(frame)
    last = data["Date"].iloc[-1]
    data = data[data["Date"] >= last - pd.DateOffset(years=years)].reset_index(drop=True)
    if len(data) < MIN_SESSIONS:
        return None
    closes = data["Close"].to_numpy(dtype=float)
    worst, peak, trough = _max_drawdown(closes)
    peak_date, trough_date = data["Date"].iloc[peak], data["Date"].iloc[trough]
    recovered = np.nonzero(closes[trough:] >= closes[peak])[0]
    recovery_days = float((data["Date"].iloc[trough + int(recovered[0])] - trough_date).days) if recovered.size else None

    yearly = []
    for _, part in data.groupby(data["Date"].dt.year):
        if len(part) >= MIN_YEAR_SESSIONS:
            yearly.append(_max_drawdown(part["Close"].to_numpy(dtype=float))[0])
    typical = float(np.median(yearly)) if len(yearly) >= 2 else None
    covered_years = (data["Date"].iloc[-1] - data["Date"].iloc[0]).days / 365.25
    return {
        "worst_pct": worst, "peak_date": peak_date, "trough_date": trough_date,
        "recovery_days": recovery_days, "typical_pct": typical, "years": covered_years,
        "invested_low": 1000 * (1 + worst),
    }
