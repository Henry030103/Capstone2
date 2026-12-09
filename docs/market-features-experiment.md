# Market-wide inputs experiment (extension)

**Question.** Would adding market-wide information to the next-trading-day direction model make it more accurate?

**Status.** The plan below was committed **before** the experiment was run. Results are added at the end after the run.

## Why this is separate from the website

The live model, the research modules and the locked evaluation are not touched. The experiment re-uses the earlier generalisation test ([generalisation-results.md](generalisation-results.md)) and changes one thing: the inputs. Its code is `src/market_features_experiment.py`; its data is stored under `data/experiments/market_features` and is not committed. The saved model, research data, monitoring data and history files are hashed before and after the run and must be unchanged.

## Design

| Item | Setting |
|---|---|
| Stocks | The same 100 training stocks and 50 holdout stocks as the generalisation test (fixed seed, never the five evaluated stocks) |
| Prices | The same cached, validated daily prices (no refresh, so the test window is the same) |
| Training | Input dates up to 2025-12-30 (100 stocks) |
| Test | 2026 input dates, on the 50 holdout stocks (main result), the 100 training stocks, and the five evaluated stocks (for reference) |
| Model | Logistic Regression, C = 0.01, balanced classes, median imputation, scaling and stock identity; identical settings for both models |
| Control (C) | The nine price-and-volume inputs of the current model |
| Market model (D) | The control plus six market-wide inputs |
| Rows | Rows with no market data are dropped for both models, so both are scored on identical rows |

**Market inputs.** All are known at the close of the input date; the target is the next trading day, so there is no look-ahead.

| Input | Meaning | Source |
|---|---|---|
| `mkt_return_1d`, `mkt_return_5d` | S&P 500 return over 1 and 5 sessions | ^GSPC |
| `rel_return_1d` | The stock's one-day return minus the S&P 500's | stock and ^GSPC |
| `vix_level`, `vix_change_1d` | The VIX close and its one-day change | ^VIX |
| `yield_change_1d` | One-day change in the 10-year Treasury yield (percentage points) | ^TNX |

## Decision rule (declared in advance)

The market inputs count as an **improvement** only if, on the 50 holdout stocks in 2026:

1. D's accuracy is at least **1.0 percentage point** above C's, **and**
2. the 95% interval of the difference, found by resampling whole trading dates 2,000 times, is **above zero**.

Dates are resampled, not rows, because stocks move together on the same day. Anything else is reported as *no reliable improvement*. Three variants (index only, VIX only, yield only) are exploratory and are not used for the decision.

## What is not tested

Company profile, quarterly financial statements and news are not included. Free sources do not provide enough dated history for about 150 stocks, and a report or headline used before its release time would leak the answer into the training data.

## Results

*(added after the run)*
