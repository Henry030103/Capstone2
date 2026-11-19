# Stage 9 Part B — Bursa Malaysia results

Date: 19 November 2026. The method is described in [Stage 9 Part B — Bursa Malaysia](stage9-partb-bursa.md). The full report is `reports/bursa_20261119T052721Z/report.json`.

## Bursa test results

The test design was committed (`c3299d5`) before the test was run. Both signals were applied **unchanged**; nothing was retrained or re-tuned for Malaysia. The latest completed session was 18 November 2026.

### Direction (next trading day), input dates January–November 2026

| Group | Stocks | Rows | Model accuracy | Macro F1 | "Same direction as yesterday" | "Always the usual direction" |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| random_50 (random Bursa stocks) | 50 | 7,537 | **54.5%** | 0.541 | 42.7% | 52.6% |
| top_100 (largest by market value) | 96 | 17,873 | **52.8%** | 0.519 | 45.2% | 48.5% |

- The model beats both baselines in both groups, so the pre-declared "not better than a simple guess" note is **not** shown.
- It is still close to chance (about 53–54 correct out of 100), so its reliability stays **Low**, as for US stocks.
- Four of the largest 100 stocks had fewer than 100 usable 2026 rows, so top_100 covers 96 stocks.

### Risk outlook (expected daily move over the next 20 trading days)

| Group | Period | Correlation (log) | Level correct | Always "majority level" | Past-year level | Rule result |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| random_50 | Jul 2024 – Dec 2025 (main) | 0.56 | **56.1%** | 40.4% | 54.4% | Moderate |
| random_50 | Jan – Nov 2026 (confirmation) | 0.68 | 64.8% | 43.4% | 66.4% | Good |
| top_100 | Jul 2024 – Dec 2025 | 0.63 | **67.2%** | 62.2% | 69.3% | Good |
| top_100 | Jan – Nov 2026 | 0.63 | 67.8% | 58.4% | 72.5% | Good |

Random guessing scores 33% on level accuracy.

- **Reliability shown for every Bursa stock: Moderate.** The pre-declared rule fixes it on random_50 in the main period: correlation 0.56 is below the 0.60 needed for Good. Each stock page shows its own group's figures. The 100 largest stocks show "Correct 67 of 100 times on 96 of the 100 largest Bursa stocks"; all other stocks show the random_50 figure, 56.
- **Honest comparison for the largest stocks.** They are mostly calm (62% of windows are Low risk), so "always Low" already scores 62%. Simply using the stock's own level over the past year scores 69%, slightly better than the outlook's 67%. The same pattern was disclosed for the five evaluated US stocks. The outlook still beats chance clearly, and it adapts to recent changes in volatility.

### Data and stock coverage

- **The Bursa list has 1,057 stocks** after removing ETFs, preference shares and rights.
- **40 randomly drawn stocks were set aside** while filling the 50-stock random group. They did not have at least 100 usable 2026 rows: most trade so rarely that some one-day volume changes are undefined, and a few listed recently or were suspended. **The test results therefore describe stocks that trade regularly.**
  - These stocks can still be opened and usually get a forecast. Spot checks of KINERGY, SKYECHIP and MYCRON all showed a current risk level and direction.
  - On a day when the latest session cannot be used (for example after a zero-volume day), the page says the forecast is unavailable and gives the reason, rather than guessing.
- **Maybank and Inari downloaded through the normal pipeline.** Each saved 2,660 daily sessions from January 2016 with **no missing sessions** after the calendar corrections. The 18 excluded rows per stock are Yahoo's zero-volume rows on Bursa holidays.
- **Protected files.** The run's before-and-after check flagged only new files for Maybank (`MY.1155`). Those were written by the dashboard preview's own first-view download, made while the test was running. No existing file changed. The test never writes to monitoring data; its own data is under `data/experiments/bursa`.

## Interface checks (browser, 19 November 2026)

- **Market switch.** Choosing Malaysia lists the Top 100 with Maybank first. The sidebar showed "Bursa Malaysia · Lunch break · reopens 2:30 pm Kuala Lumpur time" during the lunch break.
- **First view.** Opening Maybank downloaded its history (about 5 seconds). The page showed:
  - "Malayan Banking Berhad · MAYBANK · 1155";
  - adjusted close RM9.92 and change -RM0.05 (-0.50%), with the latest session 18 November;
  - target trading date 19 November (Bursa's calendar).
- **Risk outlook.** Low, 0.8% typical daily move (usually 1.0%). Reliability Moderate: "Correct 67 of 100 times on 96 of the 100 largest Bursa stocks".
- **Direction.** Bullish (up), Low reliability, "Correct about 53 of 100 times in testing". The header note gave the Bursa evidence (52.8% against a 45.2% baseline).
- **Why this prediction?** Showed MACD in MYR (-RM0.0187) and the stock identity as MAYBANK.
- **Intraday.**
  - Five-minute bars from 9:00 to 12:30 Malaysia time, with Malaysia time selected by default.
  - The lunch-break notice was shown.
  - 96 empty lunch-break rows from Yahoo were skipped and not counted as errors; 4 other empty rows were excluded.
  - The latest bar close was RM9.9300.
- **Signal history.** Explains that only the five evaluated stocks are recorded.
- **Watchlist.** `?watch=AAPL,TSLA,MY.1155,MY.1295` listed:
  - AAPL $352.45 and TSLA $380.11;
  - MAYBANK (1155) RM9.92, -0.50%;
  - PBBANK (1295) "Not downloaded yet".

  Opening a Bursa row switches the sidebar to Malaysia. This is covered by an automated test; clicking a row in the small preview pane was not reliable, so it was not confirmed by hand.
- **Assistant.**
  - Its facts give the market, currency, Bursa code, size rank and the Bursa evidence.
  - A live question was answered in RM and quoted the Bursa test result exactly.
  - It now refers to stocks by their symbol, never by the internal ticker.

## Tests

- **577 automated tests pass** (569 before Part B's interface work).
- **New tests cover:**
  - market rules and calendar corrections;
  - the faithful-copy checks against the frozen research functions;
  - the check that the frozen files still match their Stage 3 fingerprints;
  - Malaysian dates staying on the right day;
  - indicators continuing across Malaysian holidays;
  - the Bursa list and its filters;
  - the Malaysia interface (listing, stock page, switching markets, first view, mixed watchlist).

## Limitations

- **Unofficial data source.** Yahoo Finance is not an official Bursa data feed, for the stock list and for prices alike. Bursa's website blocks automated access.
- **Calendar after 2026.** Holidays from 2027 onwards come from the calendar library alone. They should be checked when Bursa publishes its 2027 trading calendar.
- **Thinly traded stocks are less well covered.** The Bursa test covers stocks that trade regularly. Very thinly traded stocks still get forecasts on most days, but their accuracy was not measured. On days when the latest session cannot be used, the page says the forecast is unavailable and why.
- **US-built signals.** Both signals were built on US stocks. The Bursa test shows how well they carry over, not that they are tuned for Malaysia.
