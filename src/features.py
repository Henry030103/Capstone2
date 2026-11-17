"""Causal daily features shared by frozen research and monitoring views.

Only ``FEATURE_COLUMNS`` are model inputs. OHLCV, supporting averages/bands,
and audit fields are retained for inspection, never added to that whitelist.
No input is downloaded, filled, rounded, or mutated by this module.
"""

from datetime import date

import numpy as np
import pandas as pd

from config.features import FEATURE_COLUMNS, MIN_HISTORY_SESSIONS, STD_DDOF
from src.market_calendar import MARKET_TIMEZONE, expected_sessions
from src.validation import OHLC_ABSOLUTE_TOLERANCE, OHLC_RELATIVE_TOLERANCE


OHLCV_COLUMNS = ["Date", "Ticker", "Open", "High", "Low", "Close", "Volume"]
SUPPORT_COLUMNS = ["SMA5", "SMA20", "EMA12", "EMA26", "BBLower", "BBUpper"]
AUDIT_COLUMNS = [
    "SegmentId", "HistoryCount", "InputValid", "Warmup", "FeatureEligible",
    "FeatureIssues", "GapBefore",
]


def _trading_date(value: object) -> pd.Timestamp:
    """Interpret aware instants in New York; naive daily dates stay unchanged."""
    if value is None or isinstance(value, (int, float, bool, np.number)):
        raise ValueError("Date must identify an exchange trading date, not a number.")
    try:
        stamp = pd.Timestamp(value)
        if pd.isna(stamp):
            raise ValueError("Date is missing.")
        if stamp.tzinfo is not None:
            stamp = stamp.tz_convert(MARKET_TIMEZONE)
        return pd.Timestamp(stamp.date())
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"Invalid exchange trading date: {value!r}.") from exc


def normalize_clean_input(clean: pd.DataFrame) -> pd.DataFrame:
    """Copy the canonical OHLCV schema and reject ambiguous observation keys.

    Numeric conversion failures remain NaN so feature/label audit logic can
    report them. Unparseable dates and missing tickers cannot form safe row
    identifiers, so they are blocking schema errors. Additional columns are
    deliberately omitted, including any future-derived target metadata.
    """
    if not isinstance(clean, pd.DataFrame):
        raise ValueError("Expected a pandas DataFrame containing cleaned daily OHLCV.")
    if isinstance(clean.columns, pd.MultiIndex) or clean.columns.has_duplicates:
        raise ValueError("The cleaned input has ambiguous or duplicate column labels.")
    missing = [column for column in OHLCV_COLUMNS if column not in clean.columns]
    if missing:
        raise ValueError(f"Missing cleaned input columns: {', '.join(missing)}.")
    frame = clean[OHLCV_COLUMNS].copy(deep=True)
    frame["Date"] = pd.to_datetime(frame["Date"].map(_trading_date))
    if frame["Ticker"].isna().any():
        raise ValueError("Ticker cannot be missing.")
    frame["Ticker"] = frame["Ticker"].astype(str).str.strip().str.upper()
    if frame["Ticker"].eq("").any():
        raise ValueError("Ticker cannot be empty.")
    if frame.duplicated(["Ticker", "Date"]).any():
        raise ValueError("Duplicate ticker/date keys must be resolved before feature preparation.")
    for column in OHLCV_COLUMNS[2:]:
        frame[column] = pd.to_numeric(frame[column], errors="coerce").astype("float64")
    return frame.sort_values(["Ticker", "Date"], kind="stable").reset_index(drop=True)


def _input_issues(row: pd.Series, session_dates: set[date]) -> list[str]:
    reasons: list[str] = []
    if row["Date"].date() not in session_dates:
        reasons.append("unexpected_non_session_date")
    prices = row[["Open", "High", "Low", "Close"]].to_numpy(dtype=float)
    if not np.isfinite(prices).all():
        reasons.append("missing_or_nonfinite_ohlc")
    elif (prices <= 0).any():
        reasons.append("nonpositive_ohlc")
    else:
        tolerance = OHLC_ABSOLUTE_TOLERANCE + OHLC_RELATIVE_TOLERANCE * np.max(np.abs(prices))
        if row["High"] + tolerance < max(row["Open"], row["Close"], row["Low"]):
            reasons.append("high_below_ohlc")
        if row["Low"] - tolerance > min(row["Open"], row["Close"], row["High"]):
            reasons.append("low_above_ohlc")
    if not np.isfinite(row["Volume"]):
        reasons.append("missing_or_nonfinite_volume")
    elif row["Volume"] < 0:
        reasons.append("negative_volume")
    return reasons


def _wilder_rsi(close: pd.Series, period: int = 14) -> pd.Series:
    """Seed with the first 14 changes, then apply Wilder's recursive average.

    A completely flat segment has RSI 50 once seeded. Only gains gives 100;
    only losses gives 0. Earlier unavailable values remain NaN.
    """
    result = np.full(len(close), np.nan, dtype=float)
    if len(close) <= period:
        return pd.Series(result, index=close.index)
    changes = np.diff(close.to_numpy(dtype=float))
    gains = np.maximum(changes, 0.0)
    losses = np.maximum(-changes, 0.0)
    average_gain = np.mean(gains[:period])
    average_loss = np.mean(losses[:period])

    def value(gain: float, loss: float) -> float:
        if not np.isfinite(gain) or not np.isfinite(loss):
            return np.nan
        if loss == 0:
            return 50.0 if gain == 0 else 100.0
        if gain == 0:
            return 0.0
        return 100.0 - 100.0 / (1.0 + gain / loss)

    result[period] = value(average_gain, average_loss)
    for position in range(period + 1, len(close)):
        average_gain = ((period - 1) * average_gain + gains[position - 1]) / period
        average_loss = ((period - 1) * average_loss + losses[position - 1]) / period
        result[position] = value(average_gain, average_loss)
    return pd.Series(result, index=close.index)


def _segment_features(segment: pd.DataFrame) -> pd.DataFrame:
    """Calculate one uninterrupted, valid, chronologically ordered segment."""
    close = segment["Close"]
    volume = segment["Volume"]
    values = pd.DataFrame(index=segment.index)
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        values["return_1d"] = close / close.shift(1) - 1.0
        values["price_range"] = (segment["High"] - segment["Low"]) / close
        values["volume_change"] = volume / volume.shift(1).where(volume.shift(1).ne(0)) - 1.0
        values["SMA5"] = close.rolling(window=5, min_periods=5).mean()
        values["SMA20"] = close.rolling(window=20, min_periods=20).mean()
        values["sma5_distance"] = (close - values["SMA5"]) / values["SMA5"]
        values["sma20_distance"] = (close - values["SMA20"]) / values["SMA20"]
        values["momentum_5d"] = close / close.shift(5) - 1.0
        values["volatility_10d"] = values["return_1d"].rolling(window=10, min_periods=10).std(ddof=STD_DDOF)
        values["rsi14"] = _wilder_rsi(close)
        values["EMA12"] = close.ewm(span=12, adjust=False, min_periods=12, ignore_na=False).mean()
        values["EMA26"] = close.ewm(span=26, adjust=False, min_periods=26, ignore_na=False).mean()
        values["macd"] = values["EMA12"] - values["EMA26"]
        deviation = close.rolling(window=20, min_periods=20).std(ddof=STD_DDOF)
        values["BBLower"] = values["SMA20"] - 2.0 * deviation
        values["BBUpper"] = values["SMA20"] + 2.0 * deviation
        width = values["BBUpper"] - values["BBLower"]
        values["bb_position"] = (close - values["BBLower"]) / width.where(width.ne(0))
    return values.replace([np.inf, -np.inf], np.nan)


def compute_features(clean: pd.DataFrame) -> pd.DataFrame:
    """Return all observations, ten causal features, and auditable eligibility.

    All rolling windows require a full window, both standard deviations use
    ddof=0, and EMA state starts at the segment's first close with adjust=False.
    Any missing expected session or invalid row restarts *all* indicator state.
    Invalid rows have SegmentId/HistoryCount 0; valid segments are numbered from
    1 independently for each stock. A valid feature row requires 60 consecutive
    observations and ten finite numerical features. Earlier values stay visible
    in this full table; they are not eligible model rows.

    Calendar failures propagate without a weekday fallback. For future inference
    pass the full stored past series (or a separately validated carried state),
    rather than restarting recursive RSI/EMA calculations at a chart boundary.
    """
    frame = normalize_clean_input(clean)
    for column in (*FEATURE_COLUMNS, *SUPPORT_COLUMNS):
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

    sessions = expected_sessions(frame["Date"].min().date(), frame["Date"].max().date())
    session_dates = set(sessions)
    preceding = {day: sessions[position - 1] if position else None
                 for position, day in enumerate(sessions)}
    issues: dict[int, list[str]] = {}
    for _, stock in frame.groupby("Ticker", sort=False):
        segment_id = 0
        history_count = 0
        active = False
        previous_observed: date | None = None
        previous_invalid = False
        for index, row in stock.iterrows():
            day = row["Date"].date()
            reasons = _input_issues(row, session_dates)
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
            values = _segment_features(segment)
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
