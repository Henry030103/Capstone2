# Company-profile (sector) experiment (extension)

**Question.** Would telling the model which sector a company belongs to make the next-trading-day direction forecast more accurate?

**Status.** The plan below was committed **before** the experiment was run. Results are added at the end after the run.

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

*(added after the run)*
