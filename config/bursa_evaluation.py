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
