# Market-wide inputs experiment (extension)

**Question.** Would adding market-wide information to the next-trading-day direction model make it more accurate?

**Status.** Run on 9 December 2026. The plan and decision rule were committed (abde35a) **before** the run. **Result: no reliable improvement.**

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

### Outcome

**Adding market-wide inputs did not help.** On the 50 holdout stocks in 2026 the control scored 52.9% and the market model 51.2%, a change of **-1.7 percentage points** (95% interval -3.6 to +0.1). The decision rule asked for at least +1.0 point with the interval above zero, so the answer is **no reliable improvement**. The control reproduces the earlier pilot (52.8% earlier, 52.9% here, on slightly fewer rows because days without market data were dropped).

| Group (2026) | Rows | C: control | D: + market | Change (95% interval) |
|---|---:|---:|---:|---|
| 50 holdout stocks (decision) | 10,433 | 52.9% | 51.2% | -1.72 pts (-3.58 to +0.13) |
| 100 training stocks | 20,906 | 52.6% | 52.1% | -0.46 pts (-1.32 to +0.36) |
| 5 evaluated stocks | 1,090 | 49.6% | 48.5% | -1.10 pts (-4.96 to +2.66) |

For reference, "same direction as yesterday" scored 47.7%, 48.2% and 49.5% on the same three groups.

Exploratory variants on the holdout stocks (not used for the decision):

| Added inputs | Accuracy | Change vs control (95% interval) |
|---|---:|---|
| S&P 500 only | 52.8% | -0.12 pts (-0.76 to +0.56) |
| VIX only | 52.8% | -0.16 pts (-1.45 to +1.09) |
| 10-year yield only | 52.2% | -0.76 pts (-2.07 to +0.65) |

### What this means

- Day-level market information did not make next-day direction easier to predict. Every variant landed within about two points of the control, and none was better beyond chance variation.
- The full six-input model was the weakest. A plausible reason is that these inputs carry the *same* number for every stock on a given day, and the model can fit that day-level pattern in the training years without it carrying over to 2026. This is an explanation, not something this experiment tested.
- The result supports keeping the current model: its simple price-and-volume inputs are not improved by market-wide data, so this experiment gives no evidence that missing market context explains the near-chance direction accuracy.
- Limits: one test year (2026), one model type (Logistic Regression), 50 holdout stocks. A different model or more history could behave differently. Company profile, financial statements and news were not tested (see above).

Integrity check: 536 protected files (saved model, research data, monitoring data, history) were hashed before and after the run and are unchanged. Full output: `reports/market_features_20261209T072353Z/`.
