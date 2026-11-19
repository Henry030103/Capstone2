"""Bursa Malaysia test design, fixed (and committed to Git) before the test was run.

Question: do the two signals built and tested on US stocks also work on
Bursa Malaysia stocks? Nothing is retrained or re-tuned for Malaysia.

Signals tested, unchanged
    * Direction: the saved Stage 4 Logistic Regression (the Bursa ticker is
      unknown to it and ignored, as for applied US stocks).
    * Risk outlook: the same estimator, horizon and Low/Medium/High cut-offs
      (1.75% / 3.5%) calibrated on US stocks (config/risk_model.py).

Stock groups (Bursa list = committed snapshot reference/bursa_stocks.csv)
    * random_50: the snapshot shuffled with seed 42; the first 50 stocks that
      have enough clean data are accepted (rejections are recorded).
    * top_100: the 100 largest stocks by market value (the default dashboard view).

Periods (same as the US tests)
    * Direction: input dates from 2026-01-02 (after the locked research period).
    * Risk: main test July 2024 – December 2025; confirmation January 2026 onwards.

Pre-declared rules
    * Direction reliability stays "Low", as for US stocks. The panel shows the
      measured Bursa accuracy. If the model does not beat the "same direction as
      yesterday" baseline on accuracy, the panel says so plainly.
    * Risk reliability uses the same rule as US (config.risk_model.RELIABILITY_RULE):
      Good if correlation >= 0.60 and level accuracy >= 0.55; Moderate if >= 0.40
      and >= 0.45; otherwise Low. It is decided on random_50, main test period.
    * Which evidence a stock page shows: Top-100 stocks show the top_100 result;
      every other Bursa stock shows the random_50 result.
"""

from datetime import date

SEED = 42
RANDOM_STOCKS = 50
TOP_STOCKS = 100
MAX_CANDIDATES = 200

DIRECTION_TEST_FIRST_INPUT = date(2026, 1, 2)
MIN_DIRECTION_TEST_ROWS = 100           # eligible, labelled 2026 rows needed for a stock to be accepted

RISK_TEST_START, RISK_TEST_END = date(2024, 7, 12), date(2025, 12, 31)
RISK_CONFIRM_START = date(2026, 1, 2)


# --------------------------------------------------------------------------- results (filled in after the test)

# Copied from the report. The headline risk reliability for every Bursa stock is the pre-declared
# random_50 main-test result ("reliability"); each group's own rule result is kept for reference.
EVIDENCE: dict | None = {
    "report": "reports/bursa_20261119T052721Z/report.json",
    "direction_test_period": "January\u2013November 2026",
    "risk_test_period": "July 2024 \u2013 December 2025",
    "random_50": {
        "direction": {
            "stocks": 50,
            "rows": 7537,
            "accuracy": 0.5445137322542125,
            "macro_f1": 0.5407978126841002,
            "baseline": 0.427358365397373,
            "majority_baseline": 0.5256733448321613,
            "beats_baseline": True
        },
        "risk": {
            "stocks": 50,
            "correlation": 0.5600093705798248,
            "level_accuracy": 0.5613588110403397,
            "always_majority_accuracy": 0.40448892932969366,
            "past_year_level_accuracy": 0.5441310282074613,
            "confirm_2026_correlation": 0.6750922022730527,
            "confirm_2026_level_accuracy": 0.6477948717948718,
            "rule_result_main_test": "Moderate",
            "rule_result_confirmation": "Good",
            "reliability": "Moderate"
        }
    },
    "top_100": {
        "direction": {
            "stocks": 96,
            "rows": 17873,
            "accuracy": 0.5276114810048677,
            "macro_f1": 0.5185951794297433,
            "baseline": 0.45235830582442793,
            "majority_baseline": 0.4853689923348067,
            "beats_baseline": True
        },
        "risk": {
            "stocks": 96,
            "correlation": 0.6306782990110782,
            "level_accuracy": 0.6722372964972866,
            "always_majority_accuracy": 0.6217316230883079,
            "past_year_level_accuracy": 0.693327577701036,
            "confirm_2026_correlation": 0.6319059841198047,
            "confirm_2026_level_accuracy": 0.6776175213675214,
            "rule_result_main_test": "Good",
            "rule_result_confirmation": "Good",
            "reliability": "Moderate"
        }
    }
}

GROUP_LABELS = {"top_100": "of the 100 largest Bursa stocks", "random_50": "randomly chosen Bursa stocks"}


def _group(rank: int | None) -> str:
    """Top-100 stocks show the top_100 result; every other Bursa stock shows the random_50 result."""
    return "top_100" if rank is not None and rank <= TOP_STOCKS else "random_50"


def direction_evidence(rank: int | None) -> dict | None:
    if not EVIDENCE:
        return None
    name = _group(rank)
    return {**EVIDENCE[name]["direction"], "group": name, "group_label": GROUP_LABELS[name],
            "test_period": EVIDENCE["direction_test_period"]}


def risk_evidence(rank: int | None) -> dict | None:
    if not EVIDENCE:
        return None
    name = _group(rank)
    return {**EVIDENCE[name]["risk"], "group": name, "group_label": GROUP_LABELS[name],
            "test_period": EVIDENCE["risk_test_period"]}
