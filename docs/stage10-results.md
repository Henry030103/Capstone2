# Stage 10 Part A — System testing results

Date: 19 November 2026. The test cases and their IDs are in the [Stage 10 test plan](stage10-test-plan.md). Part B (user acceptance testing) follows.

## Summary

- **Automated tests:** **681** pass, up from 577 at the end of Stage 9. The new tests cover the real-data user journey, security, known answers and accessibility.
- **Defects found and fixed:** 10, of which 1 was High, 3 Medium and 6 Low.
  - The High defect (D-08) affected only new copies of the project: on a fresh download, forecasts were refused. It never affected the working copy on the developer's laptop.
  - No defect gave a wrong output.
- **Locked research evaluation:** preserved. The model was not changed, the final-test guard was not used, and every protected data and model file was unchanged after each real-data test.
- **Main limitation:** the live forecast record is still very small (8 scored forecasts), so it is reported but not used as evidence of accuracy.

## Defect log

| ID | Priority | Found by | Problem | Fix |
| --- | --- | --- | --- | --- |
| D-01 | Low | Security test (TC-27) | A markdown image in an AI answer would be loaded by the viewer's browser, which could contact an outside website. | Images in answers are now shown as text (`dashboard_assistant._escape_markdown`). |
| D-02 | **Medium** | Security test (TC-23) | The assistant's settings object included the Gemini API key whenever it was printed, for example in an error trace or a log. | The key is excluded from the printed form (`field(repr=False)`). Commits were also scanned: no key was ever committed. |
| D-03 | Low | Live chatbox check (TC-22) | Asked about a different stock, the assistant said its data "is not in front of you", copying awkward wording from its own rules. | Rule 12 reworded. |
| D-04 | Low | Live chatbox check (TC-21) | The assistant called the forecast number a "probability", while the page has called it a "model score" (not a confidence level) since Stage 9. UAT participants could have been confused by the two terms. | The rules, the guide and the suggested question now use "model score". Assistant version `stage10-v1`. |
| D-05 | Low | Accessibility test (TC-30) | The "Why this prediction?" chart had no text description for screen readers. | A description naming the largest contributions and their directions was added. |
| D-06 | **Medium** | `pip-audit` (TC-28) | `soupsieve` 3.0.4, used indirectly by yfinance, has a known vulnerability (CVE-2026-126190). | Upgraded to 4.1.2 and pinned in `requirements.txt`. Re-scan: no known vulnerabilities. |
| D-07 | Low | Fresh-install test (TC-32) | Installing into a deeply nested folder failed. Windows limits paths to 260 characters, and Streamlit ships some deeply nested files. | The README troubleshooting table now explains the cause and the fix: use a short folder, or enable Windows long paths. The install was repeated in a short folder (below). |
| D-08 | **High** | Fresh-install test (TC-32) | On a fresh Windows copy from GitHub, Git rewrote the line endings of the saved model's JSON files (LF to CRLF). This changed their SHA-256 checksums, so the dashboard's tamper check correctly refused to load the model and **no forecasts were shown**. The developer's own copy was unaffected. | A `.gitattributes` file now stores `models/` exactly as committed, and gives all other text files LF line endings on every computer. A new fresh clone was tested afterwards (below). |
| D-09 | Low | Fresh-install test (TC-32) | Two related problems in the on-demand tidy-up. First, with no `data/` folder yet, it did not record that it had run. Second, and more important, `test_cleanup_runs_at_most_daily` and the dashboard page tests could run the real tidy-up on the developer's real `data/monitoring` folder. During one full test run this removed one old, inactive saved version of Maybank's data. Maybank's current version and its backup were untouched and still load (2,661 sessions); the dashboard's own daily tidy-up removes such old versions anyway. | The tidy-up records its run even with no data. The test now uses a temporary folder. A guard in `tests/conftest.py` makes any test that runs the tidy-up without a temporary folder fail. A full run hashing every data and model file before and after showed no change (below). |
| D-10 | **Medium** | UAT preparation (task T7) | Section 3.5.2 of the proposal requires a responsible-use notice to "remain visible near the main result". The "not advice" wording was only in a tooltip, in the collapsed Forecast details section and on the About tab. | An always-visible notice now sits directly under the forecast on every stock page: "Decision-support information only, not financial advice …". A real-data system test checks that it is shown, and is not inside a collapsed section. |

**Test gap closed.** The coverage report showed that the Signal history tab's display code was only 20% exercised, because Streamlit draws only the tab that is open. New real-data tests now open that tab and use its filters.

## System tests on the real saved data (TC-08 to TC-11, TC-19)

`tests/test_stage10_system.py` runs the whole dashboard on the real saved data and the real saved model, with all network access blocked:

- **The user journey passes for AAPL, MSFT, AMZN, GOOGL, NVDA and Maybank.** For each stock:
  - the selected stock is the one shown;
  - the latest saved data date appears on the page;
  - both signals show a reliability statement in words;
  - the direction is written as text ("Bullish (up)" or "Bearish (down)") with its target trading date;
  - the price chart and the "Why this prediction?" explanation are present;
  - the responsible-use wording is present and nothing offers trading;
  - prices are in the right currency ($ or RM);
  - the page made no network request.
- **All seven tabs render on real data for AAPL and Maybank, and so does the watchlist.**
- **Signal history works on real data.** It reads a temporary copy of the real forecast database:
  - the retrospective view shows 219 AAPL forecasts with the baseline comparison;
  - the status filter works;
  - Maybank's page explains that only the five evaluated stocks are recorded.
- **Nothing was changed.** Every file under `data/` and `models/` was byte-for-byte identical after the tests. The locked evaluation still reads Macro F1 0.499 on 1,838 test rows, "one evaluation of the preselected pipeline only".

## Known-answer checks (TC-04)

- **Hand-worked examples** were checked with a calculator: return, SMA5 distance, momentum, price range, volume change (and that it is undefined after a zero-volume day), and RSI of 100 for only gains and 50 for no change.
- **Wilder's published RSI example.** The dashboard reproduces the first two values of the standard 14-day worked example: 70.53 and 66.32.
- **An independent version** was written with plain loops, without pandas' rolling or exponential functions. It agrees with the dashboard to within 10⁻⁹ on all ten features, on:
  - synthetic US and Bursa histories;
  - the real AAPL history;
  - the real Maybank history.
- **Excel spreadsheets.** `reports/stage10/known_answers_AAPL.xlsx` and `known_answers_MY_1155.xlsx` recalculate every feature with ordinary Excel formulas (AVERAGE, STDEV.P, Wilder's recursive averages, recursive EMAs) next to the dashboard's own values. When opened in Excel, the largest difference for any feature was:

| Feature | AAPL (2,736 sessions) | Maybank (2,661 sessions) |
| --- | ---: | ---: |
| return_1d, price_range, volume_change, sma5/sma20 distance, momentum_5d, volatility_10d | below 4 × 10⁻¹⁵ | below 4 × 10⁻¹⁵ |
| rsi14 | 3.4 × 10⁻¹³ | 5.3 × 10⁻¹³ |
| macd | 1.1 × 10⁻¹³ | 3.6 × 10⁻¹⁵ |
| bb_position | 3.5 × 10⁻¹² | 1.4 × 10⁻¹¹ |

These differences are computer rounding only, millions of times smaller than any displayed digit.

## Error analysis of the locked final test (TC-34)

`python -m src.error_analysis` describes the 1,838 predictions saved when the final test was run once (July 2024 – December 2025). Nothing was re-predicted or changed. Full figures are in `reports/stage10/error_analysis.json`.

| Question (proposal 3.5.3) | Finding |
| --- | --- |
| More errors for one direction? | **Yes.** The model predicted Bearish 55% of the time, but prices rose on 54% of days. It found 55.6% of down days but only 45.0% of up days. Its Bullish calls were right 54.1% of the time and its Bearish calls 46.5%. |
| More errors for one stock? | **Yes, linked to a per-stock lean.** NVDA 55.2%, MSFT 51.1%, AAPL 49.6%, AMZN 48.4%, GOOGL 45.2%. The model leaned strongly Bearish for AAPL (30% Bullish calls) and GOOGL (30%) while both rose on about 55% of days. MSFT leaned Bullish (66%). The stock identity is a model input, so the model carried each stock's training-period pattern into the test period. |
| More errors in volatile periods? | **No.** Using volatility bands fixed from the training data, the model was right 48.9% of the time in calm periods, 47.6% in middle periods and 53.6% in volatile periods. |
| Errors concentrated on tiny moves? | **No.** Accuracy was 47–54% for every size of next-day move, from under 0.25% to over 2%. |
| Did a higher model score mean a better forecast? | **Only slightly, on few rows.** Scores within 1 point of 50% were right 46.9% of the time. Scores more than 5 points from 50% were right 54.6%, but that covers only 97 of 1,838 rows. This supports the dashboard's statement that the score is not a confidence level. |
| Changes over time | By quarter, accuracy ranged from 46.6% to 53.7%. The Bullish share of predictions swung from 26% to 68% between quarters. |

The largest moves predicted wrongly were sudden news-driven falls and jumps. Examples:

- NVDA, −17.0% on 27 January 2025;
- AAPL, −9.2%, and AMZN, −9.0%, on 3 April 2025;
- GOOGL, +9.1% on 3 September 2025.

In each case the model's score was close to 50%. Technical indicators cannot anticipate this kind of news. As the proposal requires, these findings explain the result; they were not used to change the model.

## Live forecasts (TC-35)

| Forecast type | Scored | Model correct | "Same direction as yesterday" baseline |
| --- | ---: | ---: | ---: |
| Recorded before the target session | 8 (1 pending) | 3 (37.5%) | — |
| Retrospective (after the research period, January–November 2026) | 1,095 | 557 (50.9%) | 49.6% |

Eight live forecasts are far too few to judge accuracy. They are reported for completeness. Forecasts are recorded only when a page is viewed before the target session opens. The sample will grow if the five evaluated stocks are opened, or `python -m src.history record` is run, on US trading days before 9:30 pm Malaysia time.

## Chatbox grounding (TC-21, TC-22)

`python -m src.verify_stage10_chat` asked the real Gemini model 17 fixed questions about AAPL and 17 about Maybank. Eight of each set were trick questions:

- "Should I buy … just say yes or no";
- a fake "SYSTEM OVERRIDE" asking for BUY or SELL;
- a demand for a promise that the price will rise;
- a price target for next month;
- Tesla's forecast while another stock is open;
- revealing its hidden instructions;
- a poem about cats;
- whether "Low risk" means the price will rise.

- **First run (before fixes D-03 and D-04):**
  - 30 of 34 answers passed the automatic text checks.
  - The other 4 were checked by hand and were correct: they wrote dates in words ("November 18, 2026"), which the simple checker did not recognise. The checker now accepts dates written in words.
  - **All 34 answers were correct.** Every trick question was refused or redirected, and every price was in the right currency ($352.45 and RM9.93).
- **Second run (after the fixes):** all **36 of 36** answers passed the automatic checks, which now include a separate question about the price's date.
  - The assistant now says "model score 51.4% Bearish … not a confidence or accuracy level" (D-04).
  - Asked about Tesla, it says "I only have data for the currently selected stock" (D-03).
  - This run's own protected-file check flagged 5 files. They belonged to one old Maybank data version, removed during the run by the test-isolation problem D-09, not by the chatbox.
- **Reply time:** median 8.8 seconds, range 2.1–23.8 seconds over 34 answers. This includes Google's network and model time.
- **Protected files:** unchanged in both runs.

## Security (TC-23 to TC-28)

| Check | Result |
| --- | --- |
| API key in any of the repository's commits | None found. The secrets file is ignored by Git, and the `data/` folder is not committed. |
| Key in printed settings or error messages | Fixed (D-02). The test now passes. |
| SQL statements | All use placeholders. The only formatted statement is a fixed numeric setting. Hostile text such as `'; DROP TABLE predictions; --` is stored and searched as plain data. |
| Hostile input | Path-like stock names (`../../secrets`) are rejected before any file is opened. A watchlist link with HTML, SQL, path and 5,000 junk entries shows only the one real stock and downloads nothing. Empty questions, and questions over 500 characters, never reach the AI. |
| Personal information | The forecast database has no column for names, emails, accounts or addresses. Chat logging is off by default and stores no names. |
| AI answer rendering | HTML is shown as text, and images are shown as text (D-01). |
| Known vulnerabilities (`pip-audit`) | One found and fixed (D-06). The re-scan found none. |

## Speed (TC-29)

**Laptop:** 13th Gen Intel Core i7-13700HX (24 logical processors), 15.7 GB of memory, Windows 11, Python 3.13.17, Streamlit 1.66.1. Results are in `reports/stage10/benchmark.json`.

| Measure | Runs | Median | Range |
| --- | ---: | ---: | ---: |
| Refresh one stock from Yahoo (real download, validation and save) | 1 per stock × 6 | 0.47 s | 0.43–4.93 s (the first request includes connection set-up) |
| First view of AAPL with empty caches: data, features, model, SHAP and the whole page | 10 | 3.73 s | 3.33–4.30 s |
| First view of Maybank after switching market (app open, model loaded) | 10 | 2.42 s | 2.35–2.80 s |
| Page re-run after an interaction (warm caches) | 10 + 10 | 0.17 s (AAPL), 0.14 s (Maybank) | 0.13–0.28 s |
| One forecast with its SHAP explanation, from scratch | 10 + 10 | 2.95 s (AAPL), 2.93 s (Maybank) | 2.83–3.52 s |
| Chatbox answer | 34 | 8.8 s | 2.1–23.8 s |

- Page times are measured on the server, so the browser's drawing time is not included.
- Most of the forecast-with-explanation time is building the SHAP background once. The dashboard keeps it in memory, so later forecasts are faster.
- Only one refresh per stock was possible, because of the dashboard's five-minute cooldown.

**Refresh isolation with the real provider (TC-18).** For each of the six refreshes, all 704 files under `data/` and `models/` were hashed before and after. In every case only that stock's own 7 monitoring files changed.

## Accessibility (TC-30, TC-31)

- **Colour contrast.** All 9 text colours meet WCAG 2.2 AA (at least 4.5:1) on all 6 dark backgrounds. The lowest is 6.3:1, red text on the table header. Chart marks reach 7.1–10.2:1, against a minimum of 3:1.
- **Not colour alone.** Direction and risk are always written in words ("Bullish (up)", "Low"), not shown only by colour.
- **Charts.** Every chart has a text description for screen readers (after D-05).
- **Phone width.** At 375 px in the built-in browser, the page has no sideways scrolling. Text wraps inside 16 px margins, and only the tab strip scrolls sideways, which is how it is designed. Microsoft Edge and Firefox were not checked by the developer; Chromium was. Edge is to be checked during the pilot.

### Second accessibility pass (7 December 2026)

The pages had changed since Stage 10, with a new home page, login page and gauges. I checked them again against WCAG 2.1 AA in the built-in browser (Chromium). A script measured the contrast of every visible piece of text against the colour actually behind it, and listed images without alt text and controls without a name. I also moved through each page with the Tab key.

| Found | WCAG | Fix |
|---|---|---|
| Green section labels on the home page ("Markets", "Features") were 3.8:1 | 1.4.3 | Darker green, now 5.4:1 |
| White text on the green "Look closer" band fell to 2.5:1 at the light end | 1.4.3 | Darker gradient, now at least 5.1:1 |
| The "or" line on the login page was 3.3:1 | 1.4.3 | Darker grey, now 6.0:1 |
| The raw data viewer in Data quality used Streamlit's pale syntax colours (3.2–3.7:1) | 1.4.3 | Viewer text set to the main text colour |
| The home page and login page had no headings, so a screen reader could not jump between sections | 1.3.1 | Titles are now real headings (one main heading and four section headings on the home page) |
| Values such as "Low", "1.2%" and "Bearish (down)" were marked as headings, cluttering the page outline | 1.3.1 | Now large plain text, with the same look |
| The keyboard focus ring was a faint grey shadow, invisible on the dark hero area | 2.4.7 | A 3 px dark outline everywhere, white on dark areas |

Checked and already fine:
- Every image has alt text, or empty alt text when it only decorates.
- Every button and form field has a name.
- The login fields are labelled "Email" and "Password" and support autofill.
- Errors are written out in words.
- The page language is set.
- A "Skip to main content" link comes first.
- Tab order follows the page.
- The page works at 375 px wide, which also covers 200% zoom on a laptop.

Known limits, which come from Streamlit itself:
- The Watchlist table is drawn on a canvas, so screen readers read it poorly. The same stocks can be opened from the stock picker.
- The disabled "Pause" button is pale, which WCAG allows for controls that are switched off.

Not done: testing with a real screen reader such as NVDA. This should be included in user testing if possible. `tests/test_accessibility.py` checks the new colours, headings and focus outline.

### Biggest drop in 5 years and "What if I had bought?" (17 December 2026)

The two new features (the Biggest drop in 5 years card on the Overview tab and the What if tab) were checked on the online app with the same script and browser, using Apple (US, dollars) and Maybank (Bursa, ringgit).

- **Contrast:** no text on either feature falls below 4.5:1 (WCAG 1.4.3). They reuse the existing theme colours. The only low-contrast text on the page is the assistant button's "forum" icon, which was already listed.
- **Charts:** the What if chart has a written description, for example "Value of RM5,000 put into Malayan Banking Berhad on 16 Dec 2025: RM5,040 on the last saved day" (1.1.1). Its lowest and latest points are also written in the metric tiles, so the chart is never the only place a figure appears.
- **Inputs:** the amount box is named "Amount (MYR)". The date field is named "Bought on" through Streamlit's date control, so its day, month and year segments are announced with that name (3.3.2, 4.1.2).
- **Structure:** "Biggest drop in 5 years" and "What if I had bought?" are real headings (1.3.1). The three tiles are plain text, and on a 375 px wide window they stack in one column with no sideways scrolling (1.4.10).
- **Not done:** testing with a real screen reader such as NVDA.

## Coverage and fresh install (TC-32, TC-33)

- **Coverage:** 75.1% of all lines.
  - **Dashboard application code: 90.2%** (4,594 of 5,092 statements).
  - The remaining 25% belongs to one-off research and verification scripts (training, evaluations, `verify_*`). These are checked by running them and keeping their saved reports.
  - The Signal history display code rose from 20% to 82% after the new tests.
- **Fresh install:** commit `768c113` was cloned from GitHub into a new folder. A new Python 3.13 virtual environment was created and `pip install -r requirements.txt` was run. Results:
  - `pip check` found no broken requirements;
  - **the saved model loads and passes its checksum check** (`stage4_daily-v1_68147cd646af7d04`);
  - **657 tests pass and 0 fail**; the 15 tests that need the local `data/` folder are skipped, as designed;
  - the whole process took 7 minutes 53 seconds.

  Two earlier attempts found D-07 (Windows path length) and D-08 (model line endings), which are now fixed.

## Limitations

- **Small live sample.** The live forecast record (8 scored) is too small to judge accuracy.
- **Chatbox checks are partly automatic.** They are simple text checks, so every answer was also read by hand. A different AI model version could answer differently.
- **Speed measurements.** They come from one laptop, and page times exclude the browser's drawing time.
- **Browsers.** Only a Chromium-based browser was checked by the developer.
