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

## 11.3 Forecast history, daily recording and backup (28 November 2026)

### Daily recording on the laptop

`python -m src.daily_job` (wrapper `scripts\daily_job.cmd`) runs three steps for the five evaluated stocks:

1. It refreshes their daily data (the normal Refresh, with its cooldown).
2. It scores earlier forecasts whose target session has completed.
3. It records the next-session forecasts.

The history saves a forecast only if its target session has **not** opened yet, so a late run cannot add a forecast after the fact. Each run adds one line to `data/logs/daily_job.jsonl`.

**Scheduled task.** It is registered as **"Capstone2 daily forecasts"** in Windows Task Scheduler:

- weekdays at **7:00 pm Malaysia time**, which is after the US close (4–5 am) and before the next US open (9:30–10:30 pm);
- if the laptop was off at 7 pm, it runs as soon as the laptop is back on;
- it is allowed on battery.

The first scheduled run is Monday 30 November 2026.

**First run by hand (Saturday 28 November):**

- forecasts for Monday 30 November were recorded for MSFT, AMZN, GOOGL and NVDA (AAPL's had already been saved when its page was viewed);
- the live record now holds **14 forecasts: 9 scored (4 correct) and 5 pending**.

To pause or remove the schedule, open Task Scheduler and find "Capstone2 daily forecasts".

### Forecast history online

The online copy starts with no saved data. On first start it copies `deploy/history_snapshot.sqlite3`, a snapshot of the laptop's history, so Signal history is not empty. The rules:

- **An existing history database is never replaced.** The laptop's own database, and any test database, are never touched by the snapshot.
- **Refreshing the online history:**
  1. run `python -m src.history snapshot` on the laptop;
  2. commit and push;
  3. in Streamlit, choose **Manage app → Reboot app**.
- **The current snapshot (28 November)** holds 1,109 forecasts: 1,095 retrospective and 14 recorded.
- **The laptop is the authoritative record.** Forecasts recorded online are lost when the hosted app restarts, because Community Cloud does not keep files.

### Backup and restore

`python -m src.backup` covers the `data/` folder, which is never on GitHub:

| Command | What it does |
| --- | --- |
| `create [--to FOLDER]` | Zips `data/` (default folder `Documents\Capstone2 backups`) with a manifest of every file's SHA-256, then re-reads the zip and checks every file. Secrets are never included. |
| `verify <zip>` | Checks a backup against its manifest. |
| `restore <zip> [--replace]` | Checks the backup first. It restores only into an empty or missing `data/` folder. With `--replace`, the current folder is renamed `data.before-restore-<time>` (kept, never deleted). Every restored file is checked again. |

**First real backup (28 November):** `capstone2-data-20261128-103247.zip`, 740 files, 50.5 MB, checked successfully.

**Tests** (`tests/test_backup_and_daily_job.py`, temporary folders only):

- restored files are byte-identical to the originals, and lock files are skipped;
- existing data is never overwritten without `--replace`, and with it the old data is kept aside;
- damaged and foreign zips are refused, and an empty folder is reported as having nothing to back up;
- the daily job keeps going when one stock fails, and reports it;
- the snapshot starts a new database but never replaces an existing one;
- the snapshot command copies the history.

## 11.2 Online (28 November 2026)

**Deployed** to Streamlit Community Cloud at `https://capstone2-stockmarketdesk.streamlit.app`:

- from the private GitHub repository, branch `main`, file `app.py`, with Python 3.13;
- the Gemini key is held only in the host's Secrets settings;
- a new key was created and the old, exposed key deleted.

All 82 pinned packages were first checked to have ready-made Linux builds for Python 3.13.

**Access: private.** "Make this app public" is off, so only invited, signed-in viewers can open it. Opening the link without signing in showed Streamlit's sign-in page, as intended.

**Online check, signed in through the browser pane:**

| Check | Result |
| --- | --- |
| First view of Apple | Downloaded automatically (11.1 fix). $358.54, session 27 Nov; risk Medium (1.8%, Moderate); direction Bearish for 30 Nov (Low); the notice is visible |
| "Why this prediction?" | Works from the packaged background: strongest Bullish push is price range, strongest Bearish push is MACD; base value and contributions reconstruct P(Bullish) 47.34% |
| All seven tabs | Overview, Intraday, Technical indicators, Signal history, History, Data quality and About all render; no error boxes |
| Signal history | Seeded from the snapshot: AAPL 4 recorded forecasts (3 scored, 1 pending), the same as the laptop |
| Malaysia → Maybank | Downloaded on first view; RM10.34; risk Low (1.0%) with Bursa evidence "67 of 100 on 96 of the 100 largest Bursa stocks"; direction Bearish (Low, about 53 of 100) |
| Chatbox | Answered "Explain this stock's current signal" for Maybank, with model `gemini-3.5-flash-lite`. Every figure matched the page; it used the "model score" wording; Bursa evidence quoted exactly |

**To give access**, use Share → Invite and add email addresses. Viewers sign in with that email.

## 11.4 Data use and privacy (28 November 2026)

The full statement is [Data use and privacy](data-use-and-privacy.md). It covers:

- each data source's terms, and how the project complies;
- what the dashboard stores (no accounts and no personal data);
- responsible use;
- UAT data handling.

**Findings from the terms checked:**

- **Yahoo Finance via yfinance** is intended for personal use. That is why the hosted copy is private, and why price data is never committed or offered for download. A public release would need a licensed data provider; this is recorded as a limitation for the report.
- **The Gemini free tier** may use submitted questions to improve Google's products, and human reviewers may read them. The assistant sends only the dashboard's own facts and the user's question. The chat panel already warned "do not type personal information".

**Changes:**

- **UAT information sheet.** A new paragraph explains that assistant questions go to Google's Gemini free tier and must not contain personal information.
- **Consent form.** A new tick box covers the same point.
- **Layout.** The information sheet's text is 10.5 pt, and the risks sentence moved into "Do I have to take part?", so the form still fits on two pages.
- **About tab.** A short "Data and privacy" paragraph points to the full statement.

697 automated tests pass.

## 11.5 User guide and handover guide (28 November 2026)

- **[User guide](user-guide.md)** for users, UAT participants and examiners, in plain language with seven screenshots of the real dashboard (taken 28 November, saved in `docs/images/user-guide/`). It covers opening the app, choosing a stock, reading the risk outlook and direction forecast, the explanation, every tab, the watchlist, the assistant (with the Gemini privacy warning), refreshing data, what the dashboard can and cannot tell you, common problems and a glossary.
- **[Handover and maintenance guide](handover-guide.md)** for whoever maintains the system: how the parts fit together, setup on a new computer, the six rules that protect the research results, routine jobs (daily recording, weekly backup, online snapshot, stock lists, yearly Bursa holiday review), the online copy, the Gemini key and assistant settings, backup and restore, testing, common changes, troubleshooting and known limitations.

**Checks:**

- every relative link in both guides points to an existing file;
- the commands in the handover guide were run and work: `src.history summary`, `src.backup --help`, `pip_audit --version`;
- every figure in the screenshots matches the dashboard at the time; the assistant's answer in the screenshot quoted the locked test exactly (Macro F1 0.499, balanced accuracy 0.503, baselines 0.485 and 0.350).

### Online re-check after 11.4 and 11.5 (28 November 2026, evening)

The hosted copy was checked again after the 11.4 and 11.5 pushes:

| Check | Result |
| --- | --- |
| Apple | Up to date (27 Nov), $358.54, risk Medium (1.8%), direction Bearish (Low), the notice visible; identical to the laptop |
| "Why this prediction?" | Same explanation as the laptop: base value and contributions reconstruct P(Bullish) 47.34% |
| All seven tabs | Render with no error boxes |
| About tab | Shows the new "Data and privacy" paragraph (11.4 change is live) |
| Signal history | 4 recorded AAPL forecasts, 1 pending, 2 of 3 correct; the same as the laptop |
| Maybank | Up to date (27 Nov), RM10.34, risk Low with Bursa evidence, direction Bearish (about 53 of 100) |
| Chatbox | The first question got "Gemini is temporarily unavailable" (Google busy; the panel handled it cleanly). Asked again a minute later, it answered: Maybank RSI-14 67.2 on 27 Nov, matching the Technical indicators chart (67.19), with RSI described as a reference level, not a buy or sell signal |

**Note for the report and the demonstration:** the free Gemini tier is occasionally busy. The app shows a clear message and the rest of the dashboard is unaffected; asking again usually works.

## 11.6 Demonstration, final verification and release candidate (28 November 2026)

### Demonstration script

[Demonstration script](demo-script.md): a 12–15 minute running order in ten sections (risk outlook first, the direction forecast with its honest reliability, the explanation, signal history, any US stock, Malaysia, watchlist, the assistant including a refused advice question, behind the scenes, close). It includes:

- preparation the day before and 30 minutes before (wake the online app, start the laptop copy as a fallback, pre-open Technical indicators);
- a **fallback for each failure**: online app asleep or broken, no internet (the laptop copy works offline on saved data; skip the two steps that need the network), Gemini busy, a download refused, the laptop failing (screenshots on phone or USB);
- short answers to likely examiner questions, each pointing to its evidence.

### Readiness check

`python -m src.demo_check [--online]` reads, never changes, and reports OK, WARN or FAIL for: the saved model (checksums), saved prices for the five evaluated stocks and Maybank, a forecast with its explanation, the forecast history, the last daily job, the newest backup, the Gemini key (never shown), whether the online snapshot is behind the laptop, and optionally whether the online app answers. 10 new tests (`tests/test_demo_check.py`) use temporary files only.

First run: 7 OK and 1 WARN; Maybank's saved prices ended on 19 November. Maybank was refreshed with the normal Refresh (6 new sessions, to 27 November), and the re-run was **8 of 8 OK**. With `--online` the hosted app answered (HTTP 303 to sign-in, as expected for a private app).

### Final verification

| Check | Result |
| --- | --- |
| Full test suite (laptop) | **707 passed** |
| Fresh clone from GitHub into an empty folder, new environment, pinned packages | Installed cleanly; **670 passed, 19 skipped** (the skips need real downloaded data or the optional Word/Excel tools); the model loaded with its checksums verified |
| Online app | Checked page by page earlier the same evening (see "Online re-check" above) |
| Secrets | No key-like strings in any commit; `data/` and `.streamlit/secrets.toml` not tracked |

### Release

The code is tagged **`v1.0-rc1`** (release candidate). The final **`v1.0`** tag is planned for no later than 3 January 2027, after:

1. the first scheduled daily job runs (Monday 30 November, 7 pm) and is confirmed in `data/logs/daily_job.jsonl`;
2. user acceptance testing (Stage 10 Part B) and any fixes it leads to;
3. a last `demo_check --online`, full test run and online check.
