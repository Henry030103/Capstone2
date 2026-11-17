"""Strict historical next-exchange-session targets, never model input features."""

from datetime import timedelta

import numpy as np
import pandas as pd

from src.features import normalize_clean_input
from src.market_calendar import MarketCalendarError, expected_sessions


LABEL_COLUMNS = [
    "RowId", "Date", "Ticker", "TargetDate", "CurrentClose", "NextClose",
    "Label", "LabelStatus",
]


def generate_labels(clean: pd.DataFrame) -> pd.DataFrame:
    """Label an observation only when the next expected session is present.

    Strict greater/lower comparisons use the stored floating-point precision.
    Equal prices, missing/invalid prices and the final observation remain
    unlabelled. TargetDate still records the expected future date, including
    after the research endpoint; this function never consults monitoring data.
    Calendar errors fail closed rather than treating the next row as tomorrow.
    """
    frame = normalize_clean_input(clean)
    result = pd.DataFrame({
        "RowId": pd.Series(dtype="str"), "Date": pd.Series(dtype="datetime64[ns]"),
        "Ticker": pd.Series(dtype="str"), "TargetDate": pd.Series(dtype="datetime64[ns]"),
        "CurrentClose": pd.Series(dtype="float64"), "NextClose": pd.Series(dtype="float64"),
        "Label": pd.Series(dtype="Int64"), "LabelStatus": pd.Series(dtype="str"),
    })
    if frame.empty:
        return result[LABEL_COLUMNS]
    sessions = expected_sessions(frame["Date"].min().date(), frame["Date"].max().date() + timedelta(days=30))
    following = {day: sessions[position + 1] for position, day in enumerate(sessions[:-1])}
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
