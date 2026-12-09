| Group | Approach | Rows | Accuracy | Macro F1 | Gain vs C (95% interval) |
| --- | --- | ---: | ---: | ---: | --- |
| holdout_stocks_2026 (50 stocks) | C: control (price and volume only) | 10,433 | 0.529 | 0.526 | — |
| holdout_stocks_2026 (50 stocks) | D: + market-wide inputs | 10,433 | 0.512 | 0.506 | -1.72 pts (-3.58 to +0.13) |
| holdout_stocks_2026 (50 stocks) | D1: + S&P 500 only (exploratory) | 10,433 | 0.528 | 0.524 | -0.12 pts (-0.76 to +0.56) |
| holdout_stocks_2026 (50 stocks) | D2: + VIX only (exploratory) | 10,433 | 0.528 | 0.524 | -0.16 pts (-1.45 to +1.09) |
| holdout_stocks_2026 (50 stocks) | D3: + 10-year yield only (exploratory) | 10,433 | 0.522 | 0.514 | -0.76 pts (-2.07 to +0.65) |
| holdout_stocks_2026 (50 stocks) | Baseline: same direction as yesterday | 10,433 | 0.477 | 0.477 | — |
| training_stocks_2026 (100 stocks) | C: control (price and volume only) | 20,906 | 0.526 | 0.526 | — |
| training_stocks_2026 (100 stocks) | D: + market-wide inputs | 20,906 | 0.521 | 0.520 | -0.46 pts (-1.32 to +0.36) |
| training_stocks_2026 (100 stocks) | D1: + S&P 500 only (exploratory) | 20,906 | 0.527 | 0.526 | +0.07 pts (-0.21 to +0.37) |
| training_stocks_2026 (100 stocks) | D2: + VIX only (exploratory) | 20,906 | 0.525 | 0.525 | -0.05 pts (-0.53 to +0.45) |
| training_stocks_2026 (100 stocks) | D3: + 10-year yield only (exploratory) | 20,906 | 0.526 | 0.525 | +0.01 pts (-0.57 to +0.59) |
| training_stocks_2026 (100 stocks) | Baseline: same direction as yesterday | 20,906 | 0.482 | 0.482 | — |
| evaluated_five_2026 (5 stocks) | C: control (price and volume only) | 1,090 | 0.496 | 0.495 | — |
| evaluated_five_2026 (5 stocks) | D: + market-wide inputs | 1,090 | 0.485 | 0.485 | -1.10 pts (-4.96 to +2.66) |
| evaluated_five_2026 (5 stocks) | D1: + S&P 500 only (exploratory) | 1,090 | 0.486 | 0.484 | -1.01 pts (-2.48 to +0.46) |
| evaluated_five_2026 (5 stocks) | D2: + VIX only (exploratory) | 1,090 | 0.494 | 0.493 | -0.18 pts (-3.12 to +2.57) |
| evaluated_five_2026 (5 stocks) | D3: + 10-year yield only (exploratory) | 1,090 | 0.494 | 0.490 | -0.18 pts (-3.49 to +3.12) |
| evaluated_five_2026 (5 stocks) | Baseline: same direction as yesterday | 1,090 | 0.495 | 0.495 | — |

**Decision (declared in advance):** holdout gain -1.72 points, 95% interval -3.58 to +0.13, required at least +1.0 with the interval above zero → **no reliable improvement**.
