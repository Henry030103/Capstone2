# Stage 9 methodology — wider stock coverage and usability (Part A: all US stocks)

Stage 9 Part A makes every listed US company stock searchable and viewable. Predictions remain limited to the five evaluated research stocks (AAPL, MSFT, AMZN, GOOGL, NVDA). Every other stock is labelled **monitoring only** everywhere.

The model, its final-test guard, the frozen research data and the Stage 3 feature formulas are unchanged. Part B (Bursa Malaysia) is planned separately.

## Stock directory (`src/universe.py`)

- **Source.** The official Nasdaq Trader symbol directory: `nasdaqlisted.txt` (Nasdaq) and `otherlisted.txt` (NYSE, NYSE American, NYSE Arca, Cboe and others). These are public daily files; the request uses a generic user agent.
- **Kept:** operating-company shares, including foreign companies' ordinary ADRs (for example Alibaba and Shell) and listed closed-end funds.
- **Removed:**
  - test issues, ETFs and NextShares;
  - warrants, rights and units;
  - preferred shares and their depositary shares (caught by "preferred" or "%");
  - notes, debentures and similar debt;
  - malformed symbols.
- **Fields:** each row stores the internal ticker (the Yahoo form, so `BRK.B` becomes `BRK-B`), the exchange symbol for display, a cleaned company name ("Alphabet Inc. (Class A)") and the exchange group: Nasdaq, NYSE, NYSE American or Other US exchanges.
- **Result on 18 Nov 2026:** 5,878 stocks — Nasdaq 3,434, NYSE 2,154, NYSE American 267, other 23.
- **Refresh and fallbacks:**
  - The directory refreshes at most once a day into `data/universe/`.
  - A download with fewer than 3,000 stocks, or missing any evaluated stock, is rejected as incomplete.
  - If a refresh fails, the last saved copy is used.
  - A snapshot, `reference/us_stocks.csv`, is committed to Git, so the dashboard works on a first run or offline.
  - Tests always use the snapshot and never the network.

## Selecting a stock

The sidebar provides:

- a **View** switch: Stock or Watchlist;
- **Market:** United States · USD, with a live status such as "Open · closes 4:00 pm New York time", from the exchange calendar (early closes included);
- an **Exchange** filter: All US exchanges, Nasdaq, NYSE, NYSE American or Other US exchanges;
- **Stock:** one combined "search or choose" box. Type a symbol or a company name, or scroll the full list. The five evaluated stocks are listed first, marked "⭐ Prediction available"; all others say "Monitoring only".

A stock page header shows the company name and symbol, the exchange, a badge ("⭐ Prediction available" or "Monitoring only") and a ☆/★ watchlist button.

## On-demand data (`src/on_demand.py`, `src/collection.py`)

**First view.** A listed stock that has never been opened is downloaded the first time it is opened. It goes through the unchanged collection pipeline: the same validation, quarantine, locks, five-minute cooldown, failure audit and atomic publication. Later updates use **Refresh market data**, as for every other stock. Ordinary page interactions never re-download saved data.

**Coverage.**
- The five evaluated stocks still require history from 2016-01-01; a late start is rejected as truncated.
- Any other stock that listed after 2016 starts at its first returned exchange session (`coverage_start`, `listed_after_coverage_start` in the metadata), so pre-listing dates are not reported as missing.
- Short histories (under 60 sessions) display normally; indicators and the assistant explain which values are not yet available.

**Guardrails.**
- Only symbols in the directory can be downloaded; free text never reaches the provider.
- At most 15 first-time downloads per browser session per hour, and 300 per day for the whole site.
- If another provider download is running, the request waits up to 30 seconds for it. If it is still busy, the user gets a friendly "try again" message, and no cooldown or quota is used.
- Failures show a clear message and a **Try again** button.

**Tidy-up** runs at most once a day on page load, or on demand with `python -m src.on_demand cleanup [--dry-run]`:
- the five evaluated stocks and the configured dashboard stocks are never touched;
- on-demand stocks keep only their active and previous data versions;
- stocks nobody has opened (or seen on the Watchlist page) for 30 days are removed;
- if on-demand data exceeds 1 GB, the least recently viewed stocks are removed first;
- a stock being refreshed is skipped;
- on Windows, contents are removed under the stock's lock, and the lock file and folder after release;
- removed data is public market data and downloads again when the stock is next opened.

## Watchlist and overview (`src/dashboard_watchlist.py`)

- **Storage.** The watchlist is stored in the page's web address (`?watch=AAPL,TSLA`, up to 30 stocks). It is private to each user, survives refreshes and bookmarks, and nothing is stored on the server. The default is the five evaluated stocks; unknown symbols in the address are ignored.
- **Watchlist page.** A table of each stock's last close, change, data date and status ("Up to date", "Needs refresh" or "Not downloaded yet"), plus the prediction for evaluated stocks or "Monitoring only".
  - Clicking a row opens that stock.
  - An **Edit watchlist** section adds or removes stocks, or resets to the five evaluated stocks.
  - The page reads saved data only and never downloads.

## Intraday and assistant

- **Intraday** accepts any listed US stock, since all share the same regular session and the same request limits and cache rules. Unlisted or malformed symbols are still refused.
- **Assistant.**
  - Facts include the company name, exchange and market from the directory, the number of saved sessions, and a note when a stock listed after 2016.
  - New rules:
    - the assistant discusses only the selected stock, and asks the user to select another stock rather than describing it from memory;
    - for monitoring-only stocks it explains prices, indicators and data quality, and states that no prediction is made.
  - It reuses the dashboard's cached indicator table (keyed by stock and data revision), so building facts for later questions takes about 0.07 s instead of about 8.8 s.

## Performance

A cold first page load took about 15.5 s in a fresh process. About 5.4 s of that was the Stage 3 feature calculation (row-by-row checks) and 2.5 s was building the SHAP explainer. Repeat page runs take about 0.2 s.

The locked feature code was not rewritten, to preserve byte-for-byte reproducibility. Results are cached per stock and data revision instead, and the assistant no longer recalculates them on every question.
