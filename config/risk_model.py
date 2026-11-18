"""Risk outlook settings, fixed before evaluation.

The estimator and the reliability rule below were declared before the formal
test. LEVEL_CUTOFFS come from ``python -m src.risk_evaluation calibrate``, which
uses only the 100 training-group stocks and input dates up to 2024-07-11 (the
end of the Stage 3 training period). They were frozen here before
``python -m src.risk_evaluation evaluate`` was run.
"""

HORIZON_SESSIONS = 20          # forecast window: the next 20 trading sessions (about one month)
RECENT_SESSIONS = 20           # estimator: standard deviation of the last 20 daily returns
USUAL_SESSIONS = 250           # the stock's usual level: last 250 sessions (about one year)
USUAL_MIN_SESSIONS = 200

LEVEL_CUTOFFS = (1.75, 3.5)     # % daily move; terciles 1.786 / 3.410 of 155,089 training rows (99 stocks), rounded to 0.25

LOWER_THAN_USUAL = 0.8         # recent / usual below this -> "lower than usual"
HIGHER_THAN_USUAL = 1.25       # above this -> "higher than usual"

# Pre-declared reliability rule (applied to the holdout stocks in the formal test period):
#   Good     if correlation(log expected, log realised) >= 0.60 and level accuracy >= 0.55
#   Moderate if correlation >= 0.40 and level accuracy >= 0.45
#   Low      otherwise
RELIABILITY_RULE = {"Good": (0.60, 0.55), "Moderate": (0.40, 0.45)}

EVIDENCE = {                   # copied from reports/generalisation_20261118T150706Z/risk_evaluation.json
    "report": "reports/generalisation_20261118T150706Z/risk_evaluation.json",
    "holdout_stocks": 50, "test_period": "July 2024 – December 2025",
    "correlation": 0.7782634641857783, "level_accuracy": 0.6661142857142857,
    "high_precision": 0.7393285735986632, "reliability": "Good",
    "confirm_2026_correlation": 0.8051485663630321, "confirm_2026_level_accuracy": 0.7148258706467662,
    "evaluated_five_level_accuracy": 0.568, "evaluated_five_reliability": "Moderate",
}


def reliability_for(evaluated_stock: bool) -> str:
    """Pre-declared rule results: Good on the 50 holdout stocks; Moderate on the five evaluated stocks."""
    return EVIDENCE["evaluated_five_reliability"] if evaluated_stock else EVIDENCE["reliability"]
