# Stage 3: features, historical targets and chronological preparation

Stage 3 prepares reproducible research tables and adds a small indicator view to the monitoring dashboard. A **feature** is a number describing information already available at a completed daily session. A **label** records what actually happened at the next session, for later supervised learning. A label is never information available to the model at its feature date.

No model is trained in this stage. No predictions, trading signals, feature-selection experiments, fitted scalers, fitted imputers or ticker encodings are created. Those operations belong to Stage 4. Intraday monitoring remains Stage 5.

## Proposal alignment and selected input

The proposal PDF in this folder was read, including PDF pages 43–49 and Tables 3.6–3.8. The ten features, next-session direction labels, approximate 70/15/15 chronological periods and training-only expanding-window validation follow that methodology. Its feature-selection analysis is deferred to Stage 4, as requested. Numerical choices left unspecified by the proposal are fixed explicitly below, before any modelling results are available.

The configured Stage 3 input is the complete, validated research snapshot:

```text
research_20261029T131113911416Z_274351db
```

`config/features.py` records this selection as `RESEARCH_SNAPSHOT_ID` and the feature-definition version as `daily-ten-v1`. The fixed research universe is AAPL, MSFT, AMZN, GOOGL and NVDA, using 2016–2025 research history only. Input files remain under `data/raw/<snapshot_id>/` and `data/processed/<snapshot_id>/`; they are read and checked, never rewritten by preparation. Newer monitoring observations are not added to this research study.

Each preparation manifest records the snapshot, exact input paths, SHA-256 hashes, coverage, feature definitions, code identity and relevant software versions. An explicit command-line snapshot selection can override the configured snapshot; the selected identifier is then recorded in that run's manifest. There is no silent newest-snapshot selection or combination of snapshots.

## The ten numerical model inputs

In the following formulas, `C`, `H`, `L` and `V` are the current session's adjusted Close, adjusted High, adjusted Low and provider-returned daily share volume. A lag such as `t-1` means the preceding expected exchange session inside a continuous valid segment, not a calendar day. Prices are already adjusted by yfinance; Stage 3 performs no second adjustment.

| Saved feature name | Formula | Meaning and saved unit |
| --- | --- | --- |
| `return_1d` | `C[t] / C[t-1] - 1` | Change since the previous session, as a decimal return. |
| `price_range` | `(H[t] - L[t]) / C[t]` | The day's price range relative to its close, as a decimal ratio. |
| `volume_change` | `V[t] / V[t-1] - 1` | Change in provider-reported share volume, as a decimal change. |
| `sma5_distance` | `(C[t] - SMA5[t]) / SMA5[t]` | Distance from the five-session average close, as a decimal ratio. |
| `sma20_distance` | `(C[t] - SMA20[t]) / SMA20[t]` | Distance from the twenty-session average close, as a decimal ratio. |
| `momentum_5d` | `C[t] / C[t-5] - 1` | Return over five session-to-session intervals, as a decimal return. |
| `volatility_10d` | Rolling standard deviation of ten `return_1d` values | Recent variability in daily returns, as a decimal return; not annualised. |
| `rsi14` | `100 - 100 / (1 + Wilder average gain / Wilder average loss)` | Relative Strength Index, in index points from 0 to 100. |
| `macd` | `EMA12(Close) - EMA26(Close)` | Difference between two exponentially weighted averages, in USD. |
| `bb_position` | `(C[t] - lower_band[t]) / (upper_band[t] - lower_band[t])` | Position relative to the bands, as an unclipped decimal ratio. |

`FEATURE_COLUMNS` in `config/features.py` is the complete model-input whitelist: **exactly these ten columns**. Decimal `0.01` means 1%; percentages are applied only when displaying values. RSI is displayed in points, MACD in USD and Bollinger position as a ratio. Display rounding never changes saved precision.

SMA5, SMA20, EMA12, EMA26, BBLower and BBUpper are supporting calculations retained in the full feature table. They do not add model inputs. There is no MACD signal line or histogram feature. Ticker encoding is deferred to Stage 4.

## Exact numerical conventions

### Rolling windows and standard deviations

- Every rolling calculation requires its full window (`min_periods=window`). A five-session average includes the current close and four earlier closes.
- Both standard deviations use the population convention, `ddof=0`: ten daily returns for volatility and twenty closes for the Bollinger bands.
- Ten returns require eleven consecutive closing observations. Five-session momentum requires six closes.
- Bollinger bands are `SMA20 ± 2 × std20(Close)`. A valid position may be below 0 or above 1; it is not clipped.

### EMA and MACD

Each uninterrupted valid segment seeds its EMA with the first close. Subsequent values use:

```text
alpha = 2 / (span + 1)
EMA[t] = alpha × Close[t] + (1 - alpha) × EMA[t-1]
```

This is pandas `ewm(span=span, adjust=False, min_periods=span, ignore_na=False).mean()`. The recursive state starts at the first close, but an EMA is not exposed until its full span has been observed. MACD first becomes mathematically available at the twenty-sixth close, when both averages exist. Observations are never padded to start either EMA.

### Wilder RSI-14

First calculate the first fourteen close-to-close changes from fifteen closes. A gain is the positive part of a change; a loss is the positive magnitude of a negative change. The first average gain and average loss are their arithmetic means over those fourteen changes. The first RSI belongs to the fifteenth close.

Every later session updates both averages with Wilder's rule:

```text
new_average_gain = (13 × previous_average_gain + current_gain) / 14
new_average_loss = (13 × previous_average_loss + current_loss) / 14
```

With positive gain and zero loss, RSI is 100. With zero gain and positive loss, RSI is 0. When both averages are exactly zero, a fully flat segment is assigned RSI 50 as an explicit neutral convention. This special case does not replace other unavailable values with zero or 50. Before the seed exists, RSI remains unavailable.

### Undefined calculations and invalid input

Zero denominators produce unavailable (`NaN`) results and audit reasons. In particular, a zero previous volume makes volume change undefined; a flat twenty-close window has zero band width and an undefined Bollinger position. Infinite arithmetic results also become unavailable. They are not replaced with arbitrary zeros, clipped or imputed.

The feature input check requires finite positive OHLC, consistent high/low bounds and finite non-negative volume. It reuses the Stage 2 OHLC rounding tolerance. Zero volume is permitted as a provider observation, but remains subject to the Stage 2 review warning and can make the next volume-change feature undefined. Duplicate ticker/date keys or ambiguous schemas are rejected instead of selecting an arbitrary row.

## Full history, warm-up and missing sessions

`src/features.py` calculates each ticker independently, in chronological order, using only its current and past completed daily observations. It never consumes target columns. Research and dashboard monitoring call the same calculation functions.

The Nasdaq exchange calendar identifies expected sessions, including holidays and early closes. Weekends and exchange holidays are not gaps. If an expected session is absent, **all rolling, EMA and RSI state restarts at the next valid observation**. An invalid observed row also breaks the segment. Calendar failures stop safe calculation; there is no weekday-only fallback. Aware timestamps are interpreted in `America/New_York` before extracting the exchange date; canonical naive daily labels retain their date. No OHLCV value is forward-filled or interpolated.

The full feature table retains every input observation, including invalid and initial unavailable values, together with:

| Audit field | Meaning |
| --- | --- |
| `SegmentId` | A separate consecutive valid history segment within each ticker; invalid rows have 0. |
| `HistoryCount` | Number of consecutive valid observations seen in that segment, including this one. |
| `InputValid` | Whether the observed OHLCV/session passes the feature input checks. |
| `GapBefore` | Whether an expected session was missing before this observation. |
| `Warmup` | A valid observation with fewer than 60 consecutive observations. |
| `FeatureEligible` | Valid input, at least 60 consecutive observations and all ten features finite. |
| `FeatureIssues` | Reasons for invalid input, restarted history, warm-up or undefined values. |

Many individual indicators are mathematically available before session 60. Their earlier values remain in `features_full.parquet` and may be inspected on the monitoring chart. For modelling eligibility, the project adopts the proposal's **minimum 60 completed-session history** consistently: the first 59 valid rows of each uninterrupted segment are policy warm-up. A later row with an undefined feature is excluded separately, even after that history requirement is met.

For future inference, 60 sessions is a minimum requirement, not a reason to discard older stored history. EMA and RSI depend on their earlier recursive state. Future code must use the full stored past series, or a separately validated saved state that reproduces it. Indicators must not be restarted using only the last 60 rows or at the beginning of a user-selected chart window.

## Historical labels and target metadata

For every observation, `src/labels.py` asks the calendar for the **next expected trading session** and looks for that date in the same ticker's research data:

- Next adjusted Close greater than the current adjusted Close: `Label = 1` (**Bullish**).
- Next adjusted Close lower: `Label = 0` (**Bearish**).
- Exactly equal at full saved precision: no label; report `equal_close` and exclude it from labelled modelling examples.
- Missing or invalid next-session Close: no label. A later available session is never substituted.

Labels are retrospective historical facts, not predictions or Buy/Sell instructions. The last research observation has no available future target inside the research snapshot. Its expected target date may be recorded as metadata, but no 2026 monitoring price is consulted and no Bearish label is inferred from the missing price.

`labels_full.parquet` retains `RowId`, `Ticker`, `Date`, `TargetDate`, `CurrentClose`, `NextClose`, nullable `Label` and `LabelStatus`. The row identifier is `TICKER:YYYY-MM-DD`. Target statuses distinguish labelled, equal-close, missing-next-session, final-without-target and invalid-price cases.

**None of `TargetDate`, `CurrentClose`, `NextClose`, `Label` or `LabelStatus` is a model input.** Date, ticker, row identifiers, partitions and history/audit fields are metadata too. Future-derived columns are kept for alignment and evaluation only. Stage 4 must select the ten named numerical input columns explicitly rather than feeding every numeric saved column to a model.

`inference_eligible.parquet` retains valid feature rows independently of label availability. Therefore a feature-eligible final research observation remains available for future inference preparation even though it cannot appear as a labelled training example. `eligible_labelled.parquet` is the separate intersection of feature eligibility and an available strict direction label, before target-boundary exclusions.

## Chronological research partitions

Take the sorted unique dates with at least one `FeatureEligible` row **before examining labels or excluding equal-price outcomes**. Let their count be `N`:

```text
training dates   = first floor(70 × N / 100) dates
validation dates = next floor(15 × N / 100) dates
test dates       = remaining dates
```

This deterministic rule keeps every ticker from the same feature date in one period. It is not random splitting, and class balance never determines boundaries. The date universe includes a feature-eligible final unlabelled date. Insufficient history to form all periods and four training blocks is a clear error.

After assigning labelled examples by feature date, exclude an example if its target date is outside that period's inclusive end. A training feature must not use a target from validation, and a validation feature must not use a target from test. Target dates must be strictly later than feature dates. Missing dates or duplicate/unknown row keys fail explicitly.

Indicators are calculated before partitioning, so earlier history from training can legitimately inform a validation indicator. This is past context, not future leakage. No scaler, imputer, encoder, selector or other fitted preprocessing is fitted to the combined dataset in Stage 3.

`split_manifest.json` records date boundaries, the rounding rule, unique eligible-date counts, per-ticker row counts before and after target exclusions, and exclusion reasons. `model_ready.parquet` combines the three purged tables with a `Partition` metadata field; it is not a training operation.

## Three expanding-window folds

Only the main training **date universe** is divided into four consecutive blocks. Each receives `floor(training_date_count / 4)` dates; any remainder is assigned one extra date to each earliest block. This uses feature eligibility, not outcomes, including eligible dates whose labels are unavailable.

| Fold | Training period | Fold-validation period |
| --- | --- | --- |
| 1 | Block 1 | Block 2 |
| 2 | Blocks 1–2 | Block 3 |
| 3 | Blocks 1–3 | Block 4 |

Every ticker for a given date stays together. Each fold is assembled from main-training assigned labelled rows before main-boundary purging, so all fold exclusions can be audited accurately. Fold-training targets must remain inside its training period. Fold-validation targets must remain inside its own validation period. The training history expands; no fold consults the main validation or test periods. There is no shuffling, oversampling, tuning or model fitting.

`fold_manifest.json` records the four blocks, each fold's periods and before/after counts. Fold tables are saved separately and retain `RowId` so they can be traced to the labelled input. The same row can appear in several training folds or be excluded in both a main-split and fold context. Consequently the exclusion audit's diagnostic contexts must not be summed as though they represented distinct global removed rows.

## Test-set protection and reporting

Test files may be checked for hashes, schema, date coverage and counts. Their outcomes must not determine formulas, feature selection, thresholds, split dates or model tuning. The dashboard provides monitoring indicators only and contains no final-test label browser.

A separate `class_distribution_audit.json` provides the proposal's reporting artifact. Its held-out statistics are reserved for that audit, not exploratory development. Training-only label summaries can describe the training data without using validation/test outcomes to choose the method. Stage 4 must preserve these boundaries.

`preparation_report.json` reports original, warm-up, feature-eligible, labelled and excluded rows per ticker, with reasons. The full feature and label tables remain available for traceability; nothing is deleted from the frozen research inputs.

## Commands and saved outputs

Open the project in a PowerShell terminal and use its existing interpreter. No environment activation or new market-data download is required:

```powershell
Set-Location -LiteralPath 'C:\Final Year Project\Capstone 2'
& '.\.venv\Scripts\python.exe' -m src.prepare_research
```

To make the choice explicit without changing the configuration:

```powershell
& '.\.venv\Scripts\python.exe' -m src.prepare_research --snapshot-id 'research_20261029T131113911416Z_274351db'
```

Recompute the preparation and compare its reproducibility evidence without replacing existing output files:

```powershell
& '.\.venv\Scripts\python.exe' -m src.prepare_research --verify-reproducibility
```

Outputs are stored separately from Stage 2 under `data/research_derived/stage3_<feature_version>_<fingerprint>/`. A complete compatible existing run is integrity-checked and reused. A changed selected input or preparation definition produces a separately identified run; frozen research and prior derived versions are not silently overwritten. The run manifest is the authoritative list of exact paths, checksums, software/code versions and preparation identity.

| Output within a Stage 3 run | Purpose |
| --- | --- |
| `features_full.parquet` | Every research OHLCV observation, all ten features, support values and eligibility audit. |
| `labels_full.parquet` | Every observation's strict target alignment/status, including unavailable labels. |
| `inference_eligible.parquet` | Feature-eligible rows kept independently of future label availability. |
| `eligible_labelled.parquet` | Feature-eligible labelled examples before partition-boundary exclusions. |
| `model_ready.parquet` | Purged train/validation/test union with partition metadata. |
| `partitions/train.parquet`, `validation.parquet`, `test.parquet` | The three chronological modelling periods after target exclusions. |
| `folds/fold_1/`, `fold_2/`, `fold_3/` | Separate `train.parquet` and `validation.parquet` for each expanding fold. |
| `split_manifest.json`, `fold_manifest.json` | Date definitions, rounding, row counts and boundary exclusions. |
| `excluded_rows.parquet` | Row/reason/context audit, including warm-up, unavailable labels and boundary exclusions. |
| `feature_definitions.json` | The exact ten-feature version and numerical conventions. |
| `preparation_report.json` | Per-ticker preparation coverage, eligibility and exclusion findings. |
| `class_distribution_audit.json` | Separate proposal-required reporting audit; no outcome-guided development. |
| `manifest.json` | Input/output hashes, selected snapshot, versions and run identity. |

If verification detects a changed or incomplete input/output, investigate it rather than editing manifests to match. Selecting a new research snapshot is an explicit methodological choice, not an automatic monitoring refresh. Stage 2 collection commands remain documented in the main README.

## Monitoring indicator view

The dashboard's **Technical indicators** tab uses only the selected stock's active saved monitoring generation. It calculates full-history features with the same functions, then selects exactly the dates used by Overview. Changing the chart period never resets rolling, RSI or EMA history. The cache includes the selected ticker, active monitoring revision, actual data and feature-definition version; a successful refresh therefore cannot reuse indicators from an earlier generation.

The view includes adjusted Close with optional SMA5/SMA20 overlays, RSI-14 reference lines at 30 and 70, and MACD with a zero reference line. References describe historical indicator values; they are not model predictions or trading instructions. An expandable table shows the ten feature values for recent selected sessions. Unavailable warm-up or undefined values are explained and left unavailable. It writes no research outputs, labels or datasets during page interaction.

## Verification and limits

Focused synthetic tests cover independently expected calculations, RSI/EMA conventions and edge cases, missing sessions, ticker isolation, future-data leakage, strict target alignment, equality and final-label exclusions, date partitions, target purging, expanding folds, input preservation, reproducibility and monitoring stock/range/cache behaviour. Synthetic test observations are never shown as real downloaded data.

Run the tests and the read-only real-data preparation checks with the project interpreter:

```powershell
& '.\.venv\Scripts\python.exe' -m pytest -q
& '.\.venv\Scripts\python.exe' -m src.prepare_research --verify-reproducibility
```

The completion handover records which commands actually passed, the resulting real counts/ranges and any remaining browser checks. A test or HTTP success alone does not claim visual verification. Data-provider revisions, availability and usage permissions remain limitations; this stage neither downloads replacement snapshots nor publishes the application.

Official API references for the chosen numerical behaviour are [pandas rolling windows](https://pandas.pydata.org/docs/reference/api/pandas.DataFrame.rolling.html), [rolling standard deviation](https://pandas.pydata.org/docs/reference/api/pandas.core.window.rolling.Rolling.std.html) and [exponentially weighted calculations](https://pandas.pydata.org/docs/reference/api/pandas.Series.ewm.html). The existing [Stage 2 methodology](stage2-methodology.md) documents the data provider, adjustment settings and Nasdaq calendar.

The algorithmic leakage checks apply to the fixed downloaded snapshot. As recorded in Stage 2, Yahoo's retrospective corporate-action adjustments are not a point-in-time database of values known on each historical date. This provider limitation remains documented for Stage 4; it does not justify changing the fixed inputs or inspecting test outcomes to choose a method.

Actual prepared counts, retained-versus-assigned date ranges, fold periods and verification outcomes are recorded in [Stage 3 results](stage3-results.md). The final delivery passed 222 automated tests and byte-level real-output reproducibility. The original input and monitoring hashes were unchanged. No blocking preparation issue remained; browser visual checks are manual.
