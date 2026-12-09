| Group | Approach | Rows | Accuracy | Macro F1 | Gain vs C (95% interval) |
| --- | --- | ---: | ---: | ---: | --- |
| holdout_stocks_2026 (50 stocks) | C: control (price and volume only) | 10,629 | 0.528 | 0.525 | - |
| holdout_stocks_2026 (50 stocks) | D: + sector | 10,629 | 0.519 | 0.519 | -0.98 pts (-2.32 to +0.33) |
| holdout_stocks_2026 (50 stocks) | D2: + industry (exploratory) | 10,629 | 0.525 | 0.524 | -0.33 pts (-1.54 to +0.91) |
| holdout_stocks_2026 (50 stocks) | Baseline: same direction as yesterday | 10,629 | 0.478 | 0.477 | - |
| training_stocks_2026 (100 stocks) | C: control (price and volume only) | 21,289 | 0.526 | 0.526 | - |
| training_stocks_2026 (100 stocks) | D: + sector | 21,289 | 0.527 | 0.526 | +0.10 pts (-0.14 to +0.34) |
| training_stocks_2026 (100 stocks) | D2: + industry (exploratory) | 21,289 | 0.526 | 0.526 | +0.01 pts (-0.22 to +0.24) |
| training_stocks_2026 (100 stocks) | Baseline: same direction as yesterday | 21,289 | 0.482 | 0.482 | - |
| evaluated_five_2026 (5 stocks) | C: control (price and volume only) | 1,162 | 0.497 | 0.495 | - |
| evaluated_five_2026 (5 stocks) | D: + sector | 1,162 | 0.497 | 0.490 | +0.00 pts (-2.14 to +2.23) |
| evaluated_five_2026 (5 stocks) | D2: + industry (exploratory) | 1,162 | 0.490 | 0.484 | -0.69 pts (-3.96 to +2.66) |
| evaluated_five_2026 (5 stocks) | Baseline: same direction as yesterday | 1,162 | 0.498 | 0.498 | - |

**Decision (declared in advance):** holdout gain -0.98 points, 95% interval -2.32 to +0.33, required at least +1.0 with the interval above zero -> **no reliable improvement**.
