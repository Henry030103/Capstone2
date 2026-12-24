# Company-profile (sector) experiment (extension)

**Question.** Would telling the model which sector a company belongs to make the next-trading-day direction forecast more accurate?

**Status.** Run on 9 December 2026. The plan and decision rule were committed (3d65976) **before** the run. **Result: no reliable improvement.**

## Why this is separate from the website

Same arrangement as the [market-wide inputs experiment](market-features-experiment.md). The live model, the research modules and the locked evaluation are not touched. The code is `src/profile_features_experiment.py`; its data is stored under `data/experiments/profile_features` and is not committed. The saved model, research data, monitoring data and history files are hashed before and after the run and must be unchanged.

## Design

| Item | Setting |
|---|---|
| Stocks, prices, split | Exactly as in the market-wide experiment: the same 100 training and 50 holdout stocks, cached prices, training on input dates up to 2025-12-30 and testing on 2026 |
| Model | Logistic Regression, C = 0.01, balanced classes, median imputation, scaling and one-hot categories; identical settings for both models |
| Control (C) | The nine price-and-volume inputs and the stock identity |
| Sector model (D) | The control plus the company's **sector** as a category |
| Exploratory (D2) | The control plus the company's **industry** instead of sector (many categories; not used for the decision) |
| Test groups | 50 holdout stocks (main result), 100 training stocks, five evaluated stocks (reference) |

**Source and limits.** Sector and industry come from the Yahoo Finance company profile as it is today. They do not change over time, so they are applied to every date of a stock. A company that changed sector in the past is labelled with its current sector. Stocks with no profile are labelled "Unknown" for both models.

## Decision rule (declared in advance)

The sector counts as an **improvement** only if, on the 50 holdout stocks in 2026:

1. D's accuracy is at least **1.0 percentage point** above C's, **and**
2. the 95% interval of the difference, found by resampling whole trading dates 2,000 times, is **above zero**.

Anything else is reported as *no reliable improvement*.

## What is not tested

Quarterly financial statements and news are not included, for the reasons given in the market-wide experiment.

## Results

### Outcome

**Adding the sector did not help.** On the 50 holdout stocks in 2026 the control scored 52.8% and the sector model 51.9%, a change of **-1.0 percentage point** (95% interval -2.3 to +0.3). The decision rule asked for at least +1.0 point with the interval above zero, so the answer is **no reliable improvement**. The control matches the earlier pilot exactly (52.8% on the same 10,629 rows).

| Group (2026) | Rows | C: control | D: + sector | Change (95% interval) |
|---|---:|---:|---:|---|
| 50 holdout stocks (decision) | 10,629 | 52.8% | 51.9% | -0.98 pts (-2.32 to +0.33) |
| 100 training stocks | 21,289 | 52.6% | 52.7% | +0.10 pts (-0.14 to +0.34) |
| 5 evaluated stocks | 1,162 | 49.7% | 49.7% | +0.00 pts (-2.14 to +2.23) |

Exploratory (not used for the decision), adding industry instead of sector: 52.5% on the holdout stocks (-0.33 points, interval -1.54 to +0.91).

All 155 stocks had a sector (11 sectors, 66 industries). Financial Services (43), Healthcare (28) and Technology (23) were the largest groups.

### What this means

- Knowing the sector did not make next-day direction easier to predict. Every change was within chance variation of zero, and the only visible difference was a small loss on the holdout stocks.
- This was expected for this kind of model: a sector label can only shift the model's overall lean towards "up" or "down" for that group. It cannot say anything about tomorrow's move.
- Limits: one test year, one model type, 155 stocks, and today's sector applied to past dates (see Design).

### Taken together with the market-wide experiment

Neither market-wide data nor sector information improved next-day direction under the same test. The result supports keeping the current price-and-volume model. Financial statements and news remain untested.

Integrity check: 536 protected files (saved model, research data, monitoring data, history) were hashed before and after the run and are unchanged. Full output: `reports/profile_features_20261209T074043Z/`.
