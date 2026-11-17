# Stage 4: leakage-safe daily model and dashboard inference

Stage 4 trains and compares Logistic Regression and Random Forest, locks its decision using validation data, refits the selected complete pipeline and permits one final test evaluation. It adds real saved-model inference to the existing Market desk interface. Actual outcomes, artifact version, verification and limitations are recorded in [Stage 4 results](stage4-results.md).

The completed, fixed artifact is `models/stage4_daily-v1_68147cd646af7d04/`. Its one-time final evaluation is already consumed and the guard is complete. The resumed verification and handover only read saved research results and perform inference/application checks; they do not restart training, selection or evaluation. Original and resume inference reports remain separate because AAPL's active monitoring generation was updated after the first application check.

The proposal was read, including PDF pages 41-42, 47-52 and Tables 3.8/3.9. The fixed daily feature calculations remain those in [Stage 3 methodology](stage3-methodology.md). SHAP, prediction-history databases, AI chat, intraday collection, GitHub upload and deployment are outside this stage.

## Fixed inputs and preparation verification

Only this explicitly selected preparation is used:

```text
data/research_derived/stage3_daily-ten-v1_56df41c9f9659bac/
source: research_20261029T131113911416Z_274351db
feature definition: daily-ten-v1
```

`config/modeling.py` fixes the directory; there is no newest-run discovery or silent regeneration. Training checks the selected manifest identity, every saved output checksum, source research snapshot, feature-definition agreement and unchanged Stage 3 source modules. A separate read-only audit reconstructed the saved partitions and folds exactly from metadata without opening test labels. Its evidence and protected input hashes are in `reports/stage4_input_audit.json`.

Identifiers are unique `TICKER:YYYY-MM-DD` row keys and unique ticker/date pairs. Features and targets must remain in their saved periods, and every target must follow its feature date. The audit also confirmed strict next-exchange-session target dates. Research files, monitoring generations and Stage 3 outputs are preserved.

| Saved partition | Retained feature dates | Retained target dates | Rows |
| --- | --- | --- | ---: |
| Training | 2016-03-30 to 2023-01-23 | 2016-03-31 to 2023-01-24 | 8,563 |
| Validation | 2023-01-25 to 2024-07-11 | 2023-01-26 to 2024-07-12 | 1,830 |
| Final test | 2024-07-15 to 2025-12-30 | 2024-07-16 to 2025-12-31 | 1,838 |

These are retained dates after the original exclusions, rather than the wider date-assignment periods. Five training-boundary and five validation-boundary examples stay excluded. Combining the saved training and validation partitions for final refit does not restore either group.

## Approved inputs and target

The numerical allowlist, in saved order, is:

```text
return_1d, price_range, volume_change, sma5_distance, sma20_distance,
momentum_5d, volatility_10d, rsi14, macd, bb_position
```

Ticker is the sole categorical input. Only AAPL, MSFT, AMZN, GOOGL and NVDA are supported. Prediction rejects another ticker with an understandable message before the encoder is called. Expanding the monitoring list does not expand the evaluated model universe.

Bearish is `0`; Bullish is `1`. Equal adjusted closes are excluded in the saved Stage 3 labels. Dates, row identifiers, target dates, current/future closes, future returns, labels, partitions, feature support calculations and audit fields never become model inputs. `model_inputs` selects only approved feature names plus `Ticker`, checks their order and rejects duplicate or missing schemas. `ColumnTransformer(remainder="drop")` provides a second explicit exclusion boundary.

Returns and ratios remain decimals; RSI is in points, MACD is in USD and Bollinger position is unclipped. Both standard deviations use `ddof=0`. Stage 3's full-history recursive EMA/Wilder RSI rules and 60-consecutive-session eligibility remain unchanged. Display formatting does not alter precision.

## Shared preprocessing and fitting scope

Both classifiers use the same preprocessing definition inside a complete scikit-learn pipeline:

1. Select the explicit numerical feature list.
2. Fit a median `SimpleImputer` on the relevant training rows.
3. Fit `StandardScaler` on the imputed training numbers.
4. Fit dense one-hot ticker encoding on those training rows.
5. Fit the classifier.

Median imputation is permitted by the proposal for unexpected numerical-feature gaps. The selected Stage 3 model-ready data has no such missing values, and core OHLCV is never imputed. In dashboard inference the latest row must pass the full feature/history/input checks before reaching the pipeline; the imputer cannot conceal invalid data or insufficient history.

During tuning, all fitted state comes exclusively from that saved fold's training rows. During main validation comparison it comes from the complete training partition. During final refit it comes from only the saved training-plus-validation union. Validation and test rows are transformed with already fitted state. The internal encoder uses `handle_unknown="ignore"` for API robustness; the stock-universe check still rejects unsupported predictions.

## Baselines and decision rule

The majority baseline learns one global majority from the relevant training labels only. A count tie selects Bullish. Final comparison refits this majority on the exact allowed training-plus-validation rows.

The previous-session-direction baseline predicts Bullish when feature-date `return_1d >= 0`, otherwise Bearish. An exactly flat feature-date session therefore has a predeclared Bullish tie policy. It uses no target price or future return. Both baselines use exactly the learned model's eligible validation/test rows, with no extra exclusions.

Every learned-model decision explicitly selects the probability column whose `classes_` entry is `1`, rather than assuming column order. `P(Bullish) >= 0.50` maps to Bullish, including exact equality; a lower value maps to Bearish. The threshold is fixed throughout tuning, validation, final evaluation and dashboard use. It is not optimized, and no synthetic oversampling or held-out resampling is performed.

## Small, proposal-defined redundancy comparison

Constants and Spearman correlations are calculated from main training numerical features only. Absolute correlation of at least 0.90 flags a possible duplicate; it does not automatically remove either member. The proposal prefers the easier-to-explain feature, then a shorter history requirement or fewer unexpected missing values when explainability is comparable.

There are no constant features in the selected data. An unexpected constant in a future input causes development to stop for a versioned, fold-local handling decision before any training; it does not silently change this experiment.

The predeclared comparison has at most two sets: all ten and a justified set excluding `bb_position`. This ablation is considered only if training flags Bollinger position against SMA20 distance or RSI14. Retaining a relative SMA20 distance is simpler than additionally normalizing by band width; no shorter-history or missingness advantage is claimed. The training audit records the actual flagged pairs and reasons.

All fold tuning uses all ten features. Main-training correlation findings do not enter a fold's fit or its validation period. After tuning, each model's original and possible reduced sets are fitted with identical tuned model settings and preprocessing and compared only on main validation. A reduced set is eligible only if its validation Macro F1 does not decrease relative to the same model's full set. Other correlated pairs are recorded without automatic removal. The final feature list and evidence are locked before test access.

## Saved folds and bounded tuning

The three exact saved fold tables are loaded, checked against the main training rows and verified for expanding training history and purged target boundaries. No random cross-validation or row-based `TimeSeriesSplit` replaces them. Dates shared by tickers stay together.

| Fold | Training rows | Fold-validation rows |
| --- | ---: | ---: |
| 1 | 2,135 | 2,141 |
| 2 | 4,281 | 2,136 |
| 3 | 6,422 | 2,136 |

The primary tuning score is the arithmetic mean of the three fold Macro F1 values. Exact tuning ties retain the first predefined/sampled setting. Per-fold overall/per-stock metrics, fit/inference times, effective class weights, row-identity hashes, settings and fold standard deviation are saved. Fixed seed `42` and CPU parallelism of at most two are used; the outer search is sequential.

| Model | Predeclared search |
| --- | --- |
| Logistic Regression | Eight combinations: `C` in `[0.01, 0.1, 1.0, 10.0]` and `class_weight` in `[None, "balanced"]`. L2 via `l1_ratio=0.0`, `solver="lbfgs"`, `max_iter=3000`. |
| Random Forest | Twenty combinations sampled without replacement using seed 42: `n_estimators` `[100, 200]`; `max_depth` `[3, 6, 12, None]`; `min_samples_leaf` `[5, 20, 50]`; `min_samples_split` `[2, 10]`; `max_features` `["sqrt", 0.5, 1.0]`; `class_weight` `[None, "balanced"]`. |

Balanced class weights are calculated by the estimator from its current fit labels: `n_samples / (2 * class_count)`. Validation/test frequencies never calculate weights. Logistic Regression convergence warnings are promoted to errors so a failed optimization is investigated before proceeding. Package versions, the actual sampled forest settings and source-code checksums are part of the experiment plan.

## Validation selection and experiment lock

The tuned candidates are trained on the complete training partition and compared on the same separate validation rows, along with both baselines. Reports include Macro F1, balanced accuracy, each class's precision/recall, labelled confusion matrices, sample counts, per-stock results, fit/inference time and fold consistency.

The higher validation Macro F1 normally wins. Balanced accuracy, both class recalls and fold variation are reviewed and recorded. If finalist Macro F1 differs by no more than 0.01, the predeclared implementation prefers Logistic Regression for simplicity. There is no invented performance target or repeated search until a desirable score appears. The winner is chosen before any test outcomes are read.

`selection_record.json` fixes data/split identities, complete feature definitions, selected ordered columns, preprocessing, model/settings, target mapping, threshold, seeds, package versions, baselines and validation evidence. `selection_lock.json` records checksums for that record and the original plan. The final command verifies these checksums, code identity, software versions and saved training rows before proceeding.

## Separate commands and final-test guard

From Windows PowerShell:

```powershell
Set-Location -LiteralPath 'C:\Final Year Project\Capstone 2'
& '.\.venv\Scripts\python.exe' -m src.train_models develop
```

This command tunes and validates without opening test values. The separate final command is explicit:

```powershell
$stage4Version = (Get-Content -LiteralPath '.\models\development.json' -Raw | ConvertFrom-Json).model_version
& '.\.venv\Scripts\python.exe' -m src.train_models final-evaluate --model-version $stage4Version --confirm-final-test-once
```

The selected pipeline is refitted on the exact saved train/validation union. Its row IDs/dates are saved in `refit_rows.parquet`. The saved/reloaded pipeline must preserve labels exactly and probabilities within absolute tolerance `1e-14` using permitted development rows before test access. This tolerance accommodates floating-point accumulation order in a parallel forest and is not a changed decision threshold.

Before the first final test read, an exclusive durable `models/stage4_final_test_guard.json` reservation is written. It remains even if evaluation fails. Successful evaluation records the selected pipeline and both predeclared baselines on the same untouched test rows; no alternate learned candidate is evaluated to reconsider the decision. The guard prevents repeat final evaluation and blocks further ordinary development of this frozen experiment. The dashboard never calls training or evaluation commands.

Preserve the guard, selection and original reports. An invalidating implementation bug requires an explained, separately versioned correction with original evidence retained. Removing the guard or overwriting results to obtain a better score is not a supported workflow. Commands shown above intentionally refuse once the final evaluation has been consumed.

Confusion matrices use true rows and predicted columns in order `[Bearish (0), Bullish (1)]`. Final reporting covers overall and each stock, class metrics, sample counts and runtime. Weak results are reported without tuning against the test. No trading profits, strategy performance or Sharpe ratios are calculated.

## Versioned artifact and loading

`models/stage4_daily-v1_<fingerprint>/` contains the full fitted `pipeline.joblib`, metadata, predeclared plan, selection/lock, tuning reports, validation comparisons/predictions, final evaluation/predictions, exact refit rows, refit report, input checksums and an artifact manifest. Metadata includes the selected feature order, supported stocks, minimum history/numerical conventions, training feature/target coverage, class mapping, threshold, software versions and saved validation/final metrics. `models/active.json` points to the evaluated version with its manifest checksum.

Load the fixed active model without retraining or evaluating:

```powershell
& '.\.venv\Scripts\python.exe' -c "from src.prediction import load_active_model; pipeline, metadata, revision = load_active_model(); print(metadata['model_version']); print(metadata['selected_features'])"
```

The loader accepts only project-contained trusted artifact paths and verifies hashes, metadata/configuration and input/class identities before loading. Joblib is a pickle-based format; load only trusted project-generated artifacts and retain the recorded compatible environment. A checksum establishes integrity against the saved project manifest, not the trustworthiness of an externally supplied file.

## Daily dashboard inference and saved evaluation

For the selected stock, the existing cleaned active monitoring generation is loaded through the protected storage path. The shared Stage 3 functions calculate features from its full stored past history. The latest actual row must satisfy valid OHLCV, expected sessions, 60 consecutive valid completed observations and ten finite features; it cannot be replaced with an older eligible row. Ticker and model feature definitions must match. Imputation never conceals a failed latest observation.

The target is the next Nasdaq exchange session, including calendar holidays and weekends. Prediction displays direction, the probability assigned to that direction, both class probabilities, input/target dates, generation timestamp/timezone, model version and freshness. The generation display uses `Asia/Kuala_Lumpur`; trading dates remain exchange dates. The explanation states that this predicts direction from completed daily data, not movement size. There are no invented signal reasons or SHAP contributions.

The **Next-trading-day prediction** panel is a main-page section immediately after the four historical summary cards and before the tabs and charts. It is outside every tab, so changing views cannot hide it. Invalid/missing monitoring data and failed feature inference produce a visible reason within the same labelled panel. The **Model information** expander remains accessible inside this top-level section and reads saved research metrics. Verification checks the live running session as well as AppTest: a process can retain an older imported application module until restarted.

Freshness is checked on every call, separately from cached probabilities. If the target session has already completed, the result is clearly historical/outdated and retains its actual dates. Insufficient/invalid/incomplete inputs produce `Prediction unavailable` with a reason. A fixed resource cache stores the model; inference caching includes actual input data, stock, monitoring revision and model-content/version revision, with a five-minute expiry. Successful refresh may recalculate predictions but never retrains the model.

The expandable Model information section reads saved metadata and final research metrics. It shows model/version, horizon, supported universe, training/test coverage and limitations, separately from the current forecast's probability. Final test evaluation is never recomputed on page load. Evaluation on five selected stocks does not establish performance for all stocks or future conditions. Probabilities are uncalibrated model estimates; daily direction omits movement size, news and intraday change. Retrospective provider-adjusted data is not a point-in-time market database.

Start the existing local dashboard:

```powershell
& '.\.venv\Scripts\python.exe' -m streamlit run '.\app.py' --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

The address is `http://127.0.0.1:8501`; actual verified server status is reported in [Stage 4 results](stage4-results.md). The Stage 2.5 layout, collection controls, refresh locks/cooldown, previous-generation retention and research protection are preserved.

## Verification and remaining scope

Synthetic tests cover explicit allowlists and target exclusion, training-only preprocessing/weights, fold adherence, class ordering and exact 0.50 behavior, baseline ties, tiny model serialization, stock support, invalid/short latest history, exchange targets, expired predictions, cache changes and the final-test guard. Tests do not repeatedly fit the full research experiment. Regression/application checks and real monitoring inference for all five stocks are recorded with actual outcomes in Stage 4 results. Protected research/Stage 3 hashes are compared after work.

Run the normal test suite without any final research evaluation:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest -q
```

If browser automation is unavailable, visual verification remains manual:

1. Select all five stocks and confirm the displayed stock, probability, actual dates and model version agree.
2. Inspect historical/outdated and unavailable messages; a completed target must never appear as the upcoming session.
3. Open Model information and confirm saved research metrics remain separate from current probabilities.
4. Try chart periods, indicators and narrow layouts; the prediction uses the latest saved row independently of chart filtering.
5. Review refresh feedback/cooldown and confirm a successful refresh updates data/inference without retraining.

Stage 4 stops here. Stage 5 adds initially periodic intraday monitoring with explicit timestamps, live/delayed status and provider limitations, separately from completed daily model inputs. SHAP, database-backed history, chat and deployment remain later work.

## Official API references checked

The implementation uses the current scikit-learn 1.9.1 documentation checked during this stage:

- [Pipeline](https://scikit-learn.org/stable/modules/generated/sklearn.pipeline.Pipeline.html) and [ColumnTransformer](https://scikit-learn.org/stable/modules/generated/sklearn.compose.ColumnTransformer.html) for combined fitting and explicit column routing.
- [SimpleImputer](https://scikit-learn.org/stable/modules/generated/sklearn.impute.SimpleImputer.html), [StandardScaler](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.StandardScaler.html) and [OneHotEncoder](https://scikit-learn.org/stable/modules/generated/sklearn.preprocessing.OneHotEncoder.html) for training-fitted transformations.
- [LogisticRegression](https://scikit-learn.org/stable/modules/generated/sklearn.linear_model.LogisticRegression.html): `penalty` was deprecated in 1.8; this code uses supported `l1_ratio=0.0` with `lbfgs` for L2 rather than introducing deprecated settings.
- [RandomForestClassifier](https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html) and [ParameterSampler](https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.ParameterSampler.html) for bounded seeded CPU model search.
- [Model persistence](https://scikit-learn.org/stable/model_persistence.html) for trusted loading and environment compatibility.
