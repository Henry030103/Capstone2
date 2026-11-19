"""Stage 10 known-answer checks (proposal Section 3.5.4: "known sample data with manually
checked results").

Three kinds of evidence that the ten features are calculated correctly:

1. small hand-worked examples whose answers can be checked with a calculator;
2. Wilder's published RSI worked example (the 14-day table reproduced in many textbooks
   and on StockCharts), where the first two RSI values are 70.53 and 66.32;
3. an independent re-implementation written with plain loops (no pandas rolling or ewm),
   compared with the dashboard's features on synthetic data and, when present, on the
   real saved AAPL and Maybank histories.

The spreadsheet in reports/stage10/known_answers_AAPL.xlsx repeats check 3 with Excel
formulas, for checking by hand (``python -m src.known_answers``).
"""

from datetime import date
import math

import numpy as np
import pandas as pd
import pytest

from config.datasets import PROJECT_ROOT
from src import features, market_calendar, market_data, markets, storage

FEATURES = ["return_1d", "price_range", "volume_change", "sma5_distance", "sma20_distance",
            "momentum_5d", "volatility_10d", "rsi14", "macd", "bb_position"]


# --------------------------------------------------------------------------- independent loops

def _mean(values):
    return sum(values) / len(values)


def _pstdev(values):
    centre = _mean(values)
    return math.sqrt(sum((v - centre) ** 2 for v in values) / len(values))


def _ema(values, span):
    alpha, result, state = 2 / (span + 1), [], None
    for value in values:
        state = value if state is None else alpha * value + (1 - alpha) * state
        result.append(state)
    return result


def _rsi(closes, period=14):
    out = [math.nan] * len(closes)
    if len(closes) <= period:
        return out
    changes = [b - a for a, b in zip(closes, closes[1:])]
    gain = _mean([max(c, 0) for c in changes[:period]])
    loss = _mean([max(-c, 0) for c in changes[:period]])

    def value(g, l):
        if l == 0:
            return 50.0 if g == 0 else 100.0
        return 0.0 if g == 0 else 100 - 100 / (1 + g / l)

    out[period] = value(gain, loss)
    for i in range(period + 1, len(closes)):
        gain = ((period - 1) * gain + max(changes[i - 1], 0)) / period
        loss = ((period - 1) * loss + max(-changes[i - 1], 0)) / period
        out[i] = value(gain, loss)
    return out


def independent_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Plain-loop version of the ten features for one uninterrupted history."""
    close, high, low, volume = (frame[c].astype(float).tolist() for c in ("Close", "High", "Low", "Volume"))
    n = len(close)
    returns = [math.nan] + [close[i] / close[i - 1] - 1 for i in range(1, n)]
    ema12, ema26, rsi = _ema(close, 12), _ema(close, 26), _rsi(close)
    rows = []
    for i in range(n):
        sma5 = _mean(close[i - 4:i + 1]) if i >= 4 else math.nan
        sma20 = _mean(close[i - 19:i + 1]) if i >= 19 else math.nan
        dev20 = _pstdev(close[i - 19:i + 1]) if i >= 19 else math.nan
        lower, upper = sma20 - 2 * dev20, sma20 + 2 * dev20
        rows.append({
            "return_1d": returns[i],
            "price_range": (high[i] - low[i]) / close[i],
            "volume_change": volume[i] / volume[i - 1] - 1 if i and volume[i - 1] else math.nan,
            "sma5_distance": (close[i] - sma5) / sma5,
            "sma20_distance": (close[i] - sma20) / sma20,
            "momentum_5d": close[i] / close[i - 5] - 1 if i >= 5 else math.nan,
            "volatility_10d": _pstdev(returns[i - 9:i + 1]) if i >= 10 else math.nan,
            "rsi14": rsi[i],
            "macd": (ema12[i] - ema26[i]) if i >= 25 else math.nan,
            "bb_position": (close[i] - lower) / (upper - lower) if i >= 19 and upper != lower else math.nan,
        })
    return pd.DataFrame(rows, index=frame.index)


def _synthetic(sessions, seed=7):
    rng = np.random.default_rng(seed)
    close = 100 * np.cumprod(1 + rng.normal(0, 0.015, len(sessions)))
    opening = close * (1 + rng.normal(0, 0.005, len(sessions)))        # a valid bar: Low <= Open, Close <= High
    return pd.DataFrame({"Date": pd.to_datetime(sessions), "Ticker": "AAPL", "Open": opening,
                         "High": np.maximum(opening, close) * (1 + rng.uniform(0.001, 0.02, len(sessions))),
                         "Low": np.minimum(opening, close) * (1 - rng.uniform(0.001, 0.02, len(sessions))), "Close": close,
                         "Volume": rng.integers(1_000_000, 5_000_000, len(sessions)).astype(float)})


def _compare(dashboard: pd.DataFrame, expected: pd.DataFrame):
    for column in FEATURES:
        got, want = dashboard[column].to_numpy(float), expected[column].to_numpy(float)
        both = ~np.isnan(want)
        assert both.sum() > 0, column
        np.testing.assert_allclose(got[both], want[both], rtol=1e-9, atol=1e-10, err_msg=column)


# --------------------------------------------------------------------------- 1. hand-worked

def test_hand_worked_examples():
    closes = [10.0, 11.0, 12.0, 13.0, 14.0, 15.0]
    loop = independent_features(pd.DataFrame({"Close": closes, "High": [c + 1 for c in closes],
                                              "Low": [c - 1 for c in closes], "Volume": [100, 150, 150, 0, 50, 75]}))
    assert loop.loc[1, "return_1d"] == pytest.approx(0.10)                 # 11 / 10 - 1
    assert loop.loc[4, "sma5_distance"] == pytest.approx((14 - 12) / 12)    # SMA5 of 10..14 is 12
    assert loop.loc[5, "momentum_5d"] == pytest.approx(0.5)                 # 15 / 10 - 1
    assert loop.loc[0, "price_range"] == pytest.approx(0.2)                 # (11 - 9) / 10
    assert loop.loc[1, "volume_change"] == pytest.approx(0.5)               # 150 / 100 - 1
    assert math.isnan(loop.loc[4, "volume_change"])                          # previous volume 0: undefined
    rising = list(range(1, 17))
    assert _rsi(rising)[14] == 100.0 and _rsi([5.0] * 16)[14] == 50.0       # only gains / no change


# --------------------------------------------------------------------------- 2. Wilder's worked example

WILDER_CLOSES = [44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4245, 45.8433, 46.0826,
                 45.8931, 46.0328, 45.6140, 46.2820, 46.2820, 46.0028, 46.0328, 46.4116]


def test_rsi_matches_wilders_published_worked_example():
    dashboard = features._wilder_rsi(pd.Series(WILDER_CLOSES)).to_numpy()
    assert dashboard[14] == pytest.approx(70.53, abs=0.01)
    assert dashboard[15] == pytest.approx(66.32, abs=0.01)
    np.testing.assert_allclose(dashboard[14:], _rsi(WILDER_CLOSES)[14:], rtol=1e-12)


# --------------------------------------------------------------------------- 3. independent re-implementation

def test_dashboard_features_match_independent_loops_on_synthetic_us_history():
    sessions = market_calendar.expected_sessions(date(2024, 1, 2), date(2024, 12, 31))
    frame = _synthetic(sessions)
    _compare(market_data.compute_features(frame, "AAPL"), independent_features(frame))


def test_dashboard_features_match_independent_loops_on_synthetic_bursa_history():
    sessions = markets.expected_sessions(markets.MY, date(2024, 1, 2), date(2024, 12, 31))
    frame = _synthetic(sessions, seed=11).assign(Ticker="MY.1155")
    _compare(market_data.compute_features(frame, "MY.1155"), independent_features(frame))


@pytest.mark.parametrize("ticker", ["AAPL", "MY.1155"])
def test_dashboard_features_match_independent_loops_on_real_saved_history(ticker):
    if not (PROJECT_ROOT / "data" / "monitoring" / ticker).exists():
        pytest.skip("real saved data not present")
    clean, _ = storage.load_monitoring(ticker)
    computed = market_data.compute_features(clean, ticker)
    last = computed.loc[computed["SegmentId"] == computed["SegmentId"].max()]   # latest uninterrupted history
    assert len(last) >= 60
    _compare(last, independent_features(last))
