# Stage 4 results and handover

Stage 4 is complete: a real model was tuned, selected using validation, refitted, evaluated once, saved, reloaded and integrated with the existing dashboard. The interrupted handover was resumed by checking existing artifacts and reports; no training, model selection or final evaluation was repeated. Visual browser review remains manual and is listed below.

The fixed active model is **LogisticRegression**, version **`stage4_daily-v1_68147cd646af7d04`**. Final Macro F1 is **0.498804** and balanced accuracy is **0.502949**. These are weak, near-chance results. They do not establish reliable forecasting or trading performance. No settings were changed after final evaluation.

## Verified input versions and preserved data

- Research snapshot: `research_20261029T131113911416Z_274351db`.
- Selected Stage 3 output: `data/research_derived/stage3_daily-ten-v1_56df41c9f9659bac/`.
- Research manifest SHA-256: `30095791b280d6cb6c592066fffd8b1af58a9bfe6d82becca3203cfd99ab2d89`.
- Stage 3 manifest SHA-256: `ae47e0aeb9df21c1bb3089c64868b392dd045460f53e2a68c12093f153c48ce1`.
- The input audit verified all 20 Stage 3 output records, source hashes, schemas, unique ticker/date identifiers, target mapping, next-session dates and exact partition/fold boundaries and exclusions. Test access before selection was limited to integrity/schema/date metadata; test outcomes were not used for development.
- Initial real application verification preserved all **97 protected research, Stage 3 and monitoring files** and **17 saved model files**. There were no refresh calls or data regeneration during those checks. See [input audit](../reports/stage4_input_audit.json) and [application verification](../reports/stage4_application_verification.json).
- Resume inspection found a subsequent AAPL monitoring publication at 2026-10-30 06:37 UTC, after the initial verification. Its active pointer and refresh-state changed; the other 95 originally protected files, including every frozen research/Stage 3 file and the previous monitoring generation, remain unchanged. The newer AAPL generation is preserved. Its presence does not change the research experiment or saved model. No actor attribution is inferred from timestamps. Current input preservation is checked separately in the resume reports.

| Partition | Feature dates | Target dates | Rows |
| --- | --- | --- | --- |
| Training | 2016-03-30 to 2023-01-23 | 2016-03-31 to 2023-01-24 | 8563 |
| Validation | 2023-01-25 to 2024-07-11 | 2023-01-26 to 2024-07-12 | 1830 |
| Final test | 2024-07-15 to 2025-12-30 | 2024-07-16 to 2025-12-31 | 1838 |

The final refit uses exactly **10,393** saved training-plus-validation rows, feature dates 2016-03-30 to 2024-07-11 and target dates 2016-03-31 to 2024-07-12. The five training-boundary and five validation-boundary exclusions remain excluded. Exact row identifiers/dates are in `refit_rows.parquet`; their sorted identity SHA-256 is `5fb682ddba8f8b035e3a70a4610c15739dfb1112c67f5f401ee61181d93a34c4`.

## Predeclared search and saved folds

Both models use explicit numerical columns, training-fitted median imputation and StandardScaler, plus training-fitted one-hot ticker encoding. Only the five evaluated tickers are supported. Dates, future closes/returns, labels, partition IDs and other metadata are excluded. Bearish=0, Bullish=1; the fixed decision rule is P(Bullish) >= 0.50. There is no oversampling or threshold search.

Logistic Regression searched eight combinations: C in `[0.01, 0.1, 1.0, 10.0]` and class_weight in `[None, balanced]`, with L2 (`l1_ratio=0.0`), `lbfgs`, and `max_iter=3000`. Random Forest sampled twenty combinations without replacement from tree counts `[100, 200]`, depths `[3, 6, 12, None]`, leaf sizes `[5, 20, 50]`, split sizes `[2, 10]`, max_features `[sqrt, 0.5, 1.0]`, and class_weight `[None, balanced]`. Seed 42 and CPU parallelism at most two were fixed. Balanced weights use only each fit subset's labels.

| Fold | Training rows | Fold-validation rows |
| --- | --- | --- |
| 1 | 2135 | 2141 |
| 2 | 4281 | 2136 |
| 3 | 6422 | 2136 |

The three saved expanding-window folds were used exactly; tickers sharing a date were never split by a row-based cross-validation routine. The primary tuning score is mean fold Macro F1. All fold searches used all ten features; the later validation ablation did not introduce main-training correlation decisions into a fold.

| Model | Best parameters | Fold 1 F1 | Fold 2 F1 | Fold 3 F1 | Mean F1 | Population SD |
| --- | --- | --- | --- | --- | --- | --- |
| LogisticRegression | `{"C": 0.01, "class_weight": "balanced"}` | 0.507000 | 0.535251 | 0.478923 | 0.507058 | 0.022996 |
| RandomForest | `{"class_weight": "balanced", "max_depth": null, "max_features": 1.0, "min_samples_leaf": 5, "min_samples_split": 10, "n_estimators": 200}` | 0.515526 | 0.526611 | 0.494717 | 0.512284 | 0.013221 |

Every sampled setting, per-fold class/per-stock metrics, effective class weights, row hashes, runtimes and warnings are saved in [Logistic Regression tuning](../models/stage4_daily-v1_68147cd646af7d04/tuning_LogisticRegression.json) and [Random Forest tuning](../models/stage4_daily-v1_68147cd646af7d04/tuning_RandomForest.json).

## Feature comparison and validation selection

Training has no constant features or missing numerical features. Training-only Spearman flagged SMA20 distance versus Bollinger position (0.924237) and RSI14 versus Bollinger position (0.900386). A single justified ablation removed `bb_position`, retaining the simpler relative SMA20 distance and RSI. No shorter-history or missingness advantage was claimed. Full and reduced sets used the same tuned settings; reduction was allowed only when main validation Macro F1 did not decline.

| Candidate | Rows | Macro F1 | Balanced accuracy | Bearish precision | Bearish recall | Bullish precision | Bullish recall | Confusion matrix |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| LogisticRegression_full | 1830 | 0.469427 | 0.493980 | 0.440887 | 0.658896 | 0.545752 | 0.329064 | `[[537, 278], [681, 334]]` |
| LogisticRegression_reduced | 1830 | 0.476446 | 0.500254 | 0.445545 | 0.662577 | 0.555016 | 0.337931 | `[[540, 275], [672, 343]]` |
| RandomForest_full | 1830 | 0.484534 | 0.487002 | 0.432946 | 0.503067 | 0.541336 | 0.470936 | `[[410, 405], [537, 478]]` |
| RandomForest_reduced | 1830 | 0.485723 | 0.487512 | 0.433190 | 0.493252 | 0.542129 | 0.481773 | `[[402, 413], [526, 489]]` |
| majority | 1830 | 0.356766 | 0.500000 | 0.000000 | 0.000000 | 0.554645 | 1.000000 | `[[0, 815], [0, 1015]]` |
| previous_direction | 1830 | 0.506556 | 0.506555 | 0.452645 | 0.451534 | 0.560472 | 0.561576 | `[[368, 447], [445, 570]]` |

Reduction improved Macro F1 for both models. The resulting LR/RF difference was 0.00927649, within the proposal's 0.01 simplicity rule, so Logistic Regression was selected. LR had higher balanced accuracy but lower Bullish recall and greater fold variation; RF had more even recalls and lower fold SD. These mixed secondary results and weak performance are retained in the selection evidence. The previous-direction baseline outperformed both learned models on validation; no new settings were tried to improve that result.

| Validation candidate | Fit seconds | Inference seconds |
| --- | --- | --- |
| LogisticRegression_full | 0.081054 | 0.061475 |
| LogisticRegression_reduced | 0.094604 | 0.058403 |
| RandomForest_full | 15.642224 | 0.575670 |
| RandomForest_reduced | 13.714826 | 0.548689 |

Validation per-stock Macro F1 / balanced accuracy:

| Candidate | AAPL | AMZN | GOOGL | MSFT | NVDA |
| --- | --- | --- | --- | --- | --- |
| LogisticRegression_full | 0.446946 / 0.467741 | 0.496106 / 0.509779 | 0.421406 / 0.504489 | 0.489853 / 0.509835 | 0.472674 / 0.482019 |
| LogisticRegression_reduced | 0.451797 / 0.473765 | 0.480718 / 0.501701 | 0.447879 / 0.516363 | 0.506976 / 0.525823 | 0.477826 / 0.484427 |
| RandomForest_full | 0.489316 / 0.489367 | 0.473841 / 0.474065 | 0.478069 / 0.479299 | 0.481549 / 0.496377 | 0.488762 / 0.495581 |
| RandomForest_reduced | 0.480129 / 0.480331 | 0.511046 / 0.511054 | 0.501388 / 0.503973 | 0.468925 / 0.481407 | 0.457705 / 0.461342 |
| majority | 0.353357 / 0.500000 | 0.350000 / 0.500000 | 0.363951 / 0.500000 | 0.352734 / 0.500000 | 0.363478 / 0.500000 |
| previous_direction | 0.520452 / 0.520452 | 0.485516 / 0.485544 | 0.493524 / 0.493524 | 0.500045 / 0.500045 | 0.531527 / 0.531527 |

Full validation class metrics, per-stock confusion matrices and counts are in [validation report](../models/stage4_daily-v1_68147cd646af7d04/validation_report.json).

Final numerical inputs, in saved order:

```text
return_1d, price_range, volume_change, sma5_distance, sma20_distance, momentum_5d, volatility_10d, rsi14, macd
```

`Ticker` is the sole categorical input. Final Logistic Regression settings are C=0.01 and class_weight=balanced, with the fixed L2/lbfgs configuration above. The final preprocessing/classifier pipeline was refitted only on the saved train+validation union.

## One-time final test results

The locked selection was evaluated at `2026-10-30T06:11:55.727010+00:00`. Only the preselected refitted model and the two predeclared baselines were evaluated. The final guard is `complete`; no alternative learned candidate, feature set or threshold was tested to reconsider the winner. Metrics below are read from saved reports, not recomputed during this handover.

Every confusion matrix below uses **rows=true, columns=predicted**, with class order **[Bearish (0), Bullish (1)]**. Undefined precision for a class never predicted is reported as zero.

| Candidate | Rows | Macro F1 | Balanced accuracy | Bearish precision | Bearish recall | Bullish precision | Bullish recall | Confusion matrix |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Selected Logistic Regression | 1838 | 0.498804 | 0.502949 | 0.464567 | 0.555948 | 0.541363 | 0.449949 | `[[472, 377], [544, 445]]` |
| Training-majority baseline | 1838 | 0.349841 | 0.500000 | 0.000000 | 0.000000 | 0.538085 | 1.000000 | `[[0, 849], [0, 989]]` |
| Previous-session-direction baseline | 1838 | 0.484824 | 0.484834 | 0.445498 | 0.442874 | 0.524145 | 0.526795 | `[[376, 473], [468, 521]]` |

### Selected Logistic Regression per stock

| Candidate | Rows | Macro F1 | Balanced accuracy | Bearish precision | Bearish recall | Bullish precision | Bullish recall | Confusion matrix |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AAPL | 367 | 0.484758 | 0.514626 | 0.462745 | 0.710843 | 0.571429 | 0.318408 | `[[118, 48], [137, 64]]` |
| AMZN | 368 | 0.482457 | 0.488365 | 0.460094 | 0.566474 | 0.516129 | 0.410256 | `[[98, 75], [115, 80]]` |
| GOOGL | 367 | 0.438287 | 0.470329 | 0.434109 | 0.670659 | 0.495413 | 0.270000 | `[[112, 55], [146, 54]]` |
| MSFT | 368 | 0.491400 | 0.498871 | 0.460317 | 0.341176 | 0.537190 | 0.656566 | `[[58, 112], [68, 130]]` |
| NVDA | 368 | 0.548426 | 0.548555 | 0.524390 | 0.497110 | 0.573529 | 0.600000 | `[[86, 87], [78, 117]]` |

### Training-majority baseline per stock

| Candidate | Rows | Macro F1 | Balanced accuracy | Bearish precision | Bearish recall | Bullish precision | Bullish recall | Confusion matrix |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AAPL | 367 | 0.353873 | 0.500000 | 0.000000 | 0.000000 | 0.547684 | 1.000000 | `[[0, 166], [0, 201]]` |
| AMZN | 368 | 0.346359 | 0.500000 | 0.000000 | 0.000000 | 0.529891 | 1.000000 | `[[0, 173], [0, 195]]` |
| GOOGL | 367 | 0.352734 | 0.500000 | 0.000000 | 0.000000 | 0.544959 | 1.000000 | `[[0, 167], [0, 200]]` |
| MSFT | 368 | 0.349823 | 0.500000 | 0.000000 | 0.000000 | 0.538043 | 1.000000 | `[[0, 170], [0, 198]]` |
| NVDA | 368 | 0.346359 | 0.500000 | 0.000000 | 0.000000 | 0.529891 | 1.000000 | `[[0, 173], [0, 195]]` |

### Previous-session-direction baseline per stock

| Candidate | Rows | Macro F1 | Balanced accuracy | Bearish precision | Bearish recall | Bullish precision | Bullish recall | Confusion matrix |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| AAPL | 367 | 0.510006 | 0.510010 | 0.463415 | 0.457831 | 0.556650 | 0.562189 | `[[76, 90], [88, 113]]` |
| AMZN | 368 | 0.476390 | 0.476390 | 0.445087 | 0.445087 | 0.507692 | 0.507692 | `[[77, 96], [96, 99]]` |
| GOOGL | 367 | 0.510535 | 0.510539 | 0.466667 | 0.461078 | 0.554455 | 0.560000 | `[[77, 90], [88, 112]]` |
| MSFT | 368 | 0.483204 | 0.483214 | 0.443787 | 0.441176 | 0.522613 | 0.525253 | `[[75, 95], [94, 104]]` |
| NVDA | 368 | 0.443664 | 0.443664 | 0.410405 | 0.410405 | 0.476923 | 0.476923 | `[[71, 102], [102, 93]]` |

The selected model's overall advantage over the previous-direction baseline is small and no statistical significance is claimed. Stock results vary materially; AAPL and GOOGL do not exceed that baseline's Macro F1. Balanced accuracy is close to 0.50. The majority baseline predicts Bullish throughout, explaining its balanced accuracy of 0.50 but low Macro F1. These findings were not used to change the locked experiment.

| Runtime | Seconds |
| --- | --- |
| Selected pooled model refit | 0.369914 |
| Selected model test inference | 0.070041 |
| Final evaluation including reports/baselines | 0.482382 |
| majority baseline inference | 0.000023500 |
| previous_direction baseline inference | 0.000230800 |

| Stock | Selected model test inference seconds |
| --- | --- |
| AAPL | 0.010685 |
| AMZN | 0.010584 |
| GOOGL | 0.010843 |
| MSFT | 0.014627 |
| NVDA | 0.020103 |

There is one pooled five-stock model, so refit time is shared rather than a separate per-stock training time. Runtime reflects this local execution and is not a benchmark. Complete saved results are in [final evaluation](../models/stage4_daily-v1_68147cd646af7d04/final_evaluation.json).

## Saved artifacts, integrity and execution guard

Artifact directory: `models/stage4_daily-v1_68147cd646af7d04`. The complete pipeline is [pipeline.joblib](../models/stage4_daily-v1_68147cd646af7d04/pipeline.joblib). The active pointer is [models/active.json](../models/active.json).

The version directory contains metadata, selection record/lock, predeclared plan, input checksums, both tuning reports, validation comparisons, exact refit rows, final evaluation/predictions and artifact manifest. Only trusted project-generated joblib files are loaded. Model probability class order is `[0, 1]`, and metadata preserves feature conventions, required history, supported tickers, class mapping, threshold, date coverage and software versions.

| Record | SHA-256 |
| --- | --- |
| Selection | 234039e1d85b4bc1db172b032a9f047adeb6269f617d7b87caf1a2ff3afedde6 |
| Final evaluation | 0673e293a2889ff42bf5c4ffaaf0892aee97948b26a11784f7cc475a3570b506 |
| Artifact manifest | b27cd0cbf813e6c54194cd6fb38bb9b96fa8f3965e17dbb9295ef6c1f8c2e7fe |
| Pipeline | 9167798009bc6f9c5589cfcef1bba4cd36aa18f3068f4d18843bc939440cbe96 |

Before final test access, loading the saved pipeline reproduced development-row labels exactly and probabilities within absolute tolerance 1e-14. This tolerance accommodates floating summation order in a parallel forest and does not alter the classification threshold. Saved-model real inference and application checks subsequently verified all model artifact hashes.

`models/stage4_final_test_guard.json` is durable and complete. Ordinary development and repeated final-evaluation commands were verified to refuse before training/test access; [guard verification](../reports/stage4_guard_verification.json) preserves that evidence. The resumed handover did not run either command. Do not delete the guard or overwrite the selection to retest. Any future genuine invalidating bug requires a separately documented correction preserving original records.

| Software | Version |
| --- | --- |
| joblib | 1.6.0 |
| numpy | 2.5.4 |
| pandas | 3.1.0 |
| pandas_market_calendars | 5.5.0 |
| pyarrow | 26.0.0 |
| python | 3.13.17 |
| scikit-learn | 1.9.1 |
| scipy | 1.18.1 |
| threadpoolctl | 3.7.0 |

## Actual monitoring inference and dashboard

At the initial verification on 30 October, approximately 14:12-14:14 Asia/Kuala_Lumpur, all five saved-model predictions used histories ending on **2026-10-28** and targeted **2026-10-29**. That target had completed, so all five correctly displayed **Historical / outdated**. This timestamped evidence is retained below; the separately verified current state follows it. Verification preserved the data, and a successful monitoring refresh can regenerate inference without retraining.

| Stock | Direction | Model probability for direction | Input | Target | Status | Generated (Asia/Kuala_Lumpur) |
| --- | --- | --- | --- | --- | --- | --- |
| AAPL | Bearish | 50.7092% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T14:12:34.533346+08:00 |
| MSFT | Bearish | 50.7571% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T14:12:42.369523+08:00 |
| AMZN | Bullish | 50.3929% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T14:12:50.858374+08:00 |
| GOOGL | Bullish | 53.6041% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T14:12:59.635690+08:00 |
| NVDA | Bullish | 53.4221% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T14:13:07.902354+08:00 |

These probabilities are uncalibrated model estimates for direction, not historical accuracy, a guaranteed success chance or movement-size estimates. [Monitoring inference report](../reports/stage4_monitoring_predictions.json) records both class probabilities, model version, revisions and generation/freshness timestamps.

The five-stock Streamlit AppTest check passed with zero exceptions and zero refresh calls. It confirmed actual pipeline/display agreement for direction, probability, input/target dates, historical status and version; saved Model information; four summary cards; price/volume charts; matching History; original tabs; and AAPL technical indicators. Saved metrics are read from reports and are never re-evaluated on page load. Chart period changes do not change the latest inference input.

### Current state verified after resuming

The earlier table is preserved as timestamped verification evidence. AAPL's subsequently published active generation includes 2026-10-29, so the current input/target below differ from that earlier report. The remaining stocks retain their earlier monitoring histories. The resumed checks use the same fixed model; no data refresh, training or test evaluation was invoked.

| Stock | Direction | Model probability for direction | Input | Target | Current status | Generated (Asia/Kuala_Lumpur) |
| --- | --- | --- | --- | --- | --- | --- |
| AAPL | Bearish | 51.7790% | 2026-10-29 | 2026-10-30 | available | 2026-10-30T16:26:13.668857+08:00 |
| AMZN | Bullish | 50.3929% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T16:26:19.403483+08:00 |
| GOOGL | Bullish | 53.6041% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T16:26:21.924462+08:00 |
| MSFT | Bearish | 50.7571% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T16:26:16.812287+08:00 |
| NVDA | Bullish | 53.4221% | 2026-10-28 | 2026-10-29 | historical | 2026-10-30T16:26:24.450467+08:00 |

[Resume monitoring inference](../reports/stage4_resume_monitoring_predictions.json) and [resume application verification](../reports/stage4_resume_application_verification.json) record current dates, probabilities, display agreement, model version, freshness and preservation checks. An `available` result describes a target session that has not completed; `historical` results retain their actual already-completed target dates.

The resumed five-stock AppTest passed with zero exceptions, refresh calls or training calls. All **123 current data files**, their inventory and all **17 model artifacts** remained unchanged during verification. The newer AAPL generation and both original timestamped reports were preserved. Summary cards, price/volume charts, History, original tabs, technical indicators and saved model information remained functional.

## Verification, server and manual checks

- Full regression suite: **329 passed**, zero failures/errors, in 170.32 seconds. [JUnit report](../reports/stage4_tests.xml). The run recorded 63 existing calendar dependency Pandas4Warnings, not model convergence or data-integrity failures.
- Unit tests use small synthetic fixtures and cover allowlists/future-column exclusion, training-only preprocessing/class weights, saved folds, class ordering, exact 0.50, baselines, save/load, supported tickers, invalid/short inference, holiday/weekend targets, expired results, cache invalidation, exclusions and guard failure preservation.
- Compilation and `pip check` passed again during the resumed handover; no training or research evaluation was triggered. The saved refit reports no model warnings. One early AppTest cold-start timeout passed when rerun; the full suite and real application checks subsequently passed.
- Initial application checks preserved all 97 protected inputs and 17 model files. Resume checks confirmed all original research/Stage 3 inputs and saved model files unchanged, documented the subsequent AAPL pointer/state update, and preserved the current data state during verification. See [resume verification](../reports/stage4_resume_verification.json) and the separate resume application report.
- Local application: **http://127.0.0.1:8501**. The existing project Streamlit server was verified with HTTP 200 for both its health endpoint and main page; no deployment was performed. Current server identity/status is in `.logs/server.json` and the resume report.
- **Visual browser verification was not completed.** The browser access host was unavailable and the native computer-use app approval timed out. AppTest is software verification, not a visual browser inspection.

Manual checklist:

1. Open the local URL; inspect prediction-panel spacing, date readability and Model information at desktop and narrow widths.
2. Select each stock; inspect its actual direction/probabilities, input/target dates, model version and historical/outdated warning. Keep saved research metrics separate from current probabilities.
3. Try chart periods, hover/zoom, Technical indicators and History; confirm the latest prediction stays independent of the chart window.
4. When an update is intentionally wanted, use Refresh market data and inspect update/cooldown feedback. A successful refresh may update inference but must leave the model version fixed.

## Commands and scope boundary

Exact Windows commands for development, the one-time final command/guard, trusted model loading and dashboard startup are in [Stage 4 methodology](stage4-methodology.md) and [README](../README.md). Training/final commands are documented for reproducibility and now intentionally refuse because this experiment is frozen; they were not restarted during this handover.

Remaining limitations are weak and variable predictive performance, five-stock-only evaluation, uncalibrated probabilities, retrospective provider-adjusted data rather than a point-in-time database, and stale monitoring inputs until an intentional refresh. The model predicts daily direction only and omits movement size, news and intraday change. No profits, Sharpe ratios or Buy/Sell strategy results were calculated.

No GitHub repository creation, upload, push or deployment was performed. Stage 5 has not begun. Its agreed scope is initially periodic intraday monitoring with timestamps and live/delayed status, kept separate from completed daily model inputs. SHAP, database-backed prediction history and AI chat remain later work.

Handover assembled from saved reports at 2026-10-30T08:28:23.213224+00:00.

## Prediction visibility correction

The subsequent user review found that the prediction was not visible near the market summary. Source inspection found the Stage 4 component below the price/volume chart inside Overview. A live WebSocket session then showed that the existing server process also retained older Stage 3 imports and emitted no prediction at all. The earlier HTTP health and headless application checks did not detect this stale running module. That evidence is preserved in [the live check before restart](../reports/stage4_prediction_live_server_before_restart.json).

The panel is now labelled **Next-trading-day prediction** and renders directly below the four historical summary cards, above the tabs and charts. It stays visible across tab changes, uses actual saved-model inference, shows dates/probability/version/freshness and gives an explicit reason when unavailable. Historical session change remains in its original summary card. Saved evaluation metrics remain in the panel's **Model information** expander.

Only the verified project Streamlit process was restarted to load the current code. The local URL remains **http://127.0.0.1:8501**. Focused dashboard regressions passed **60 tests**, including seven new placement/unavailable-state tests. A protected real-data AppTest confirmed panel position and actual pipeline values for all five stocks, preserving all 123 current data files and 17 model artifacts. See [panel application verification](../reports/stage4_prediction_panel_application_verification.json), [current panel inference](../reports/stage4_prediction_panel_monitoring_predictions.json), [live server verification](../reports/stage4_prediction_live_server_verification.json) and [focused test report](../reports/stage4_prediction_panel_tests.xml).

Browser visual verification remains incomplete because the browser access host is unavailable. The live Streamlit delta check verifies the actual serving process and element order; it does not establish browser CSS/layout correctness. Reload the local page and manually inspect desktop/narrow layouts. No datasets, model pipelines, selection locks, thresholds or evaluation records were changed, and no training or final test evaluation was run for this correction.
