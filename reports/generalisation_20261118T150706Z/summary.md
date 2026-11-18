| Group | Approach | Rows | Accuracy | Macro F1 | Balanced acc. | Median stock Macro F1 |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| training_stocks_2026 (100 stocks) | B: current model | 21,289 | 0.520 | 0.518 | 0.518 | 0.504 |
| training_stocks_2026 (100 stocks) | C: pilot model (trained on 100 stocks) | 21,289 | 0.526 | 0.526 | 0.526 | 0.420 |
| training_stocks_2026 (100 stocks) | Baseline: same direction as yesterday | 21,289 | 0.482 | 0.482 | 0.482 | 0.479 |
| training_stocks_2026 (100 stocks) | Baseline: always majority class | 21,289 | 0.481 | 0.325 | 0.500 | 0.325 |
| holdout_stocks_2026 (50 stocks) | B: current model | 10,629 | 0.521 | 0.521 | 0.522 | 0.509 |
| holdout_stocks_2026 (50 stocks) | C: pilot model (trained on 100 stocks) | 10,629 | 0.528 | 0.525 | 0.526 | 0.517 |
| holdout_stocks_2026 (50 stocks) | Baseline: same direction as yesterday | 10,629 | 0.478 | 0.477 | 0.478 | 0.475 |
| holdout_stocks_2026 (50 stocks) | Baseline: always majority class | 10,629 | 0.482 | 0.325 | 0.500 | 0.327 |
| evaluated_five_2026 (5 stocks) | B: current model | 1,100 | 0.508 | 0.508 | 0.508 | 0.495 |
| evaluated_five_2026 (5 stocks) | C: pilot model (trained on 100 stocks) | 1,100 | 0.497 | 0.495 | 0.497 | 0.485 |
| evaluated_five_2026 (5 stocks) | Baseline: same direction as yesterday | 1,100 | 0.497 | 0.497 | 0.497 | 0.500 |
| evaluated_five_2026 (5 stocks) | Baseline: always majority class | 1,100 | 0.495 | 0.331 | 0.500 | 0.329 |
