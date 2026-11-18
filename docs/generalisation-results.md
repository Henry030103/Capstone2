# Generalisation experiment — can the model predict stocks beyond the five evaluated ones?

**Command:** `python -m src.generalisation_test`, run on 18 November 2026.
**Report:** `reports/generalisation_20261118T150706Z/` (`report.json`, `summary.md`).

This is a separate experiment. The website, the saved model, the locked final test and all research and monitoring data were unchanged: all 272 protected files had identical hashes before and after.

## Design

- **Stocks.** 150 US stocks drawn at random (seed 42) from the official directory of 5,878, excluding the five evaluated stocks.
  - Each needed at least about one year of eligible history before 2026 and 100 eligible days in 2026.
  - 26 candidates were rejected and replaced, mostly recent listings.
  - **100 training stocks** and **50 holdout stocks**; the holdout stocks were never used for training.
- **Approaches compared:**
  - **B — current model:** the unchanged saved Stage 4 Logistic Regression applied to stocks it never saw. Their ticker is unknown to it and ignored.
  - **C — pilot model:** the same Stage 4 configuration (Logistic Regression, C = 0.01, balanced classes, the same nine features and preprocessing), trained on the 100 training stocks using input dates 2016-03-30 to 2025-12-30 only (175,849 rows). No tuning was done.
  - **Baselines:** "same direction as yesterday", and "always the training majority class".
- **Test period.** All approaches were scored on input dates from 2026-01-02 onwards, which no model had seen. The labels use the strict Stage 3 next-session rule and the features use the locked Stage 3 code.

## Results (2026, data unseen by every model)

| Group | Approach | Rows | Accuracy | Macro F1 | Balanced acc. |
| --- | --- | ---: | ---: | ---: | ---: |
| 100 training stocks | B: current model | 21,289 | 0.520 | 0.518 | 0.518 |
| 100 training stocks | C: pilot model | 21,289 | 0.526 | 0.526 | 0.526 |
| 100 training stocks | Same direction as yesterday | 21,289 | 0.482 | 0.482 | 0.482 |
| **50 holdout stocks** | **B: current model** | 10,629 | **0.521** | **0.521** | 0.522 |
| **50 holdout stocks** | **C: pilot model** | 10,629 | **0.528** | **0.525** | 0.526 |
| 50 holdout stocks | Same direction as yesterday | 10,629 | 0.478 | 0.477 | 0.478 |
| 5 evaluated stocks | B: current model | 1,100 | 0.508 | 0.508 | 0.508 |
| 5 evaluated stocks | C: pilot model | 1,100 | 0.497 | 0.495 | 0.497 |
| 5 evaluated stocks | Same direction as yesterday | 1,100 | 0.497 | 0.497 | 0.500 |

## Per-stock view

| Group | B beats "same direction as yesterday" | C beats it | Median per-stock Macro F1 (B / C) |
| --- | --- | --- | --- |
| Training stocks | 66% of stocks | 27% of stocks | 0.504 / 0.420 |
| Holdout stocks | 62% of stocks | 76% of stocks | 0.509 / 0.517 |

## Interpretation

- **The model's level of performance carries over to other stocks.** On 50 never-seen stocks the current model scored accuracy 0.521 and Macro F1 0.521, slightly above the "same direction as yesterday" baseline (0.477). That is similar to, or slightly better than, its result on the five evaluated stocks in the same period (0.508).
- **Training on 100 stocks (Option C) did not give a meaningful improvement.**
  - On the holdout stocks it was about 0.4–0.7 percentage points higher, which is well within normal variation for about 10,000 correlated daily rows.
  - On the training stocks its per-stock results were much less stable (median Macro F1 0.420; it beat the baseline on only 27% of stocks).
  - On the five evaluated stocks it was worse than the current model.
- **All approaches remain close to chance (about 52%).** This is consistent with the locked final test (Macro F1 0.499) and with the literature on daily direction prediction from technical indicators. No statistical significance is claimed.
- **Limitations:**
  - one test period (about 11 months of 2026);
  - a random sample of 150 stocks that includes small and thinly traded companies;
  - daily rows within a stock are not independent;
  - the pilot was not tuned.

## Decision supported by this evidence

Applying the current model to all listed stocks (Option B), with a clear label and the measured evidence above, is justified. Building a new multi-stock model (Option C) is not justified by these results.

## Confidence check — is the model more accurate when it is more confident?

**Command:** `python -m src.confidence_check`. It reuses the same stocks and cached data (no downloads), and the results are saved as `confidence_check.json` in the report folder.

Confidence is the model's probability for its predicted direction. Patterns were explored on the 100 training-group stocks and confirmed on the 50 holdout stocks and the five evaluated stocks.

| Confidence band | Training 100: share / accuracy | Holdout 50: share / accuracy | Evaluated 5: share / accuracy |
| --- | --- | --- | --- |
| 50–51% | 33.8% / 0.510 | 35.2% / 0.515 | 28.5% / 0.527 |
| 51–52% | 23.8% / 0.518 | 24.3% / 0.519 | 22.4% / 0.508 |
| 52–53% | 13.9% / 0.526 | 13.6% / 0.523 | 17.5% / 0.531 |
| 53–55% | 13.9% / 0.518 | 14.1% / 0.526 | 21.3% / 0.479 |
| 55–60% | 10.2% / 0.534 | 9.4% / 0.539 | 8.9% / 0.480 |
| ≥ 60% | 4.4% / 0.552 | 3.4% / 0.519 | 1.5% / 0.471 |
| Correlation (confidence, correct) | +0.015 | +0.006 | −0.041 |

**Interpretation.**
- Most forecasts are close to 50%: the median confidence is about 51.5–52%, and 90% of forecasts are below about 56%.
- The slight upward trend seen on the training group did not hold up. On the holdout stocks the top band fell back to 0.519, and on the five evaluated stocks higher-confidence forecasts were *less* accurate.
- **Higher model probability is therefore not a reliable sign of a more accurate forecast**, and the dashboard should not label "strong" versus "weak" signals. This supports showing probabilities as uncalibrated estimates only.
