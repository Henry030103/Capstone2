# Stage 11 — Deployment and handover: results

This document records the results of each part of Stage 11.

## Plan

| Part | Work |
| --- | --- |
| 11.1 | Deployment readiness: start correctly with no saved data, explanations without research data, memory use |
| 11.2 | Go online: Streamlit Community Cloud, invite-only, with the key in the host's secrets settings |
| 11.3 | Forecast history and backup: daily recording on the laptop, history snapshot online, backup and restore |
| 11.4 | Data use and privacy statement (Yahoo personal-use terms, Gemini terms) |
| 11.5 | User guide; handover and maintenance guide |
| 11.6 | Demonstration script and fallback; final verification; `v1.0` release |

**Choices approved on 22 November 2026:**

- Streamlit Community Cloud, invite-only, with the laptop as the demonstration fallback;
- the online forecast history is a snapshot from the laptop;
- forecasts are recorded daily on the laptop.

## 11.1 Deployment readiness (22 November 2026)

A host or a fresh copy of the GitHub repository starts with **no saved data**. Its `data/` folder is empty and is never committed, so the research data is missing too. Two problems would have appeared online. Both are fixed.

### Problem 1: no explanations without research data

"Why this prediction?" built its SHAP background by selecting 256 rows from the Stage 3 training partition (`data/research_derived/.../partitions/train.parquet`). That file is not on GitHub, so every online explanation would have shown "Explanation unavailable".

**Fix.** `python -m src.explanations package` saved that exact 256-row sample once to `models/explanation_background/`:

- `background.parquet` (27 KB) holds the nine indicator values and the stock for each row. It contains no prices.
- `background.json` records the Stage 3 identifier, the training partition's SHA-256 and row count, the sampling settings (256 rows, seed 42), the selected row identifiers and the sample's own SHA-256.

The dashboard uses the full training partition when it exists, as before. Otherwise it uses the package, but only after checking that the package was made from this model's own training data and has not been changed.

**Evidence** (`tests/test_explanation_package.py`):

- the package is identical, row for row, to a fresh selection from the training partition;
- **explanations are exactly identical from either source**, with every contribution, the base value and the score equal, for AAPL and Maybank;
- an altered sample, a package recording different training data, or a missing package is refused, and the explanation is withheld.

### Problem 2: the default stock was not downloaded on a fresh start

Every stock outside the configured list downloads automatically the first time it is opened. The configured stocks (the five evaluated stocks and the dashboard list) were assumed to be saved already. So on a fresh copy, **the first page every visitor sees, Apple, showed "No saved monitoring dataset"** until someone pressed Refresh.

**Fix.** A configured stock with no saved data is now downloaded on first view, once per visit, the same way as every other stock. If the download fails, the warning and the Refresh market data button are shown as before.

**Evidence:**

- **New tests:**
  - a configured stock is downloaded once on first view and not again on later page updates;
  - a failed download keeps the Refresh offer.
- **A new safety guard in `tests/conftest.py`** refuses any first-view download that has no fake downloader and temporary folder, so no test can reach Yahoo or write real data.

### Cold-start check with real downloads

`python -m src.cold_start_check` points the whole app at a new, empty temporary data folder, using the new `CAPSTONE_DATA_ROOT` setting. The project's own `data/` folder is never touched. The check then acts as a first-time visitor:

1. It opens Apple, which is downloaded from Yahoo.
2. It checks the price in $, the risk outlook, the forecast, the visible "not financial advice" notice and the explanation, then opens all seven tabs.
3. It switches to Malaysia; Maybank is downloaded, and the same checks run in RM.
4. It opens the watchlist.

**Result (22 November 2026): no problems.** The report is `reports/stage11/cold_start.json`.

| Measure | Result |
| --- | --- |
| Stocks downloaded on first view | AAPL, MY.1155 |
| Research data present | No (as on a host) |
| Explanations | Working, from the packaged background |
| **Peak memory** | **300 MB**, well under Community Cloud's limit of roughly 1 GB guaranteed |
| First page for the very first visitor | 37 s: app start, US stock directory, Apple's download, the model and the explanation set-up |
| Switching to Malaysia (Maybank's first download) | 14 s |
| Each tab afterwards | 0.3–1.0 s, except Technical indicators (see below) |

### Known issue (Low): first opening of Technical indicators takes about 9 seconds

The first time the Technical indicators tab is opened for a stock, it takes about 9 seconds. Later openings take under 1 second. This happens on the developer's laptop too (8.7 s, then 0.7 s), so it is not caused by deployment.

The cause is the frozen Stage 3 feature calculation, which takes 6.5 s over Apple's 2,736 sessions. Stage 3's fingerprint rules forbid changing that code. A faster, separately tested copy could be added later if user testing shows the wait is a problem.

The Technical indicators tab is not used in the UAT tasks.
