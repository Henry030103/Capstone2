# Stage 9 Part B — Bursa Malaysia

Part B adds **Malaysia (Bursa Malaysia)** as a second market. Every function available for US stocks also works for Bursa stocks:

- daily monitoring with validation;
- price, volume and technical-indicator charts;
- the risk outlook and the next-day direction forecast, with SHAP explanations;
- intraday five-minute bars;
- the data-quality report;
- the watchlist;
- the AI assistant.

Prices are shown in ringgit (RM), and dates and times use Bursa's own calendar and Malaysia time.

## What the user sees

- **Market selector**:
  - *United States · USD*;
  - *Malaysia (Bursa) · MYR*.
- **Show filter (Malaysia)**:
  - *Top 100 (largest)*, the default, lists the 100 largest Bursa companies by market value;
  - *All Bursa stocks* lists all 1,057.
- **Search box.** Type a short name (MAYBANK), a stock code (1155) or a company name (Malayan Banking). Options read like `MAYBANK · 1155 — Malayan Banking Berhad · Bursa Malaysia · Applied model`.
- **Switching market** brings back the stock you last viewed in that market.
- **Stock page.** The header reads `MARKET DESK / MALAYSIA · BURSA MALAYSIA`. Prices and charts are in RM, and market status follows Bursa hours. That includes the lunch break: "Lunch break · reopens 2:30 pm Kuala Lumpur time".
- **Intraday.**
  - Bursa trading hours (9:00 am–12:30 pm and 2:30–5:00 pm Malaysia time) are respected.
  - Lunch-break intervals are not counted as missing data.
  - A lunch-break notice is shown.
  - Malaysia time is the default display time zone.
- **Watchlist.** US and Bursa stocks can be mixed, and each price is shown in its own currency ($ or RM). Opening a Bursa row switches the sidebar to Malaysia.
- **Assistant.** The facts it receives include the market, currency, Bursa code and size rank. It also gets the Bursa test evidence for the stock it is discussing.

## Data sources

| Need | Source | Notes |
| --- | --- | --- |
| List of Bursa stocks | Yahoo Finance equity screener, exchange `KLS`, ranked by market value (about 5 requests a day) | Bursa Malaysia's own website refuses automated access (HTTP 403), so it is not used. ETFs (`…EA`), preference shares (`…PA/PC`) and rights (`…R1`) are removed. Ordinary shares, LEAP Market shares (`03…`) and stapled securities (`…SS`) are kept. A committed snapshot (`reference/bursa_stocks.csv`) is the fallback. |
| Daily and intraday prices | Yahoo Finance via yfinance, symbols `<code>.KL` | This is the same unofficial provider used for US stocks. |
| Trading calendar | `XKLS` from `exchange_calendars` (through `pandas_market_calendars`), with verified corrections | See the next section. |

## Trading calendar corrections

On 19 November 2026 the `XKLS` calendar was compared with Yahoo's daily records for five large, liquid Bursa stocks: Maybank, Public Bank, CIMB, Tenaga and Axiata. All five stocks agreed exactly on every difference found:

- **11 dates the library lists as trading days had no trading at all.** These were special public holidays and some moving religious holidays. They are added as holidays. The 2026 dates (20 March, Hari Raya Aidilfitri, and 2 June, the Agong's birthday) are also confirmed by Bursa closure announcements.
- **1 date the library lists as a holiday had normal trading.** On 27 March 2024 the library placed Nuzul Al-Quran a day early. This date is added as a trading day.
- **Yahoo also returns zero-volume rows on some real holidays (2016–2019).** The calendar is right on those days, and validation excludes these rows as non-session dates.

The corrections are in `config/bursa_calendar.py`, with their reasons. Holidays from 2027 onwards come from the library alone. They should be reviewed when Bursa publishes its 2027 trading calendar.

## How the frozen research code is protected

The Stage 3 research manifest records SHA-256 fingerprints of `market_calendar.py`, `validation.py`, `features.py`, `labels.py`, `storage.py` and three other files. The saved model's provenance checks (`train_models.verify_selected_inputs`) refuse to run if any of them changes. Part B therefore **does not edit any of these files**:

- `src/markets.py` adds market definitions (currency, time zone, city, lunch break) and market-aware calendar functions. US calls are passed to the frozen US calendar unchanged.
- `src/market_data.py` holds the validation, feature and label rules. For US stocks it calls the frozen functions directly. For Bursa stocks it applies the same rules with the Bursa calendar passed in, and reuses every frozen helper.
- **Tests prove the copies are faithful.** Given the US calendar, the copies give identical results to the frozen functions: clean data, quarantine, the full report, all feature columns and the labels (`tests/test_market_data.py`). Another test checks that the frozen files still match the fingerprints recorded in the manifest.
- **Bursa tickers are stored as `MY.<code>`** (for example `MY.1155`), because the frozen storage rules require tickers to start with a letter. The Yahoo symbol (`1155.KL`) is used only when contacting the provider.

## Why the frozen code cannot simply be reused for Bursa

There are two concrete reasons:

1. **Dates.** Yahoo labels a Bursa daily bar as midnight Malaysia time (+08:00). The frozen validation converts such timestamps to New York time, which would move every Bursa bar to the previous day. Bursa timestamps are converted to Malaysia dates first.
2. **Calendar.** With the US calendar, Bursa trading on a US holiday would be rejected, and every Malaysian holiday would look like a missing session. In the frozen feature rules, a missing session restarts every indicator, so most forecasts would become unavailable.

## Bursa test design (fixed before running)

The design is in `config/bursa_evaluation.py`. It was committed to Git (commit `6280004`) **before** the test was run. Nothing is retrained or re-tuned for Malaysia.

- **Signals tested unchanged:**
  - the saved Stage 4 direction model;
  - the risk outlook, with its US-calibrated cut-offs (1.75% and 3.5%).
- **Groups:**
  - **random_50**, the first 50 stocks from the Bursa list shuffled with seed 42 that have at least 100 usable 2026 rows;
  - **top_100**, the 100 largest stocks by market value.
- **Periods (as in the US tests):**
  - direction is tested on input dates from 2 January 2026;
  - the risk outlook's main test runs from July 2024 to December 2025, and January 2026 onwards is a confirmation.
- **Rules:**
  - direction reliability stays "Low", as for US stocks;
  - if the model does not beat the "same direction as yesterday" baseline, the panel says so;
  - risk reliability uses the US rule:
    - Good: correlation ≥ 0.60 and level accuracy ≥ 0.55;
    - Moderate: correlation ≥ 0.40 and level accuracy ≥ 0.45;
    - otherwise Low.
- **Evidence shown on a stock page:**
  - stocks in the Top 100 show the top_100 result;
  - all other Bursa stocks show the random_50 result.

Run it with `python -m src.bursa_evaluation`. Results are written to `reports/bursa_<timestamp>/report.json` and summarised in [Bursa results](stage9-partb-results.md).
