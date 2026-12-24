# Risk outlook — design, formal evaluation and integration

## Why it was added

Daily direction forecasting proved close to chance:
- 0.499 Macro F1 in the locked final test;
- 52.1% on 50 never-seen stocks;
- higher probabilities were not more accurate.

A pilot showed that the *size* of future price moves is far more predictable. The framework therefore leads with a risk outlook, and the direction forecast is kept as a clearly labelled secondary signal. This is an extension beyond the original proposal, driven by the evaluation evidence.

## Design (fixed before testing)

| Item | Setting |
| --- | --- |
| Target | Typical daily move over the next 20 trading sessions: the standard deviation of daily returns, in % |
| Estimator | The same measure over the last 20 completed sessions. In the pilot, a machine-learning model was no better than this simple, transparent rule |
| Usual level | The same measure over the last 250 sessions, shown for context ("lower than usual", "about usual", "higher than usual" at ratios of 0.8 and 1.25) |
| Levels | Low under ±1.75% a day, Medium ±1.75–3.5%, High over ±3.5% |
| Calibration | Cut-offs from `python -m src.risk_evaluation calibrate`: the terciles 1.786 and 3.410 of 155,089 rows (99 training-group stocks, input dates up to 2024-07-11), rounded to 0.25 |
| Reliability rule | Good if correlation ≥ 0.60 and level accuracy ≥ 0.55; Moderate if ≥ 0.40 and ≥ 0.45; Low otherwise |

The estimator, cut-offs and rule were committed to Git (commit `7822393`) **before** the formal test was run.

## Formal evaluation (`python -m src.risk_evaluation evaluate`)

- **Main test:** input dates 2024-07-12 onwards, whose 20-session future ends by 2025-12-31.
- **Confirmation:** 2026.
- **Report:** `reports/generalisation_20261118T150706Z/risk_evaluation.json`. All 277 protected files were unchanged.

| Group | Period | Rows | Correlation (log) | Within ±50% | Level accuracy | "High" correct | Rule result |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| **50 holdout stocks** | **Jul 2024 – Dec 2025** | 17,500 | **0.78** | 60% | **67%** | 74% | **Good** |
| 50 holdout stocks | 2026 | 10,050 | 0.81 | 67% | 71% | 77% | Good |
| 100 training stocks | Jul 2024 – Dec 2025 | 34,935 | 0.75 | 62% | 67% | 74% | |
| 100 training stocks | 2026 | 20,100 | 0.78 | 67% | 72% | 79% | |
| 5 evaluated stocks | Jul 2024 – Dec 2025 | 1,750 | 0.55 | 66% | 57% | 43% | Moderate |
| 5 evaluated stocks | 2026 | 1,005 | 0.08 | 66% | 54% | — | (weaker) |

Guessing gets 33% of levels right; always choosing the training majority level got 32–39%.

**Honest notes:**

- **The first run reported a correlation of "nan".** A handful of 20-session windows showed no price movement at all (a suspended or very thinly traded stock), so their logarithm was undefined.
  - Those rows (9 of 17,500 in the main test) are now excluded from log-based measures and reported.
  - A rank correlation over every row gives the same answer (0.78).
  - The cut-offs and rule were not changed. The first-run file is kept as `risk_evaluation_first_run_nan.json`.
- **A simple "past year's volatility" baseline chose the level slightly more often correctly** (73% main test, 77% in 2026). The pre-declared estimator was kept so that the evaluation stays fair. The page also shows the stock's usual move, and a blended estimator is possible future work.
- **For the five large, stable tech stocks the outlook is only Moderate**, because their risk changes little; the page labels it so. Most of the predictive value lies in telling calmer and riskier stocks apart.

## Integration

- **Stock page.** A "Risk outlook · next 20 trading days" panel now leads the page: level, expected daily move, usual move and reliability (Good for applied stocks, Moderate for the five evaluated ones). The direction forecast follows as the "Next-trading-day direction signal", marked as secondary.
- **Watchlist.** A "Risk (next 20 days)" column; the direction column now notes its low reliability.
- **Assistant.** It receives the risk outlook facts and a rule to report the level, the move size and its own reliability, never as a buy or sell suggestion. Asked about TSLA, it reported High risk, ±3.75% against a usual ±2.87%, Good reliability, 67 in 100 and correlation 0.78, all correct.
- **Tests.** `tests/test_risk.py` covers the estimator, levels, short or invalid history, the alignment of the future window, the evidence figures against the report and panel rendering, plus watchlist and assistant checks. The full suite passes.
