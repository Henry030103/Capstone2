# Stock Market Decision-Support Project

**Project title:** An Intelligent Decision-Support Framework for Stock Market Monitoring and Trading Signal Recommendation

**Guides:** [User guide](docs/user-guide.md) (how to use the dashboard, with screenshots) · [Handover and maintenance guide](docs/handover-guide.md) (setup, routine jobs, online copy, backup, troubleshooting) · [Data use and privacy](docs/data-use-and-privacy.md) · [Demonstration script](docs/demo-script.md) · [Stage 11 deployment results](docs/stage11-results.md). Before a demonstration run `.venv\Scripts\python.exe -m src.demo_check --online`.

## Current scope: Stage 10 (testing and evaluation)

Stage 10 Part A (system testing) is complete. It adds:

- end-to-end tests on the real saved data for six stocks, with the network blocked;
- security, known-answer and accessibility tests;
- an error analysis of the locked final test;
- a live chatbox check;
- speed measurements;
- a fresh-install test.

Ten defects were found and fixed: one High (forecasts failed on a fresh download because Git changed the model files' line endings), three Medium and six Low. See the [Stage 10 test plan](docs/stage10-test-plan.md) and [Stage 10 results](docs/stage10-results.md). The Part B user acceptance testing materials are ready in [docs/uat](docs/uat/README.md): a facilitator guide, consent form, task sheet, observer sheet, questionnaire with the System Usability Scale, a results spreadsheet and an analysis script.

### Stage 9 (Parts A and B)

Stage 9 Part A makes **every listed US company stock** (about 5,900 on Nasdaq, NYSE, NYSE American and other US exchanges, from the official Nasdaq Trader directory) searchable in one combined **search or choose** box. It sits under a **Market** selector (United States) and an **Exchange** filter. A stock's history downloads the first time it is opened, with per-session and daily limits; later updates use Refresh market data. Unused on-demand data is tidied away automatically. The five evaluated stocks (⭐) keep their locked-test results. Every other listed stock receives an **applied-model** forecast from the same saved model, with an evidence note (tested on 50 other US stocks in 2026: 52.1% correct versus a 47.8% baseline; see [generalisation results](docs/generalisation-results.md)). A warning appears when inputs are far outside the training range. Every stock page now leads with a **risk outlook** for the next 20 trading days: Low, Medium or High expected daily moves, with Good tested reliability (67% of levels right on 50 never-seen stocks against 33% by guessing; correlation 0.78). The direction forecast follows as a secondary, low-reliability signal. See [risk outlook results](docs/risk-outlook-results.md). A personal **watchlist** is kept in the page's web address, and a **Watchlist** overview page lists it. See [Stage 9 methodology](docs/stage9-methodology.md) and [Stage 9 results](docs/stage9-results.md).

Stage 9 Part B adds **Malaysia (Bursa Malaysia)**. Choose *Malaysia (Bursa) · MYR* in the Market selector, then *Top 100 (largest)* (default) or *All Bursa stocks* (1,057). Search by short name, code or company (MAYBANK, 1155, Malayan Banking). Every US feature works for Bursa stocks: monitoring, charts, indicators, risk outlook, direction forecast with explanation, intraday (lunch break respected), data quality, watchlist and assistant. Prices are in RM and dates use Bursa's own calendar with verified holiday corrections. The frozen research code is untouched; market-aware copies are proven identical on US data. Both signals were tested unchanged on Bursa stocks (design committed first): direction 54.5% correct on 50 random stocks and 52.8% on the 96 largest (baselines 42.7% and 45.2%); risk outlook Moderate (67% of levels right on the largest stocks, 56% on random stocks). See [Part B method](docs/stage9-partb-bursa.md) and [Part B results](docs/stage9-partb-results.md).

### Previous scope: Stage 8

Stage 8 adds a **floating assistant**: a chat icon fixed to the bottom-right corner on every page shows a greeting on hover and, when clicked, opens a chat panel on the right (full screen on phones) with suggested questions and session conversation history. It is a grounded AI chat that explains the selected stock's dashboard (forecast, SHAP explanation, indicators, data dates, signal history and model evaluation). Each answer comes only from a **facts packet** built from the project's saved data, the reviewed [knowledge guide](docs/assistant-guide.md) and fixed rules: no invented facts, no buy/sell/hold advice, no guarantees, and no changes to forecasts. It uses the **Google Gemini API free tier** (`gemini-3.8-flash`, with Flash-Lite backups when Google is busy or a free quota runs out). The model gets no tools. The key lives only in the Git-ignored `.streamlit/secrets.toml` as `GEMINI_API_KEY`; without it the panel shows setup steps and everything else works. Limits: 500 characters per question, a 5-second pause, 20 questions per session and 200 per day. See [Stage 8 methodology](docs/stage8-methodology.md) and [Stage 8 results](docs/stage8-results.md).

### Previous scope: Stage 7

Stage 7 adds **prediction history and outcome tracking**. Each current forecast is saved once to a local append-only SQLite database (`data/history/predictions.sqlite3`) before its target session opens. The outcome is attached only after that session closes, using the Stage 3 label rule. A new **Signal history** tab shows stored forecasts with filters and separate summaries next to the previous-direction baseline. **Recorded** forecasts (genuinely saved in advance) and **retrospective** forecasts (calculated afterwards, only after the research period) are never mixed. Commands: `python -m src.history record | resolve | backfill | summary` and `python -m src.verify_stage7`. See [Stage 7 methodology](docs/stage7-methodology.md) and [Stage 7 results](docs/stage7-results.md). The full suite recorded **468 passing tests**; the model and final evaluation are unchanged.

### Previous scope: Stage 6

Stage 6 adds a **prediction explanation** inside the existing Next-trading-day prediction panel. It uses SHAP (`LinearExplainer`) on the fixed Stage 4 Logistic Regression to show which grouped features pushed the Bullish/Bearish estimate, with original feature values, plain-language summaries, a training-only background reference and reconstruction checks (baseline plus contributions must match the model's score and probability). Explanations are in Bullish log-odds, are not probability percentage-point changes, and do not improve accuracy or show why a price moved. [Stage 6 methodology](docs/stage6-methodology.md) records the method; [Stage 6 results](docs/stage6-results.md) records verification.

Stage 6 was verified locally on 17 November 2026: explanation reconstruction passed for AAPL, MSFT, AMZN, GOOGL and NVDA, all 216 protected data/model files were unchanged, and the full regression suite recorded **442 passing tests**. Two manual checks remain open: live Intraday behaviour with explanations installed, and the historical/unavailable explanation messages. SHAP is the only addition; no model was retrained and the final evaluation was not repeated.

### Previous scope: Stage 5

Stage 5 adds **Intraday**, a separate regular-session monitoring tab with five-minute Yahoo Finance bars, aligned price/volume charts, manual refresh and optional two-minute auto-refresh. Auto-refresh starts **OFF** and polls only the selected stock while Intraday is active. The daily summary and prominent **Next-trading-day prediction** panel retain their completed-daily inputs and fixed saved model. [Stage 5 methodology](docs/stage5-methodology.md) records the provider, temporal conventions, controls and isolation; [Stage 5 results](docs/stage5-results.md) records real access, verification and remaining checks.

The saved full Stage 5 suite recorded **420 passing tests**. The resumed volume-chart and prediction-panel checks recorded **23 passing tests**, with overlap; these counts must not be added together. Intraday volume now defaults/resets to a linear axis including zero and all valid bars. Interactive zoom remains available; double-click the chart or choose **Reset axes** to restore the full view. The exact original screenshot state was not available for replay, so retained zoom is a possible explanation rather than a proven diagnosis. See the results for current live-control and manual visual-check status.

Stage 5 implementation and nonvisual verification are complete. The interrupted actual-server checks saved passing results for eligible auto-refresh, scoped daily-prediction isolation, Pause, inactive tabs and stock switching; those results were reused. The final hash check matched all 184 current protected files while retaining the documented newer AAPL/MSFT generations and four mutable differences from the original baseline. Browser visual inspection remains manual. The verified local URL is **http://127.0.0.1:8501**; saved verification observations are timestamped and are not current quotes.

Stage 4 is complete: leakage-safe Logistic Regression and Random Forest pipelines, simple baselines, saved-fold tuning, validation selection, one guarded final test evaluation, versioned model artifacts and saved-model dashboard inference are implemented and verified. [Stage 4 methodology](docs/stage4-methodology.md) explains the procedure and Windows commands; [Stage 4 results](docs/stage4-results.md) records the real scores, verification, current prediction dates and remaining visual checks. The interrupted handover was finished without retraining, changing model selection or repeating final evaluation.

The fixed active version is `stage4_daily-v1_68147cd646af7d04`: Logistic Regression (`C=0.01`, balanced class weights), nine numerical features plus ticker encoding. Bollinger position was removed through the proposal's training/validation procedure. Final Macro F1 is **0.498804** and balanced accuracy **0.502949**, indicating weak, near-chance performance; majority and previous-direction baseline Macro F1 are **0.349841** and **0.484824**. The Stage 4 full regression suite passed **329 tests**, with later focused prediction-placement and real five-stock application checks. The user checked the prominent prediction panel after its fix; that check does not establish Stage 5 intraday visual verification. Model files and frozen research/Stage 3 inputs remain unchanged. A subsequently published AAPL monitoring generation is preserved and checked separately from the earlier timestamped inference report.

Stage 4 reads the explicitly selected `data/research_derived/stage3_daily-ten-v1_56df41c9f9659bac/`, sourced from `research_20261029T131113911416Z_274351db`. It verifies these saved artifacts instead of regenerating them. Stage 3's preparation passed 222 tests and byte-level reproducibility; its feature definitions, partitions and exclusions remain fixed. See [Stage 3 results](docs/stage3-results.md) for that earlier evidence.

The existing **StockInsight** remains a dark stock-monitoring dashboard with a compact company header, latest-session summary cards, aligned price and volume charts, quick period controls, and clearly separated history, quality details and project information. A new **Technical indicators** tab lets you inspect adjusted Close with optional SMA5/SMA20 overlays, RSI-14 and MACD for the same selected stock and period. The design is original and uses no third-party platform branding or proprietary assets. The full academic project title is available in **About**.

The working Stage 2 pipeline remains in place. Collection commands or the **Refresh market data** button download real daily Yahoo Finance history through `yfinance`, preserve original responses, validate and clean them, and save quality reports. The redesign reuses the existing `.venv`, project folder, stock configuration, saved datasets, and refresh safeguards. Changing a stock, chart type, period, or tab does not download or replace completed daily data. Intraday's separate active-view auto-refresh, when explicitly enabled, can request only recent bars for the selected stock.

The dashboard starts with AAPL (Apple), MSFT (Microsoft), AMZN (Amazon), GOOGL (Alphabet), and NVDA (NVIDIA). Stage 4 predictions support exactly these five evaluated stocks. The monitoring list can expand independently, but an added stock receives an understandable unsupported-prediction message until a separately evaluated model supports it.

The **Next-trading-day prediction** panel appears directly below the four historical market-summary cards and above all tabs/charts. It remains visible when changing tabs and uses the fixed saved model with the selected stock's latest completed monitoring row. It displays Bullish/Bearish direction, model-estimated probabilities, actual input/target dates, generation time in Asia/Kuala_Lumpur, model version and freshness. Invalid or insufficient history produces a visible **Prediction unavailable** reason in the labelled panel. Research evaluation metrics appear separately in the panel's **Model information** expander and are read from saved reports. Probabilities are not historical accuracy, guaranteed success or movement-size predictions.

The initial intraday universe is AAPL, MSFT, AMZN, GOOGL and NVDA, independently configured in `config/intraday.py`. Intraday prices use provider-returned OHLC with automatic adjustment disabled, separately from the adjusted daily charts. The feed is labelled **Delay not verified**; recent bar timestamps do not establish real-time service. Background collection outside an active user session and deployment remain **not implemented**. SHAP explanations were added in Stage 6, prediction history in Stage 7 and the AI assistant in Stage 8. Daily page interactions do not download daily history, retrain models or repeat final evaluation. Intraday requests occur only through its manual control or enabled active-view timer.

## Environment used for this setup

This setup uses Windows 64-bit, Python **3.13.17**, Streamlit **1.66.1**, and pip **26.2.2**. The project environment's interpreter is:

```text
C:\Final Year Project\Capstone 2\.venv\Scripts\python.exe
```

Stage 2 adds yfinance **1.7.0**, pandas_market_calendars **5.5.0**, Plotly **7.1.0**, and filelock **4.2.4**. Pytest and pypdf support testing and proposal reading. The tested installed versions are pinned in `requirements.txt` so they can be installed again later.

Stage 4 adds scikit-learn **1.9.1**, SciPy **1.18.1**, joblib **1.6.0**, threadpoolctl **3.7.0** and cloudpickle **3.1.2**. Training uses CPU execution with bounded parallelism of two.

## Files and folders

| Path | Purpose |
| --- | --- |
| `app.py` | Entry point for the Streamlit monitoring page. |
| `config/__init__.py` | Makes `config` a Python package. |
| `config/stocks.py` | Separate fixed research universe and expandable dashboard list. |
| `config/datasets.py` | Dates, paths, calendar, request limits, and cooldown. |
| `config/features.py` | Selected research snapshot, exactly ten model-input names and versioned numerical conventions. |
| `config/modeling.py` | Explicit Stage 3 selection, fixed seeds, threshold and bounded search spaces. |
| `config/intraday.py` | Independent intraday universe, provider, interval, refresh limits, cache and session policy. |
| `src/provider.py` | Bounded daily yfinance requests and retries. |
| `src/market_calendar.py` | Nasdaq schedules and completed sessions. |
| `src/validation.py` | Shared normalization, cleaning, quarantine, and quality reporting. |
| `src/storage.py` | Hashes, reload checks, snapshots, and atomic monitoring publication. |
| `src/collection.py` | Research, monitoring, and selected-stock refresh commands. |
| `src/dashboard.py` | Saved-data loading, charts, filtering, status, and refresh UI. |
| `src/dashboard_metrics.py` | Latest consecutive-session calculations and anchored chart periods. |
| `src/dashboard_charts.py` | Themed adjusted-price and aligned volume figures. |
| `src/dashboard_theme.py` | Reusable presentation styling for the dashboard. |
| `src/features.py` | Full-history, per-ticker causal technical calculations and eligibility audit. |
| `src/labels.py` | Strict next-expected-session historical labels, kept separate from inputs. |
| `src/research_splits.py` | Outcome-independent chronological partitions, target purges and three expanding folds. |
| `src/prepare_research.py` | Reproducible Stage 3 preparation command and versioned artifacts. |
| `src/dashboard_indicators.py` | Monitoring-only technical charts and display table using the shared feature functions. |
| `src/modeling.py` | Explicit model allowlists, shared fitted preprocessing, classifiers, baselines and evaluation metrics. |
| `src/train_models.py` | Separate development and guarded one-time final evaluation commands. |
| `src/prediction.py` | Trusted saved-model loading, strict latest-row validation, calendar targets and prediction caching. |
| `src/dashboard_prediction.py` | Daily prediction section and saved Model information. |
| `src/intraday_provider.py` | Replaceable, bounded five-minute provider adapter. |
| `src/intraday_calendar.py` | Regular-session context using the shared Nasdaq schedule. |
| `src/intraday_validation.py` | UTC-aware intraday validation, gap audit and revision upsert. |
| `src/intraday.py` | Shared intraday request limits, separate atomic cache and failure fallback. |
| `src/dashboard_intraday.py` | Active-view controls, scoped timer and intraday price/volume charts. |
| `src/explanations.py` | SHAP explanation of the saved Logistic Regression with training-only background and reconstruction checks. |
| `src/dashboard_explanations.py` | Explanation display inside the daily prediction panel. |
| `src/verify_stage6.py` | Read-only Stage 6 verification command and timestamped report. |
| `src/history.py` | Stage 7 append-only prediction history, outcome resolution, summaries and commands. |
| `src/dashboard_history.py` | Signal history tab. |
| `src/verify_stage7.py` | Stage 7 real-data verification with protected-file check. |
| `data/history/` | Local prediction history database (not in Git). |
| `src/assistant.py` | Stage 8 facts packet, rules, Gemini adapter with backup models, limits and safe errors. |
| `src/dashboard_assistant.py` | Floating assistant: bottom-right launcher, hover greeting, right-side chat panel and session history. |
| `src/verify_stage8.py` | Real-answer check with fixed and trap questions. |
| `docs/assistant-guide.md` | Reviewed knowledge guide sent to the assistant. |
| `src/universe.py` | Stage 9 stock directories: every US stock (official Nasdaq Trader files) and every Bursa Malaysia stock (Yahoo screener, ranked by market value); daily refresh, fallbacks, search helpers. |
| `src/markets.py` | Stage 9 Part B market definitions (currency, time zone, lunch break), market-aware calendars with Bursa holiday corrections (`config/bursa_calendar.py`), and internal `MY.<code>` tickers. |
| `src/market_data.py` | Market-aware validation, features and labels: US calls the frozen research functions; Bursa uses the same rules on the Bursa calendar. |
| `src/bursa_evaluation.py` | Bursa test of the direction model and risk outlook (`python -m src.bursa_evaluation`; design in `config/bursa_evaluation.py`). |
| `src/on_demand.py` | First-view downloads for any listed US or Bursa stock, guardrails and tidy-up (`python -m src.on_demand cleanup`). |
| `src/dashboard_watchlist.py` | Watchlist (kept in the page address) and Watchlist overview page. |
| `reference/us_stocks.csv` | Committed snapshot of the US stock directory, so the app works offline or on a first run. |
| `reference/bursa_stocks.csv` | Committed snapshot of the Bursa Malaysia stock list (1,057 stocks, ranked by market value). |
| `data/universe/` | Daily directory copy, download counter, view times and tidy-up record (not in Git). |
| `.streamlit/secrets.toml` | Local Gemini key and optional assistant settings (not in Git). |
| `data/assistant/` | Daily usage counter and optional UAT chat log (not in Git). |
| `src/verify_data.py` | Read-only saved-data checks and verification report. |
| `tests/` | Synthetic fixtures and application tests; never dashboard market data. |
| `data/raw/` | Original frozen research downloads and manifests. |
| `data/processed/` | Cleaned research OHLCV, quality reports, and quarantine. |
| `data/monitoring/` | Separately versioned monitoring data, reports, and active pointers. |
| `data/research_derived/` | Separate versioned Stage 3 features, labels, partitions, folds and preparation manifests. |
| `data/intraday/` | Bounded recent intraday bars, metadata and request state; never daily model inputs. |
| `models/` | Versioned complete pipelines, selection/evaluation evidence, checksums, active pointer and final-test guard. |
| `reports/` | Saved-data, input audit, tests and application verification reports. |
| `docs/` | Preserved proposal PDF, Stage 2/3/4/5 methodologies and results. |
| `docs/development-roadmap.md` | Agreed stages and requirements that continue into future work. |
| `requirements.txt` | Tested, pinned Python dependency versions. |
| `.streamlit/config.toml` | Supported Streamlit dark-theme settings. |
| `.gitignore` | Keeps environments, caches, secrets, generated data, databases, and model binaries out of Git. |
| `.vscode/settings.json` | Points VS Code's default Python interpreter to the project environment. |
| `.venv/` | This project's Python interpreter and installed packages; local and excluded from Git. |
| `.logs/` | Ignored local server logs, session details, and setup metadata. |

Generated datasets (`data/`) are excluded from Git; preserve the frozen research datasets separately, since a source-only copy does not include them. The small evaluated `models/` folder (Stage 4 artifact, evidence and final-test guard) **is** tracked in Git as a private backup. Git does not record empty folders. Recreate absent folders for a fresh setup if needed:

```powershell
New-Item -ItemType Directory -Force -Path 'data\raw', 'data\processed', 'data\monitoring', 'models', 'reports', 'docs'
```

## Open the project in VS Code

1. Open VS Code, choose **File > Open Folder**, and select `C:\Final Year Project\Capstone 2`.
2. Choose **Terminal > New Terminal**. The commands below use **PowerShell**.
3. Go to the project folder:

```powershell
Set-Location -LiteralPath 'C:\Final Year Project\Capstone 2'
```

Paths containing spaces need quotes. The `&` before a quoted Python executable tells PowerShell to run it.

## Install the dependencies

If `.venv\Scripts\python.exe` already exists, reuse it and skip environment creation. To create an environment for a fresh copy with Python 3.13 installed:

```powershell
py -3.13 -m venv .venv
```

If the `py` launcher is unavailable but Python is installed at the per-user location used for this setup, use:

```powershell
& 'C:\Users\HP VICTUS\AppData\Local\Programs\Python\Python313\python.exe' -m venv .venv
```

Install this stage's dependencies using the project's own interpreter:

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r '.\requirements.txt'
```

The pinned dependencies include collection, calendar, charting, storage locking, model training/persistence and testing. Stage 5 reuses the existing yfinance, calendar, Plotly, filelock and installed Streamlit scoped-fragment support. SHAP (pinned in `requirements.txt`) is used from Stage 6, and `google-genai` (the Gemini SDK) from Stage 8.

You do **not** need to activate `.venv`. These commands explicitly use its Python, which also avoids PowerShell activation-script restrictions.

## Select the Python interpreter in VS Code

The workspace settings already point to `.venv`. If VS Code has remembered a different interpreter, select this one manually:

1. Press **Ctrl+Shift+P**.
2. Search for **Python: Select Interpreter**.
3. Choose the interpreter in this project's `.venv`.
4. If it is not listed, choose **Enter interpreter path > Find** and select:

```text
C:\Final Year Project\Capstone 2\.venv\Scripts\python.exe
```

If the command is missing, install the **Python** extension published by **Microsoft** from VS Code's Extensions panel, then try again. This editor selection is a manual VS Code step; terminal commands here already select the correct interpreter explicitly.

## Start the webpage

From a PowerShell terminal in the project folder, run:

```powershell
& '.\.venv\Scripts\python.exe' -m streamlit run '.\app.py' --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

Keep that terminal open while using the app. Open **http://127.0.0.1:8501** in a browser. Use the exact local URL printed in the terminal if you chose a different port. The address above serves the app on this computer only.

On a narrow screen, use the sidebar button near the top-left corner to open the stock selector.

### Background setup server

A setup-started server may run in the background rather than in a VS Code terminal. Its current URL and process information are recorded in `.logs/server.json`; do not reuse a process ID from an earlier session. The completion message states whether the verified setup server is still running. Keep using that server or choose another available port rather than stopping unrelated processes.

Local runtime records are in `.logs/server.json`, `.logs/streamlit.stdout.log`, and `.logs/streamlit.stderr.log`; these files are excluded from Git.

### Stop the webpage

Click inside the terminal running Streamlit and press **Ctrl+C**. The browser tab may remain open, but it cannot update after the server stops.

### Restart after closing VS Code

1. Reopen the same project folder in VS Code.
2. Open a new PowerShell terminal.
3. Run:

```powershell
Set-Location -LiteralPath 'C:\Final Year Project\Capstone 2'
& '.\.venv\Scripts\python.exe' -m streamlit run '.\app.py' --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

4. Open the displayed local URL again. You do not need to reinstall dependencies every time.

## Add another dashboard stock

After confirming a supported Nasdaq ticker and company name with the provider, add it to **only** `DASHBOARD_STOCKS` in `config/stocks.py`. Keep the fixed `RESEARCH_STOCKS` universe unchanged. For example:

```python
DASHBOARD_STOCKS: dict[str, str] = {
    **RESEARCH_STOCKS,
    "META": "Meta Platforms",
}
```

Save the file and collect its monitoring data:

```powershell
& '.\.venv\Scripts\python.exe' -m src.collection monitoring --ticker META
```

Restart Streamlit if the choice does not appear. The dashboard list can expand without changing formal research coverage. `DEFAULT_STOCKS` remains a Stage 1 compatibility alias for this dashboard list. Free-text ticker entry remains unavailable until a suitable provider-validation flow exists.

The current coverage safeguard expects history from the first trading session of 2016. A stock listed later needs an explicitly reviewed listing-date policy before its shorter history can be accepted; otherwise it is rejected as truncated. The five initial stocks and the example above have sufficiently long histories.

## Check the setup yourself

Run these commands from the project folder:

```powershell
& '.\.venv\Scripts\python.exe' --version
& '.\.venv\Scripts\python.exe' -m pip --version
& '.\.venv\Scripts\python.exe' -m pip check
& '.\.venv\Scripts\python.exe' -m compileall -q app.py config src
& '.\.venv\Scripts\python.exe' -m pytest -q
& '.\.venv\Scripts\python.exe' -m src.verify_data
```

Stage 10 adds optional testing tools (`requirements-dev.txt`). To install them and run the Stage 10 checks:

```powershell
& '.\.venv\Scripts\python.exe' -m pip install -r '.
equirements-dev.txt'
& '.\.venv\Scripts\python.exe' -m pytest -q --cov=src --cov=config
& '.\.venv\Scripts\python.exe' -m pip_audit
& '.\.venv\Scripts\python.exe' -m src.error_analysis
& '.\.venv\Scripts\python.exe' -m src.known_answers AAPL
& '.\.venv\Scripts\python.exe' -m src.benchmark
& '.\.venv\Scripts\python.exe' -m src.verify_stage10_chat
```

- The last command sends 34 questions to Gemini, using your key.
- The benchmark refreshes six stocks from Yahoo.

`src.verify_data` reloads saved real datasets and checks manifests, hashes, report/data agreement, research date boundaries, completed monitoring sessions, and coverage. It writes `reports/stage2_data_verification.json` without downloading or changing research/monitoring data. Later sessions can make saved monitoring legitimately stale; refresh when appropriate.

Tests use clearly identified synthetic fixtures for column normalization, timezone/calendar edges, invalid OHLCV, duplicates, failed/stale/truncated responses, safe retention/publication, cache invalidation, stock selection, and filtering. Test fixtures are never shown as downloaded data. The completion message identifies which checks actually ran; successful HTTP health or application tests alone do not prove visual rendering.

Stage 3 adds focused calculation, label, partition, fold, reproducibility and future-data-leakage tests. After a Stage 3 preparation run, also check its reproducibility with:

```powershell
& '.\.venv\Scripts\python.exe' -m src.prepare_research --verify-reproducibility
```

### Verification performed for Stage 2

- All **90 offline tests passed**. Eleven warnings came from a third-party calendar API deprecation; these were not test failures or data-quality findings.
- Original and cleaned files reloaded successfully; SHA-256 checks and exact numerical cleaning replay passed for both datasets and all five stocks. No missing sessions, invalid/quarantined rows, duplicates, zero-volume records, or unusual-movement warnings were detected in the collected data.
- Application tests used the real saved monitoring data for all five stocks, checked both chart elements, full-history bounds, filtering, and displayed closing prices.
- A real AAPL refresh through the application button reported no newer session, preserved every frozen research checksum, and retained a recoverable previous monitoring version. An immediate second click was blocked by the cooldown.
- The Stage 2 server was restarted and its health endpoint and main page returned HTTP 200. Runtime URL/process information is in `.logs/server.json`.
- The latest completed session was rechecked at approximately 2026-10-29 16:23 UTC (2026-10-30 00:23 in Malaysia). The 29 October US session was still open, so 28 October remained the correct completed-session cutoff.

Browser automation was unavailable during the original Stage 2 verification. The user subsequently completed Stage 2's manual visual checks. That earlier check does not verify the Stage 2.5 redesign; the redesign's automated and browser-check results are recorded separately in its completion handover. Reports are saved under `reports/`.

Manual browser checklist:

1. Select each of the five stocks; confirm the company, ticker, latest-session cards, chart titles, and history agree.
2. Inspect the aligned adjusted-price and volume panels. Try hover, zoom, pan, and the line/candlestick control; candlesticks represent adjusted OHLC prices.
3. Try **1M**, **3M**, **6M**, **YTD**, **1Y**, **All**, and **Custom**. Check the period caption, both chart panels, and History use the same selection. Try an incomplete custom range and a weekend-only selection.
4. Confirm that changing chart dates leaves the latest stored-session summary cards unchanged. If a required previous trading session is missing, daily change should be unavailable.
5. Press **Refresh market data** only when an update is wanted, and read **Updated**, **No newer session available**, or **Refresh failed** feedback. A repeated request should explain the cooldown.
6. Narrow the window and check text, cards, controls, tabs, and charts. Open the collapsed sidebar with its top-left button, and try keyboard navigation.
7. Open **Technical indicators** for each stock. Change the Overview period and confirm the indicator dates follow it; toggle SMA5/SMA20 and inspect the feature-value table. RSI's 30/70 lines and MACD's zero line are historical references, not predictions. Short or unavailable history should produce an explanation rather than fabricated values.

## Common problems

| Problem | What to do |
| --- | --- |
| `python` or `py` is not recognised | Install the Windows 64-bit Python 3.13 installer from [python.org](https://www.python.org/downloads/windows/), including pip. Reopen VS Code so it sees the updated PATH, or use the full Python path above if it exists. Check `py -3.13 --version` before creating `.venv`. |
| `.venv\Scripts\python.exe` cannot be found | Check that you opened the correct folder. If the environment is absent, create it using the installation steps above. |
| `pip install` fails with `OSError: [Errno 2] No such file or directory` and a very long path inside `.venv` | Windows limits paths to 260 characters, and Streamlit contains some deeply nested files. Keep the project in a short folder such as `C:\Final Year Project\Capstone 2`, or ask an administrator to enable Windows long-path support, then delete `.venv` and install again. |
| A module such as Streamlit, yfinance, or Plotly is missing | Install `requirements.txt` using `.venv\Scripts\python.exe -m pip`, then use that same interpreter to run commands. |
| `Activate.ps1 cannot be loaded` | Activation is optional. Use the explicit `.venv\Scripts\python.exe` commands above; no execution-policy change is needed. |
| A quoted executable path is printed instead of running | Include the PowerShell call operator `&` before the quoted executable path. |
| `app.py` or `config` cannot be found | Run `Set-Location -LiteralPath 'C:\Final Year Project\Capstone 2'`, then start the app again. |
| Port 8501 is already in use | Leave the other process running. Change `--server.port 8501` to an available port such as `--server.port 8502`, then open `http://127.0.0.1:8502`. Try another port if needed. |
| The browser says it cannot connect, or Streamlit keeps reconnecting | Ensure the Streamlit terminal is still running, check its error messages, and use its exact printed local URL. Restart the server if it was stopped. |
| pip cannot download packages | Check your Internet connection and any organisation-managed proxy. Follow the displayed error; ask your network administrator about proxy or certificate configuration if required. Do not disable certificate checks. |

## Local Git use

The project uses local Git only. Neither Stage 4 nor Stage 5 creates a remote repository, upload, push or deployment. Run `git status` to see source changes. `.gitignore` excludes local environments and generated/private files while keeping source code, requirements and documentation trackable.

During setup, an empty repository created by the isolated setup account was preserved in `.logs/git-initialization-backup/` and reinitialized under your Windows account to resolve Git's ownership check. No global Git settings were changed. The backup is ignored.

## Research and monitoring data

| Dataset | Requested coverage | Purpose | Effect of monitoring refresh |
| --- | --- | --- | --- |
| Research | 2016-01-01 through 2025-12-31 inclusive | Frozen evidence for later reproducible model development and evaluation | Never changed |
| Monitoring | 2016-01-01 through the latest completed Nasdaq session available from the provider | Dashboard charts, filtering, and preview | A validated full-history version becomes active; the previous valid version remains recoverable |

Research stops in 2025 because that is the proposal's fixed historical study period. Monitoring extends past that cutoff so newer observations do not change research evidence. yfinance's end is exclusive: the research request uses `end=2026-01-01`, which includes the final December 2025 session.

`RESEARCH_STOCKS` is a separate read-only mapping containing the five evaluation stocks. `DASHBOARD_STOCKS` can expand independently; adding to it does not silently change the research universe.

### Actual initial collection

These are actual cleaned downloaded records, not estimated or synthetic counts:

| Ticker | Research rows | Research coverage | Monitoring rows | Monitoring coverage |
| --- | ---: | --- | ---: | --- |
| AAPL | 2,514 | 2016-01-04 to 2025-12-31 | 2,721 | 2016-01-04 to 2026-10-28 |
| MSFT | 2,514 | 2016-01-04 to 2025-12-31 | 2,721 | 2016-01-04 to 2026-10-28 |
| AMZN | 2,514 | 2016-01-04 to 2025-12-31 | 2,721 | 2016-01-04 to 2026-10-28 |
| GOOGL | 2,514 | 2016-01-04 to 2025-12-31 | 2,721 | 2016-01-04 to 2026-10-28 |
| NVDA | 2,514 | 2016-01-04 to 2025-12-31 | 2,721 | 2016-01-04 to 2026-10-28 |

The complete research snapshot is `research_20261029T131113911416Z_274351db`. Initial quality reports classified these datasets as usable with no invalid records, duplicates, or missing expected sessions. Passing the implemented checks is not a guarantee of provider correctness.

At initial collection on 2026-10-29 around 13:11 UTC, the US market had not opened and 2026-10-28 was the latest expected completed session. These dates record the initial collection; they are not hardcoded endpoints. Every later collection/refresh determines its endpoint again.

## Prepare the Stage 3 research data

Preparation reads the explicitly selected frozen snapshot, verifies its saved files and creates new derived outputs. It does not download prices or alter research/monitoring files. The default selection in `config/features.py` is:

```text
research_20261029T131113911416Z_274351db
```

Run from the project PowerShell terminal:

```powershell
& '.\.venv\Scripts\python.exe' -m src.prepare_research
```

To explicitly select that snapshot on the command line:

```powershell
& '.\.venv\Scripts\python.exe' -m src.prepare_research --snapshot-id 'research_20261029T131113911416Z_274351db'
```

Check that recomputing produces the same output without replacing the saved run:

```powershell
& '.\.venv\Scripts\python.exe' -m src.prepare_research --verify-reproducibility
```

A complete compatible existing run is integrity-checked and reused. Results are versioned under `data/research_derived/stage3_<feature_version>_<fingerprint>/`, separately from Stage 2 cleaned data. `manifest.json` records the selected snapshot, input/output SHA-256 hashes, versions and paths. Do not edit a frozen input or its checksum to resolve an integrity error; investigate it or select another intact snapshot explicitly.

The outputs include the full calculated feature and label tables, feature-eligible inference rows, eligible labelled rows, purged training/validation/test tables, three fold pairs, split/fold manifests, an excluded-row audit and a preparation report. See [Stage 3 methodology and output map](docs/stage3-methodology.md) for the exact files, formulas and conventions.

The ten inputs describe one-session return, daily range, volume change, SMA5/SMA20 distance, five-session momentum, ten-return volatility, Wilder RSI-14, MACD and Bollinger position. Calculations use adjusted OHLC and provider-returned volume, each ticker independently. Returns and ratios remain decimals in storage. Full-window calculations, population standard deviations (`ddof=0`), recursive EMAs and seeded Wilder RSI are fixed as versioned definitions.

Each uninterrupted valid segment needs at least **60 completed sessions** and ten finite features to be model-eligible. Earlier calculations remain in the full audit table. A missing expected session or invalid observation restarts indicator history; prices are never filled. Historical labels compare the next **expected** session's adjusted Close at full precision: greater is Bullish (`1`), lower is Bearish (`0`), equal is excluded. A missing next-session price is unlabelled; the final 2025 observation is never labelled with 2026 monitoring data. Feature-eligible rows without labels remain in the separate inference table.

The earliest approximately 70% of eligible unique dates are training, the next 15% validation and the rest test. The exact rule is floor for the first two counts and remainder for test. Boundaries are chosen before labels are examined; tickers sharing a date stay together. Examples whose target crosses the period boundary are excluded. Four consecutive blocks inside training create three expanding folds: block 1 → 2, blocks 1–2 → 3, then blocks 1–3 → 4. Their targets are also kept inside their assigned periods.

Only the ten columns named by `FEATURE_COLUMNS` may become numerical model inputs, subject to Stage 4's proposal-defined validation-only reduction. Ticker is the sole approved categorical model input. Target dates, next prices, labels, date/row identifiers, partition names and audit/support columns are metadata. Stage 3 itself fits no preprocessing. Final-test outcomes must not guide formulas, feature selection or split changes. A separate class-distribution reporting audit is not a tuning tool and is not exposed in the dashboard.

## Stage 4 training, saved model and predictions

Use the existing environment and selected Stage 3 artifacts. Ordinary development tunes eight Logistic Regression settings and twenty seeded Random Forest settings over the three saved folds. It then compares full/reduced feature sets on the separate validation period and locks a selection record. It does **not** open final test labels:

```powershell
Set-Location -LiteralPath 'C:\Final Year Project\Capstone 2'
& '.\.venv\Scripts\python.exe' -m src.train_models develop
```

Before final evaluation, inspect `models/<model-version>/selection_record.json` and `validation_report.json`. The separate command below reads the recorded development version and consumes the one-time test authorization. It refits only the selected pipeline on the exact saved train+validation union, preserving boundary exclusions:

```powershell
$stage4Version = (Get-Content -LiteralPath '.\models\development.json' -Raw | ConvertFrom-Json).model_version
& '.\.venv\Scripts\python.exe' -m src.train_models final-evaluate --model-version $stage4Version --confirm-final-test-once
```

`models/stage4_final_test_guard.json` prevents repeated final evaluation and further ordinary development after the test has been reserved or completed. The reservation remains after failure. **Keep this guard and the original reports.** Do not delete/reset it to rerun the experiment or improve a score. A genuine invalidating implementation bug needs an explained, separately versioned correction. On a completed checkout these commands intentionally refuse to retune or repeat the test; use saved results instead.

Load the trusted active pipeline and inspect its metadata without training or evaluating anything:

```powershell
& '.\.venv\Scripts\python.exe' -c "from src.prediction import load_active_model; pipeline, metadata, revision = load_active_model(); print(metadata['model_version']); print(metadata['selected_features'])"
```

The loader checks the project-generated artifact's pointer, paths, hashes, feature definitions and class mapping before loading joblib. Load only trusted project artifacts. Model predictions explicitly map `P(Bullish) >= 0.50` to Bullish (`1`), including equality; lower values map to Bearish (`0`). The threshold is never tuned.

Start or reuse the dashboard at **http://127.0.0.1:8501**:

```powershell
& '.\.venv\Scripts\python.exe' -m streamlit run '.\app.py' --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

Prediction uses the active cleaned monitoring generation and full stored past history, then validates the latest row. At least 60 consecutive valid completed sessions and all ten finite Stage 3 features are required even if a reduced model was selected. No older valid row is substituted for a failed latest row. Target dates follow the exchange calendar, including weekends, holidays and early closes. A completed target remains clearly historical/outdated until suitable newer data is available.

Model and prediction caches include model content/version and monitoring data/revision. Successful market-data refresh may regenerate inference but never retrains the model. The saved final metrics are never recomputed when the page loads. See [Stage 4 methodology](docs/stage4-methodology.md) for search spaces, leakage controls, baseline definitions, artifact contents and manual checks, and [Stage 4 results](docs/stage4-results.md) for actual outcomes and server status.

## Stage 5 intraday monitoring

The **Intraday** tab uses a third data purpose: recent market observations stored only under `data/intraday/`. Frozen research remains in `data/raw/`, `data/processed/` and `data/research_derived/`; the daily model continues to read completed daily monitoring from `data/monitoring/`. **Intraday updates do not update the daily prediction model's inputs.** They do not change the prediction's input date, target date, probability, selected features or model version.

1. Select a stock in the sidebar and open **Intraday**. The saved daily prediction panel remains above all tabs.
2. Use **Refresh intraday** for a bounded request for that stock. Opening the tab with auto-refresh off reads the shared cache only.
3. Choose **Latest session** or **Last five available sessions**, **Line** or **Candlestick**, and the display timezone: New York, Kuala Lumpur or UTC.
4. Enable **Auto-refresh intraday** only when periodic monitoring is wanted. It starts **OFF**. Eligible checks occur every 120 seconds for the selected stock, not all five stocks.
5. Turn the toggle off or press **Pause intraday auto-refresh** to stop future polling. Leaving Intraday unregisters its active fragment; queued callbacks also check the active view and ticker. A bounded provider request already in progress may finish, but a response from a previous stock is not displayed for the new selection.

The default/reset volume view includes zero and all valid observations, including small bars. Zoom and pan remain interactive. Double-click or use **Reset axes** after zooming. Periodic refresh preserves zoom within the same selected sessions; changing the selected sessions, stock, chart type or display timezone resets it. This correction also clears a range retained by the earlier chart version.

The page distinguishes three intervals:

| Concept | Stage 5 meaning |
| --- | --- |
| Bar interval | Five minutes represented by each candle; timestamp identifies the beginning. |
| Refresh interval | At least 120 seconds per ticker, with a 15-second shared gap between logical request starts and cache reuse. |
| Feed delay | **Delay not verified**. Polling frequency and recent timestamps do not establish real-time availability. |

The latest value is the provider's five-minute **bar close**, not a current executable quote. The view identifies regular-session open/closed status, session date, bar beginning/end, last successful retrieval, selected display timezone, provider, interval, request outcome and next eligible refresh. A snapshot retrieved before its bar ends stays **Provisional as retrieved** until a newer response updates it; passing time alone does not supply the missing final observations. Intraday OHLC has automatic adjustment disabled and is not directly comparable with adjusted daily Close. Any previous-session comparison requires a same-basis, correctly dated prior final regular-session bar; it is not presented as an official auction quote.

Only regular Nasdaq sessions are included. Calendar handling accounts for New York daylight saving, weekends, holidays and early closes. When closed, the most recent available regular session is historical rather than stale solely because trading has stopped. Each ticker has a maximum of two closed-session logical requests, including failures, for an initial/final check. The final check waits for the configured ten-minute post-close grace. A successful final check, or an exhausted closed-session budget, suppresses further requests until the next regular open.

Each request uses at most two bounded history attempts with 15-second per-response timeouts and a two-second generic retry delay. Identified rate limits stop immediate retries and impose at least 600 seconds of shared backoff; ordinary failures back off from 120 seconds up to 600. These are application safeguards, not a documented Yahoo quota, service-level agreement or total wall-clock deadline. During an open session, observations older than the configured 900-second policy show an age warning separately from the unknown feed delay.

The shared cache retains at most five available regular sessions in one current and one previous atomic JSON envelope per stock, with consistent bars/metadata, payload hashes and configuration checks. Revisions update the existing ticker/timestamp; missing bars and prices are never invented. Cache expiry controls request eligibility rather than deleting good observations. Failed requests retain the last valid data and show its observation/retrieval time and failure state. No automatic fallback provider is used.

The chosen source is Yahoo Finance through yfinance's public history integration. No user API key, external account or paid subscription setup is needed for this local adapter. Upstream access can still be refused. The official project describes research/educational and personal-use scope; successful local access does not clear public redistribution rights. See the [official yfinance usage notice](https://ranaroussi.github.io/yfinance/), [intraday API restrictions](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html), and [Yahoo exchange/delay reference](https://help.yahoo.com/kb/SLN2310.html). Review current provider, exchange and data-use permissions before any public deployment. Never paste API keys into chat or place them in source, logs or browser output if a future provider requires secure local credentials.

Real access was verified for all five configured stocks and two eligible AAPL request cycles during an open regular session on 30 October New York time (31 October in Malaysia). Results, test counts, protected-input checks, running-server status and incomplete visual checks are recorded in [Stage 5 results](docs/stage5-results.md). That report is the authority for completion; the earlier successful connection does not guarantee future provider availability.

The October provider reports are historical evidence, not current quotes. On the 9 November resume, the old protected-file baseline has later AAPL and MSFT daily-pointer/state revisions; the newer valid daily generations are retained and documented, while model/research integrity is checked separately against a current snapshot. Do not restore an old daily pointer merely to make an earlier checksum comparison pass.

## Collection commands

Run from the project PowerShell terminal. New downloads need Yahoo Finance network access. Commands report success/failure per ticker and never invent substitute prices.

Reuse a complete compatible research snapshot after manifest, checksum, and reload checks:

```powershell
& '.\.venv\Scripts\python.exe' -m src.collection research
```

Reuse contacts no provider and changes no snapshot files. If no snapshots exist, the command collects the first one. If snapshots exist but none is intact and compatible, it stops instead of silently replacing or combining them. Explicitly create another frozen snapshot with:

```powershell
& '.\.venv\Scripts\python.exe' -m src.collection research --new-snapshot
```

This creates new timestamped raw/processed folders and a manifest; existing snapshots remain untouched. A partial/failed snapshot remains recorded and is not described as complete.

Collect monitoring history for every configured dashboard stock:

```powershell
& '.\.venv\Scripts\python.exe' -m src.collection monitoring
```

Collect or refresh one configured stock:

```powershell
& '.\.venv\Scripts\python.exe' -m src.collection monitoring --ticker AAPL
```

The dedicated selected-stock refresh command is:

```powershell
& '.\.venv\Scripts\python.exe' -m src.collection refresh AAPL
```

Monitoring commands use the same safeguards as the button. Stocks are collected sequentially. Each provider attempt has a 30-second timeout per HTTP response, with at most three attempts and one-/two-second backoffs. yfinance can make several HTTP calls in an attempt; this is not a 30-second deadline for the whole operation.

## Using StockInsight

### Select a stock and read its latest session

Use the sidebar's **Stock** selector. Each configured choice displays its ticker and company name, and the selector can filter those existing choices as you type. It is not an unrestricted ticker-search service. Dashboard choices continue to come from `DASHBOARD_STOCKS`, independently of the fixed research universe.

The header makes the selected company, ticker, and freshness obvious. It distinguishes the latest saved completed session from the session expected by the Nasdaq calendar, and shows the last successful retrieval with its **UTC** timezone. Important missing-data, freshness, or blocking-error messages remain visible near the main results.

The summary cards always describe the **latest stored completed session in the full saved monitoring dataset**:

- Adjusted closing price in USD.
- Change in USD and percent from the immediately preceding expected Nasdaq session.
- Provider-reported session volume in shares.
- Latest available exchange trading date.

Changing the historical chart period does not change those cards into historical-period statistics. Daily change is unavailable when the previous expected session is missing, its price cannot be used safely, or the calendar cannot confirm the comparison. The page does not silently turn a multi-day change into a one-day change. Signs and text accompany movement colours.

### Explore price and volume

The **Overview** chart gives adjusted prices the main visual space, with a directly aligned daily-volume panel. Both panels use the same selected observations, and their dates remain associated during chart interaction. Prices are in USD; volume uses readable share units such as thousands or millions. Hover details include the selected ticker, exchange date, and the relevant values. The summary cards also expose important values without requiring hover.

Choose **Line** for adjusted closing prices or **Candlestick** for adjusted Open, High, Low, and Close. Neither view shows live or intraday quotes. The dark theme applies to the chart background, grid, text, and hover labels, while standard Plotly zoom and pan remain available.

The quick periods are anchored to the **latest available date in the selected stock's saved data**, rather than the computer's current date:

| Control | Inclusive date window before clipping to available history |
| --- | --- |
| **1M** | One calendar month before the latest saved date through that date. |
| **3M** | Three calendar months before the latest saved date through that date. |
| **6M** | Six calendar months before the latest saved date through that date. |
| **YTD** | January 1 of the latest saved date's year through that saved date. |
| **1Y** | One calendar year before the latest saved date through that date; this is the default. |
| **All** | The complete available saved history. |
| **Custom** | A start and end date chosen within available coverage. |

Month/year subtraction follows calendar dates, including shorter months and leap years; these controls do not mean a fixed number of trading sessions. All start dates are clipped to available history. Both endpoints are inclusive, and only saved trading observations inside the window are shown.

**Custom** begins from the current valid chart range. Choose both dates. An incomplete, invalid, or empty selection produces an explanation instead of invented values. Stock/version-specific date state keeps switches safe when coverage differs. The price panel, volume panel, and historical table use the same filter.

### Inspect technical indicators

Open **Technical indicators** after choosing a stock. It uses that stock's saved **monitoring** data and the same date selection as Overview. Change **Chart period** in Overview to synchronise both views. Indicators are calculated from the full stored past history first, so shortening the chart does not restart the averages or RSI.

Toggle **Show SMA5** and **Show SMA20** to compare adjusted Close with its recent averages. RSI-14 has reference lines at 30 and 70; MACD is the EMA12 minus EMA26 line with a zero reference. These are descriptions of historical values, not Buy/Sell instructions or model predictions. Short or interrupted history leaves unavailable values blank and displays an explanation.

Expand **Inspect the ten feature values** and enable its table to see the newest 20 sessions inside the selected period. Percentages are display-only conversions; RSI uses points, MACD USD and Bollinger position an unclipped ratio. The feature cache is tied to the stock, active monitoring generation and feature version. A successful refresh cannot silently mix the old generation's indicators with new prices. This view creates no labels, research partitions or downloads.

### Find history, quality details, and project information

- **History** keeps the cleaned OHLCV preview accessible, with dates shown as exchange dates and clearly labelled adjusted USD prices and reported share volume. The preview shows the latest 100 selected rows, newest first. Formatting affects display only; saved numerical precision is unchanged.
- **Data quality** contains validation findings and expandable collection metadata. Important warnings still appear near the main results.
- **About** contains the full academic title, project purpose, current capabilities, decision-support notice, and scope limits. Future capabilities are not presented as working controls.

There are no market-data export/download controls in this redesign. Provider-use permissions must be reviewed before intentionally adding redistribution features.

### Refresh only when needed

**Refresh market data** downloads the selected stock's full adjusted history again. Corporate actions can revise old adjusted prices, so the collector does not blindly append recent rows. A successful download may add no new observation; the outcome explicitly says when no newer market session was available.

The daily refresh control displays a loading state and an explicit result: **Updated**, **No newer session available**, or **Refresh failed**. Cooldown and already-running outcomes explain why no extra request was sent. Completed daily history still has no automatic polling. Stage 5's **Refresh intraday** and optional active-view timer use their separate recent-bar path.

A persistent **300-second (five-minute) cooldown** starts at each monitoring attempt, including failures. Per-stock file locks prevent overlapping updates. A shared provider-download lock prevents simultaneous request sequences in this checkout. Repeated cooldown clicks create no extra provider requests.

The response is preserved, validated, and staged. Empty responses, blocking validation failures, older endpoints, unexpectedly truncated history, or loss of previously valid dates prevent replacement. Failed refreshes retain previous active data and show the error. Successful updates atomically replace one active pointer, keeping data and metadata on the same version and preserving the previous valid version. The selected stock's cached data changes with that pointer. **Monitoring refresh never changes research snapshots.**

The ongoing plan is recorded in [docs/development-roadmap.md](docs/development-roadmap.md). Stage 3 supplies fixed research preparation and monitoring indicators; Stage 4 adds the evaluated daily model and dashboard integration. Stage 5's periodic intraday monitoring stays separate from both frozen research and completed-daily model inputs.

### Stage 2.5 verification

All **144 tests passed**. Sixteen warnings were upstream calendar API deprecations, not failed tests. Read-only application checks used all five real saved datasets and verified the summary values, every quick period, candlestick/volume views, and single-session custom filtering. Summary cards stayed tied to the latest stored session when chart dates changed.

The protected collection/validation/storage code, requirements, configuration, and saved market files matched their pre-redesign SHA-256 hashes. No market-data downloads or replacements were needed. Compilation, dependency compatibility, and saved-data checksum/cleaning replay also passed. The reusable palette's text-to-panel contrast was checked programmatically; full visual accessibility review still requires a browser.

Results are in `reports/stage25_tests.xml`, `reports/stage25_data_verification.json`, and `reports/stage25_application_verification.json`. Browser access was unavailable at that delivery, so its report did **not** claim visual verification. The current completion handover records any later browser checks. Use the manual checklist above to inspect desktop/narrow layouts, hover/zoom, view switching, indicators and refresh feedback.

## Adjusted prices, volume, and completed sessions

- Requests explicitly set `interval='1d'`, `auto_adjust=True`, `back_adjust=False`, `repair=False`, `rounding=False`, `actions=False`, `keepna=True`, `prepost=False`, `ignore_tz=False`, and `threads=False`.
- OHLC are automatically adjusted USD prices returned by yfinance using provider corporate-action information. The project does not adjust them again.
- Volume is preserved as Yahoo/yfinance returns it: provider-reported daily share volume, not USD turnover. The provider's historical split conventions can affect it; this application applies no separate volume adjustment.
- The Nasdaq calendar uses **America/New_York**, holidays, daylight saving, and actual early closes. A session is eligible only after its scheduled close.
- The expected completed session and provider's latest valid supplied session are distinct. Provider delay is reported while retaining available history. Unfinished current daily bars are excluded.
- Calendar failure stops collection safely. A weekday-only fallback is never used. The dashboard can show saved history while explaining that current freshness is unverified.

Retrieval timestamps use UTC. Observations retain their exchange trading date: aware instants convert to New York before date extraction, while naive daily labels retain their date. Observation dates are not shifted to Kuala Lumpur calendar dates.

See [docs/stage2-methodology.md](docs/stage2-methodology.md) for proposal alignment, validation, coverage thresholds, atomic publication, and limitations.

## Saved files and recovery

| Location | Contents |
| --- | --- |
| `data/raw/<snapshot_id>/` | Original `<ticker>.parquet` research responses and `manifest.json` |
| `data/processed/<snapshot_id>/` | Cleaned `<ticker>.parquet`, `<ticker>.quality.json`, and `<ticker>.quarantine.parquet` |
| `data/research_derived/stage3_<feature_version>_<fingerprint>/` | Stage 3 full features/labels, inference rows, labelled rows, partitions, folds, audit, definitions, reports and checksummed manifest |
| `data/monitoring/<ticker>/versions/<version_id>/` | `raw.parquet`, `clean.parquet`, `quarantine.parquet`, `quality.json`, `metadata.json` |
| `data/monitoring/<ticker>/active.json` | Atomic current pointer, metadata checksum, and recoverable previous pointer |
| `data/monitoring/<ticker>/attempts/<attempt_id>/` | Failure metadata and original returned raw/quality data when available |
| `data/monitoring/<ticker>/refresh-state.json` | Persistent attempt/cooldown state |
| `data/intraday/<ticker>/current.json` | Atomic recent intraday bars/metadata envelope with payload hash and request-configuration fingerprint |
| `data/intraday/<ticker>/previous.json` | One compatible previous intraday cache envelope for recovery |
| `data/intraday/<ticker>/state.json` | Intraday attempt, failure-backoff and bounded closed-session state |
| `data/intraday/provider-state.json` | Shared intraday request spacing and rate-limit backoff state |
| `models/stage4_daily-v1_<fingerprint>/` | Pipeline, metadata, locked selection, tuning/validation/final reports, refit row identities and checksums |
| `models/active.json` | Evaluated active model pointer and artifact manifest checksum |
| `models/stage4_final_test_guard.json` | Durable one-time final-test reservation/completion guard |
| `reports/stage4_input_audit.json` | Verified selected input identities, checksums, boundaries and protected-data hashes |
| `reports/stage5_protected_inputs_before.json` | Pre-implementation SHA-256 protection record for 164 research, derived, daily monitoring and model files |
| `reports/stage5_real_provider_verification.json` | Bounded actual five-stock intraday availability and two-cycle request evidence |
| `reports/stage2_data_verification.json` | Read-only saved-data verification results |
| `reports/stage2_application_verification.json` | Checks using real saved stocks and the actual selected-stock refresh |
| `reports/stage2_tests.xml` | Results from the synthetic offline test suite |

Raw Parquet uses pandas/pyarrow metadata to preserve returned values, indexes, timezones, and normal yfinance MultiIndex columns. If malformed labels require positional names for serialization, original label representations and the reason are recorded. Values are never manually adjusted or rounded during serialization. Manifests record purpose, requests, settings, timestamps/timezone, versions, coverage/counts, statuses, warnings, paths, and SHA-256 hashes.

Completed monitoring generations are immutable. `load_previous_monitoring` can read and verify the previous valid version for investigation; no destructive cleanup or automatic rollback is performed. Failed network calls with no returned DataFrame cannot create a raw market file. Research is protected by collection policy and integrity checks, not against every possible manual filesystem edit.

The yfinance timezone/cookie cache in `.logs/yfinance/` may contain its own SQLite files. This is third-party tooling, not an application market-data or prediction database.

## Download and data troubleshooting

| Problem | What to do |
| --- | --- |
| No monitoring dataset for the selection | Collect monitoring data or use its refresh button. Research or another stock is never substituted. |
| Empty response, HTTP 429/rate limit, cookie/authentication error, or timeout | Keep previous data, wait for cooldown/provider restrictions to clear, and try later. Check connection and failed-attempt metadata; avoid repeated clicks. |
| Provider ends before expected | The completed bar may not yet be published. Read the displayed dates, retain available data, and retry later. |
| Calendar check fails | Inspect the error/calendar package. Do not bypass the check with weekday assumptions. |
| Cooldown or update in progress | Wait for the reported interval or current update. Failed attempts count too. |
| Older/truncated refresh rejected | Prior valid data remains active. Inspect failed-attempt reports before retrying. |
| Research incomplete, incompatible, or checksum mismatch | Preserve it for investigation. Reuse an intact compatible snapshot if available or explicitly use `research --new-snapshot`. Do not edit frozen files to make hashes match. |
| Stage 3 preparation reports an input/output checksum mismatch | Preserve the affected run. Check the explicitly selected snapshot and its manifest; do not overwrite outputs or manually change hashes. A different intact snapshot requires explicit selection. |
| Technical indicators show unavailable values | Check warm-up, missing sessions and zero-denominator reasons. An initial or restarted segment needs sufficient history; unavailable prices/features are never filled. |
| Prediction unavailable | Read the displayed reason. Check the saved model, supported stock, latest row, completed-session status, sufficient consecutive history and active-data quality. Imputation does not conceal invalid inference inputs. |
| Historical / outdated prediction | Read the actual input and target dates. Refresh when appropriate; the target has already completed and is not the next upcoming forecast. |
| Training/final-evaluate command refuses after evaluation | Read the saved reports. Preserve the final-test guard; ordinary operation must not retune the evaluated experiment or repeat its test. |
| Intraday data unavailable | Open Intraday, read the reason, then use its separate refresh control if eligible. No synthetic or daily-data fallback is substituted. |
| Intraday request fails or is rate-limited | Keep the displayed last valid cache and its timestamps. Respect the next eligible time/backoff instead of repeated clicking. |
| Intraday auto-refresh appears paused | It starts off, stops outside the active Intraday view, and can be paused explicitly. Closed-session or provider policy can suppress requests even with the toggle enabled. |
| Intraday data is provisional or has gaps | Read retrieval/bar dates and coverage notes. Prices are not filled; provider revisions and absent observations are possible. A cached snapshot taken before interval end stays labelled as retrieved. |

## Proposal, references, and provider permissions

The proposal's data methodology was read, especially PDF pages 37–42, section 3.2 and Tables 3.4/3.5. Stage 2 follows its Yahoo/yfinance source, fixed study period, separate newer monitoring data, adjusted OHLC, reported volume and cleaning audit. Stage 2 cleaned files retain their original valid coverage. Stage 3 follows PDF pages 43–49 and Tables 3.6–3.8 for features, labels, chronological periods and training folds, applying eligibility/label exclusions only to new derived outputs. [Stage 3 methodology](docs/stage3-methodology.md) records fixed numerical conventions. [Stage 4 methodology](docs/stage4-methodology.md) follows PDF pages 41–42, 47–52 for training-fitted preprocessing, simple redundancy checks, bounded tuning, validation selection and one final test.

Primary references checked:

- [yfinance download API](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html) and [project usage notice](https://github.com/ranaroussi/yfinance).
- [pandas_market_calendars API](https://pandas-market-calendars.readthedocs.io/en/latest/pandas_market_calendars.html) and [calendar/early-close examples](https://pandas-market-calendars.readthedocs.io/en/latest/usage.html).
- [Streamlit caching](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.cache_data), [date input](https://docs.streamlit.io/develop/api-reference/widgets/st.date_input), and [Plotly charts](https://docs.streamlit.io/develop/api-reference/charts/st.plotly_chart).

Yahoo Finance access through yfinance is unofficial. **Check current provider usage, licensing, redistribution, and public-display permissions before public deployment.** Successful local access does not grant permission to publish a service. This stage creates no remote repository and publishes nothing.
