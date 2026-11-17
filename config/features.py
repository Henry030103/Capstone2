"""Fixed Stage 3 numerical definitions, selected before inspecting outcomes."""

FEATURE_VERSION = "daily-ten-v1"
MIN_HISTORY_SESSIONS = 60
STD_DDOF = 0
RESEARCH_SNAPSHOT_ID = "research_20261029T131113911416Z_274351db"

FEATURE_COLUMNS = (
    "return_1d", "price_range", "volume_change", "sma5_distance",
    "sma20_distance", "momentum_5d", "volatility_10d", "rsi14", "macd",
    "bb_position",
)

FEATURE_DEFINITIONS = {
    "return_1d": {"formula": "Close[t] / Close[t-1] - 1", "unit": "decimal return"},
    "price_range": {"formula": "(High[t] - Low[t]) / Close[t]", "unit": "decimal ratio"},
    "volume_change": {"formula": "Volume[t] / Volume[t-1] - 1", "unit": "decimal change"},
    "sma5_distance": {"formula": "(Close[t] - SMA5[t]) / SMA5[t]", "unit": "decimal ratio"},
    "sma20_distance": {"formula": "(Close[t] - SMA20[t]) / SMA20[t]", "unit": "decimal ratio"},
    "momentum_5d": {"formula": "Close[t] / Close[t-5] - 1", "unit": "decimal return"},
    "volatility_10d": {"formula": "population standard deviation of 10 one-session returns", "unit": "decimal return"},
    "rsi14": {"formula": "100 - 100 / (1 + Wilder average gain / Wilder average loss)", "unit": "index points"},
    "macd": {"formula": "EMA12(Close) - EMA26(Close)", "unit": "USD"},
    "bb_position": {"formula": "(Close - (SMA20 - 2*std20)) / (4*std20)", "unit": "unclipped decimal ratio"},
}


def feature_configuration() -> dict:
    """Serializable definition; changing conventions requires a new version."""
    return {
        "feature_version": FEATURE_VERSION,
        "feature_columns": list(FEATURE_COLUMNS),
        "definitions": FEATURE_DEFINITIONS,
        "minimum_history_sessions": MIN_HISTORY_SESSIONS,
        "rolling_min_periods": "equal to the full window length",
        "standard_deviation_ddof": STD_DDOF,
        "ema": {"adjust": False, "alpha": "2/(span+1)", "seed": "first close in each consecutive valid segment", "min_periods": "span"},
        "rsi": {"period": 14, "seed": "arithmetic averages of first 14 gains/losses from 15 closes", "smoothing": "(13*previous_average + current_gain_or_loss)/14", "zero_loss_only": 100, "zero_gain_only": 0, "both_zero": 50},
        "missing_session_policy": "restart all rolling/EMA/RSI state after any missing expected exchange session or invalid input row; require 60 new consecutive valid observations",
        "undefined_calculations": "NaN with audit reasons; no price filling, imputation, clipping, or arbitrary zeros",
        "future_inference_history": "use full stored past history, or explicitly validated carried recursive state; 60 observations is a minimum, not a replacement for EMA/RSI state",
        "split": {"train": "floor(70*N/100)", "validation": "floor(15*N/100)", "test": "remaining dates", "basis": "eligible unique feature dates before examining label outcomes"},
        "folds": {"count": 3, "scheme": "four consecutive training-date blocks; remainder dates assigned to earliest blocks"},
    }
