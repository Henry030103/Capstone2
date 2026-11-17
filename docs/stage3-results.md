# Stage 3 preparation results

Input snapshot: research_20261029T131113911416Z_274351db.
Feature version: daily-ten-v1. Derived version: stage3_daily-ten-v1_56df41c9f9659bac.
Derived directory: C:\Final Year Project\Capstone 2\data\research_derived\stage3_daily-ten-v1_56df41c9f9659bac.

## Per-stock counts

| Ticker | Original | Policy warm-up | Feature eligible | Labelled before boundary purge | Final model rows | Total excluded | Equal closes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AAPL | 2514 | 59 | 2455 | 2448 | 2446 | 68 | 6 |
| MSFT | 2514 | 59 | 2455 | 2441 | 2439 | 75 | 13 |
| AMZN | 2514 | 59 | 2455 | 2450 | 2448 | 66 | 4 |
| GOOGL | 2514 | 59 | 2455 | 2451 | 2449 | 65 | 3 |
| NVDA | 2514 | 59 | 2455 | 2451 | 2449 | 65 | 3 |

Policy warm-up requires 60 consecutive valid sessions; the first 59 rows are not model-ready. The initial 25 rows have at least one mathematically unavailable feature, overlapping with policy warm-up. There were no invalid inputs or gap restarts in this selected snapshot.
The final 2025-12-31 observation for every stock remains in inference-eligible features but has no historical target price or label. No 2026 monitoring observation was used. Total unique model exclusions comprise 295 policy warm-up rows, 29 equal-close rows, five unavailable final targets, and ten main-boundary exclusions.

## Main date partitions

| Partition | Assigned eligible date period | Retained feature dates | Rows before purge | Rows after purge | Boundary exclusions |
| --- | --- | --- | ---: | ---: | ---: |
| train | 2016-03-30 to 2023-01-24 | 2016-03-30 to 2023-01-23 | 8568 | 8563 | 5 |
| validation | 2023-01-25 to 2024-07-12 | 2023-01-25 to 2024-07-11 | 1835 | 1830 | 5 |
| test | 2024-07-15 to 2025-12-31 | 2024-07-15 to 2025-12-30 | 1838 | 1838 | 0 |

Boundaries use 2,455 unique eligible feature dates before labels: floor(70% N)=1,718 training dates; floor(15% N)=368 validation dates; the remaining 369 dates form test. Outcomes do not set dates. One target-crossing row per stock is purged from training and validation. Test integrity/schema/counts were checked without using test outcomes to choose the methodology.

## Expanding-window folds

| Fold | Training date period | Rows | Fold-validation date period | Rows |
| --- | --- | ---: | --- | ---: |
| 1 | 2016-03-30 to 2017-12-08 | 2135 | 2017-12-11 to 2019-08-27 | 2141 |
| 2 | 2016-03-30 to 2019-08-27 | 4281 | 2019-08-28 to 2021-05-11 | 2136 |
| 3 | 2016-03-30 to 2021-05-11 | 6422 | 2021-05-12 to 2023-01-24 | 2136 |

Training-date block sizes are 430, 430, 429 and 429. Every fold excludes five training and five fold-validation boundary rows. These contextual diagnostics can repeat an example already counted in the main-split audit, so they must not be added to global unique exclusions.

## Verification

- 222 automated tests passed; 46 warnings were upstream calendar deprecations.
- A second real preparation reproduced every output checksum byte for byte.
- Input research and existing monitoring files matched protected SHA-256 baselines.
- Real saved monitoring application checks passed for all five stocks. SMA/RSI/MACD values in a one-session visible window matched full-history calculations.
- Exactly ten numerical model features are whitelisted. Target dates, future closes, labels, ticker/date identifiers and supporting averages/bands are metadata, not additional model inputs.
- No models, fitted preprocessing, feature selection, prediction signals, downloads, intraday services or deployment were performed.
- Browser access was unavailable; the new tab still needs manual visual inspection.

Full definitions and commands: [Stage 3 methodology](stage3-methodology.md). The report-only class-distribution artifact remains separate from development summaries.
