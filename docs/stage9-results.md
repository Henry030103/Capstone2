# Stage 9 results — Part A (all US stocks) implemented and verified locally

## Software checks (18 November 2026)

- **New tests: 32**
  - 9 for the directory (`tests/test_universe.py`): filtering, names, ADRs, class shares, exchanges, incomplete downloads, offline snapshot, daily refresh and fallback, corrupt copies, selector helpers.
  - 12 for on-demand data (`tests/test_on_demand.py`): first download, unlisted refusal, newer-listing coverage, the strict rule for evaluated stocks, session and daily limits, busy provider without cooldown, view tracking, tidy-up (versions, unused stocks, protected stocks, disk cap, busy lock, daily schedule, dry run).
  - 9 for the interface (`tests/test_dashboard_stage9.py`): market, exchange and stock list, exchange filter, badges, first-view download, failure and limit messages, watchlist toggle and overview, unknown symbols in the address, row opening, market status.
  - 2 for the assistant.
- **Existing tests updated for intended changes:**
  - the stock box is found by name (the Market box now comes first);
  - company names come from the directory ("Apple Inc.");
  - META is no longer an example of an unsupported intraday stock (ZZZZQ is used);
  - the missing-data page now also shows the watchlist button.
- **Full suite: 544 passed.**
- **A Windows bug was found and fixed by these tests:** removing a stock while holding its lock left a half-deleted folder.

## Real checks

- **Directory:** 5,878 stocks from the official files (Nasdaq 3,434, NYSE 2,154, NYSE American 267, other 23). An initial filter also dropped ordinary ADRs such as Alibaba; this was corrected.
- **First-view downloads (Yahoo):**

| Stock | Case | Result |
| --- | --- | --- |
| TSLA | Nasdaq, opened in the browser | 2,735 sessions, up to date, "Monitoring only", clear no-prediction message |
| JPM | NYSE | 2,735 sessions, quality "usable" |
| BRK.B | Class share (Yahoo `BRK-B`) | 2,735 sessions, "usable" |
| FIGR | Listed in September 2025 | Coverage starts 2025-09-11, 299 sessions, "usable", no false missing-session warnings |

- **Browser** (preview at 1600 × 950 and 400 × 820):
  - Searching "tesla" put TSLA first.
  - Opening TSLA downloaded and displayed it.
  - ☆ Add to watchlist saved `?watch=…,TSLA`.
  - The Watchlist page showed six stocks, with predictions for the evaluated five and "Monitoring only" for TSLA. Clicking a row opened NVDA.
  - Phone width had no sideways scrolling.
  - Fix: Windows cannot draw flag emojis, so the Market label is text only.
- **Assistant (Gemini):**
  - For TSLA it explained monitoring-only status with real values (close $380.11, RSI 49.6) and the near-chance model results.
  - Asked "What about Netflix?", it said that stock's data was not in front of it and to select it first.
- **Performance:** cold first load about 15.5 s, repeat runs about 0.2 s. Assistant fact-building after the first question on a stock: 8.8 s → 0.07 s.

## Remaining

- Your own browser check of the new sidebar, a few searches and the watchlist.
- Very small or rarely traded stocks can have messy provider data. Quality checks label these, but they are a known limitation.
- The first view of each new stock still costs one download plus the feature calculation (about 5–15 s).
- Before any public deployment, check the data-use permissions for Yahoo Finance (unofficial) and the Nasdaq Trader files.
- Part B (Bursa Malaysia) is planned.

## Option B verification (18 Nov 2026)

- **Real forecasts and explanations** (SHAP reconstruction error ≤ 1.4e-17):

| Stock | Scope | Forecast | Notes |
| --- | --- | --- | --- |
| TSLA | applied | Bearish 51.3% | inputs within range (max 2.4 SD) |
| SNDK | applied | Bullish 92.5% | MACD 74.5 SD outside the training range, so the warning is shown |
| AAPL | evaluated | Bearish 51.9% | unchanged |

- **Browser (SNDK):**
  - "Applied model · next-session forecast" badge;
  - the evidence line;
  - the yellow out-of-range warning;
  - the note that Signal history covers the five evaluated stocks only.
- **Assistant (SNDK):** asked "Is 92.5% a strong signal?", it answered no. It explained the applied-model scope, the 52.1% test result and the exaggerated extrapolation, and quoted MACD −$168, which was verified against the data.
- **Tests: 550 passed.** Updates and additions:
  - unlisted stocks are refused;
  - prediction scope and the input-range check, including that the check never blocks a forecast;
  - applied-stock panel and watchlist forecasts;
  - assistant scope and evidence facts and rules;
  - evidence figures checked against the saved reports.
- **Found and fixed during testing:**
  - the range check could have blocked a forecast if the model had no preprocessing step (it now fails safe);
  - the About section still described SHAP, history and the assistant as future work.
