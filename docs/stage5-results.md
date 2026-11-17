# Stage 5 results and handover

Stage 5 is complete at the implementation, software-test, provider-access and running-application protocol levels. The interrupted live checks finished and saved passing results before the interruption; those results were inspected and reused. Browser visual inspection remains manual. Evidence below distinguishes historical provider calls, mocked tests and actual-server checks. The completed-daily prediction panel and fixed Stage 4 model are preserved; no training, model selection, final evaluation, GitHub upload or deployment is performed.

## Implemented scope and changed files

The dashboard has an **Intraday** tab for the selected stock, while **Next-trading-day prediction** remains directly below the historical summary cards and above the tabs. Intraday contains the latest available bar-close value, bar and retrieval timestamps, regular-session status, provider/interval/delay labels, recent-session ranges, line/candlestick price with aligned volume, manual refresh, initially-off auto-refresh and Pause. The view explicitly states that intraday updates do not update the daily model's inputs.

| File | Purpose |
| --- | --- |
| `config/intraday.py` | Independent intraday universe, provider and bounded request/cache/session policies. |
| `src/intraday_provider.py` | Replaceable yfinance adapter; only the selected ticker's recent five-minute history. |
| `src/intraday_calendar.py` | UTC-aware regular-session context using the shared Nasdaq calendar. |
| `src/intraday_validation.py` | Required-field, OHLCV, timestamp/session validation, gap audit and revision upsert. |
| `src/intraday.py` | Shared request coordination, cache eligibility, atomic persistence, failure fallback and compatible prior-session comparison. |
| `src/dashboard_intraday.py` | Intraday controls, chart rendering and active-view scoped fragment. |
| `src/dashboard.py` | Intraday-tab integration while preserving the prominent daily prediction and existing views. |
| `tests/test_intraday_provider.py` | Mocked provider request/error/retry tests. |
| `tests/test_intraday_calendar.py` | Regular sessions, holidays, DST and early-close tests. |
| `tests/test_intraday_validation.py` | Bar normalization, revisions, provisional status and retention tests. |
| `tests/test_intraday.py` | Shared cache, cooldown/backoff, closed-session and isolation tests. |
| `tests/test_dashboard_intraday.py` | UI/chart/auto-refresh/pause/inactive-view/ticker-isolation tests. |
| `README.md`, `docs/development-roadmap.md` | Current scope, operating instructions and completion boundaries. |
| `docs/stage5-methodology.md`, this file | Provider references, implementation method and actual evidence. |

`requirements.txt` is unchanged: the implementation reuses the installed yfinance, pandas, calendar, Plotly, filelock and Streamlit dependencies. Existing research, Stage 3 feature functions, model pipelines, selection locks and evaluation reports are not rewritten.

## Provider, limits and feed status

The source is **Yahoo Finance via yfinance**, assessed as suitable for a small local academic prototype using periodically retrieved bars. The official API includes five-minute intervals, five-day periods and a general 60-day intraday lookback restriction; this implementation requests only `period='5d'`, `interval='5m'`. It sets regular-session-only and adjustment choices explicitly. [Official yfinance API](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html).

The library is an unofficial client intended for research/education, and the project describes the data API as personal-use oriented. No external account, paid subscription or user-supplied API key is required for this adapter. Successful access does not grant public redistribution or commercial display rights. [Official yfinance usage notice](https://ranaroussi.github.io/yfinance/).

The UI consistently says **Delay not verified**. No guaranteed real-time latency, numeric provider quota or service-level agreement was established. Direct access to Yahoo's exchange/delay help page returned HTTP 429 during documentation review; indexed official coverage text does not verify the latency/consolidation of this history endpoint. These are documented limitations rather than a failed intraday-data connection. [Yahoo exchange/delay reference](https://help.yahoo.com/kb/SLN2310.html).

| Policy | Implemented value |
| --- | --- |
| Bar interval | Five minutes; timestamp represents the beginning of the interval. |
| Request lookback / display ranges | Five provider days; latest session or last five available regular sessions. |
| Auto-refresh frequency | 120-second eligible checks, selected ticker only, initially OFF. |
| Shared request spacing | At least 15 seconds between logical request starts. |
| Provider timeout / retry | 15 seconds per timed response, at most two attempts, two-second generic backoff. |
| Generic failure backoff | Starts at 120 seconds and increases up to 600 seconds. |
| Identified rate limit | Immediate stop to retries and shared backoff of at least 600 seconds; larger reported delay respected. |
| Cache reuse | 120-second eligibility policy; valid cached observations are not deleted on expiry. |
| Open-session age warning | 900 seconds, separate from unknown feed delay. |
| Closed-session policy | Initial/final request budget of at most two logical transactions per ticker/session, including failures; ten-minute post-close grace for a subsequent final check. |
| Retention | Five recent sessions per envelope, one current and one previous envelope per ticker. |
| Price basis | Provider-returned OHLC with automatic adjustment disabled; separate from adjusted daily charts. |

One yfinance attempt can make multiple underlying HTTP calls. Application controls are not a Yahoo quota or a strict total wall-clock deadline. Only regular Nasdaq sessions are used; New York DST, weekends, holidays and early closes come from the exchange schedule.

## Actual real-provider checks during an open session

The first bounded check ran at **2026-10-30 16:47:46 to 16:49:53 UTC**, or **31 October 00:47:46 to 00:49:53 Asia/Kuala_Lumpur**. The Nasdaq regular session was genuinely **open** on the exchange date 30 October. Scheduled regular hours were 13:30-20:00 UTC. These were actual provider calls, not mocked or simulated market sessions.

All five stocks returned valid data. Each initial response retained **352 bars** across the five available regular sessions, **26-30 October 2026**. The then-latest bar began at **16:45 UTC**, so an observation retrieved before its 16:50 calculated end was provisional as retrieved.

| Stock | Request outcome | Retained bars | Successful retrieval UTC | Then-latest bar Close (USD) |
| --- | --- | --- | --- | --- |
| AAPL | Updated; actual request | 352 | 2026-10-30 16:47:50.272646 | 347.32000732421875 |
| MSFT | Updated; actual request | 352 | 2026-10-30 16:48:02.084868 | 521.469970703125 |
| AMZN | Updated; actual request | 352 | 2026-10-30 16:48:17.290263 | 239.19000244140625 |
| GOOGL | Updated; actual request | 352 | 2026-10-30 16:48:32.492990 | 279.768310546875 |
| NVDA | Updated; actual request | 352 | 2026-10-30 16:48:47.696621 | 203.9600067138672 |

These values are timestamped verification observations, not current executable quotes. Display rounding does not rewrite stored values.

Two AAPL transactions were actually requested. The second successful retrieval was **2026-10-30 16:49:50.681593 UTC**, approximately **120.409 seconds** after the first successful retrieval. Both returned 352 bars and retained unique ticker/timestamp keys; unchanged row counts or bar timestamps do not mean polling failed. The recorded `requested` field is true for both cycles. [Open-session provider verification](../reports/stage5_real_provider_verification.json).

The report confirms that all **164 protected files** matched their pre-implementation hashes after these requests. Actual intraday writes were confined to the separate intraday cache and provider tooling cache; no daily-monitoring or research data was refreshed.

## Historical closed-session verification

The saved closed-session check ran on **31 October 2026, 04:32:52-04:33:56 UTC**, or **12:32:52-12:33:56 Asia/Kuala_Lumpur**, after the Friday Nasdaq session had closed. It used the actual exchange calendar, not a simulated closure. [Closed-session provider verification](../reports/stage5_real_provider_closed_verification.json).

All five selected stocks completed real requests and retained **390 valid bars each**, covering **26-30 October 2026**. A repeated AAPL refresh was correctly suppressed (`status="closed"`, `requested=false`) while retaining 390 bars. Its next eligible open was recorded as 2 November 14:30 UTC. The report's `two_requests_observed=false` is the expected closed-market suppression result, not evidence of a failed request.

The closed report's overall status remains **incomplete** in the preserved historical file because its exact original-baseline check found the later AAPL active-pointer and refresh-state revision. That discrepancy is explained below; it is not concealed by rewriting the report or reverting valid daily data. The report explicitly records successful five-stock data availability. These October observations and schedule values are historical evidence, not claims about the market or feed on 9 November.

## Protected-file reconciliation

The first Stage 5 baseline recorded 164 protected research, Stage 3, completed-daily-monitoring and model files. The open-session check matched all 164. A subsequent daily AAPL generation, `monitoring_20261031T043215072765Z_58b9d61b`, was retrieved on 31 October at 04:32:22 UTC and covered daily history through 30 October. Its publication changed `data/monitoring/AAPL/active.json` and `refresh-state.json`; earlier immutable generation files remained available. The saved cached live-server check then snapshotted **169 current protected files** and verified them unchanged during its check. It did not claim the original 164-file baseline was entirely unchanged.

On the 9 November resume, the exact original baseline has **four mutable differences**: the AAPL and MSFT active pointers and refresh-state files. The other **160 original files remain unchanged**, including all original research/Stage 3 and evaluated model/evaluation artifacts. Twenty added files belong to four later versioned daily publications:

| Stock | Generation | Retrieved UTC | Last daily date |
| --- | --- | --- | --- |
| AAPL | `monitoring_20261031T043215072765Z_58b9d61b` | 2026-10-31 04:32:22 | 2026-10-30 |
| AAPL | `monitoring_20261106T123312124311Z_0d2da7f9` | 2026-11-06 12:33:21 | 2026-11-05 |
| AAPL | `monitoring_20261109T090515011467Z_59b00e15` | 2026-11-09 09:05:23 | 2026-11-06 |
| MSFT | `monitoring_20261109T090542222360Z_666ee74b` | 2026-11-09 09:05:44 | 2026-11-06 |

Each added generation verifies against its own metadata/file checksums. All five currently active daily datasets reload with usable quality and no blocking issues. No actor attribution is inferred from publication timestamps. The newer valid data is retained. A separate **184-file current snapshot** was recorded before the resumed isolated checks; [resume input audit](../reports/stage5_resume_input_audit.json) preserves that inventory, all four original differences and the model/lock/guard consistency results. The final current before/after result belongs to the new live-verification record; it is separate from the historical 169-file result.

## Normalization, cache and daily-model isolation

Internal bar, bar-end and retrieval timestamps are timezone-aware UTC; session dates and membership are derived in `America/New_York`. Display conversion supports New York, Kuala Lumpur and UTC without changing stored instants. A bar retrieved before its interval ends remains **Provisional as retrieved** in cache until newer provider data updates it. Passing time alone cannot supply the final observations missing from an earlier snapshot.

The validator checks unambiguous ticker/schema, finite positive OHLC, logical high/low bounds, non-negative volume, aware timestamps, ordering, duplicates, unexpected future times, five-minute alignment and regular-session membership. Missing intervals are reported as coverage gaps without inventing bars or declaring corruption automatically. The project never fills OHLC prices; volume is described as provider/yfinance-returned because the library can itself normalize missing volume to zero.

Revisions replace an existing ticker/timestamp key. Each stock's `current.json` atomically stores bars and metadata in one checksummed, configuration-bound envelope; one `previous.json` is retained for fallback. No unlimited archive is created. Provider failure leaves the last valid envelope available with its actual timestamps and an error/cached label. An invalid current envelope can recover the previous compatible one with an explicit message.

Only `data/intraday/` stores intraday observation/request state. Frozen research and Stage 3 remain under their original paths. `data/monitoring/` remains the completed-daily source for the saved model. The intraday modules do not invoke collection, daily feature generation, training or evaluation. An optional prior-session comparison requires the immediately preceding expected regular session's same-ticker/provider/basis final five-minute bar; adjusted daily Close is never substituted, and that bar is not described as an official auction quote.

The model remains **`stage4_daily-v1_68147cd646af7d04`**, with the original selected Logistic Regression pipeline, feature set, threshold, selection record, final metrics and final-test guard. Intraday timer ticks do not alter daily prediction input/target dates or probability.

## Automated software and running-application verification

Tests use small synthetic fixtures and mocked providers, never displayed as market data. They cover provider normalization/errors/retries, UTC conversion and bar-start semantics, weekends/holidays/DST/early closes, duplicate/revised bars, provisional bars, closed freshness, unknown-delay labels, cooldown/backoff/overlap, selected-stock isolation, cache fallback, compatible reference comparisons and separation from daily inputs.

The preserved [full test report](../reports/stage5_tests.xml) records **420 tests, zero failures, errors or skips**, in **206.232 seconds** on 31 October. The earlier [52-test focused report](../reports/stage5_focused_tests.xml) overlaps with that full suite and must not be added to it. These saved passing results are reused; no unnecessary full-suite or research-experiment rerun was needed for this resume.

The preserved [October live-server report](../reports/stage5_live_server_verification.json) passed **cached rendering for all five stocks**, with auto-refresh off, provider request false and the daily prediction panel intact. It verified 169 then-current protected files unchanged. Its overall status remains **incomplete** because the auto/navigation phase was not completed before the usage limit. It must not be cited as proof that live Pause, inactive-tab or periodic-fragment checks had already passed.

The resumed [focused test report](../reports/stage5_resume_focused_tests.xml) records **23 passing tests**, zero failures/errors/skips, in **36.098 seconds**. It covers the corrected volume defaults/reset for line and candlestick charts, preservation/reset of zoom across polling/session changes, mocked auto start/Pause/inactive navigation, ticker isolation and failed-request fallback, a keyed fragment tick that leaves daily-prediction call count unchanged, and the prominent prediction panel across views. Three existing calendar deprecation warnings were recorded. This focused count overlaps with historical tests; no combined aggregate count is claimed.

## 9 November resume and volume-chart correction

No fixed two-million-share minimum was found in the chart configuration. The screenshot's exact browser zoom state was not available for replay, so retained Plotly zoom is a possible explanation, not a proven diagnosis. The volume axis is now explicitly linear, automatically ranged with `rangemode="tozero"` and remains interactive (`fixedrange=false`). The reset/default view includes zero and all valid bars, including small observations, without modifying stored volume values.

The chart revision changed to `intraday-volume-zero-v2` to clear ranges retained by the earlier version. A deliberate zoom remains stable during polling of the same selected sessions and resets on stock, session set, display type or timezone changes. The visible toolbar and double-click reset offer a way back to the complete volume view. The three new chart cases and existing UI regressions passed in the 23-test focused run.

The resumed live checks ran on **9 November, 11:38:23-11:41:56 UTC** (**19:38:23-19:41:56 Asia/Kuala_Lumpur**), before the regular open. The latest completed exchange date was **6 November**, with the next open **9 November 14:30 UTC**. These timestamps describe the saved checks, not the market status at a later page load.

The [resumed live-server report](../reports/stage5_resume_live_server_verification.json) has overall status **passed**, with both phases complete:

- **Cached views:** all five stocks rendered with auto-refresh initially off, no provider request, matching ticker data, the corrected zero-inclusive volume-axis configuration and the prominent saved-model prediction panel.
- **Eligible auto-refresh:** enabling AAPL registered a 120-second fragment timer and made one successful provider transaction. Retrieval at **11:39:42.217058 UTC** retained **390 bars for 2-6 November**, ending at **6 November 20:55 UTC**. Other stocks' caches and request states did not change.
- **Second cycle:** after the timer interval, only the intraday fragment ran. No daily-summary metrics or prediction-panel deltas were emitted. Closed-session policy suppressed another provider request, leaving the cache and request state unchanged. The keyed-fragment mocked test independently verified that daily-prediction call count did not increase.
- **Pause:** switching auto-refresh off removed future scheduling; a queued fragment tick made no provider request.
- **Inactive view:** leaving Intraday removed the fragment. A queued old timer was ignored without a request.
- **Stock switch:** switching to MSFT displayed matching observations with auto-refresh initially off; the earlier AAPL response was not substituted.
- **Isolation:** each phase verified all 184 then-current protected files unchanged.

Provider-failure fallback was verified by mocked coordinator/UI tests in the saved suites. The resumed live request succeeded (`provider_failure_visible=false`); no real outage was forced, and no live failure-recovery claim is made. Browser rendering, hover and visual reset behavior remain separate manual checks.

At the final completion read, **10 November approximately 00:42 Asia/Kuala_Lumpur / 9 November 16:42 UTC**, the calendar reported the **9 November regular session open**, closing at **21:00 UTC**. No additional provider requests, timer cycles or passing tests were repeated during that read. Saved observations may be stale; neither October checks nor earlier closed-session checks are presented as current quotes.

Only the identified project server was restarted to load the correction. The working local address remains **http://127.0.0.1:8501**; the final running PID and HTTP health are recorded in `.logs/server.json` and the new live report. A healthy HTTP endpoint or mocked/headless UI test alone is not presented as proof that the serving process emitted the expected controls.

| Check | Evidence/status |
| --- | --- |
| Historical provider access | All five stocks succeeded; open-session AAPL made two eligible actual requests. |
| Historical closed-session suppression | All five returned 390 bars; repeated AAPL request suppressed. |
| Full regression | 420 passed; preserved historical report. |
| Resumed volume/UI regressions | 23 passed; overlapping focused evidence. |
| Research/model/lock/guard integrity | Passed in the resumed input audit; current 184-file snapshot recorded. |
| Actual running-server auto/Pause/inactive/fragment checks | Passed in both resumed live phases; eligible AAPL request, scoped timer, closed suppression, Pause, inactive navigation and stock isolation recorded. |
| Latest protected-file comparison | All 184 current protected files match; the four original mutable differences remain documented. |
| Browser visual inspection | Not completed; manual checklist below. |

## Visual verification and manual checklist

**Browser visual verification was not completed.** The browser access host is unavailable. Automated element/protocol checks do not establish desktop/narrow CSS layout, mouse hover or visual readability. The user's earlier check of the fixed Stage 4 prediction panel is retained as its own evidence, not claimed as Stage 5 visual inspection.

1. Open the local URL at desktop and narrow widths. Confirm the four historical summary cards and prominent daily prediction panel remain above all tabs.
2. Select each of AAPL, MSFT, AMZN, GOOGL and NVDA; open Intraday and inspect the company/ticker, latest bar value, observation/retrieval timestamps, timezone, provider, five-minute interval and **Delay not verified** label.
3. Try latest/five-session ranges, line/candlestick display and all three display timezones. Confirm the default volume axis includes zero and small valid bars. Zoom into volume, then double-click or choose **Reset axes** and confirm the whole valid range returns. Inspect hover details, provisional markers, gaps and axes at desktop/narrow widths.
4. Use manual refresh when eligible. Enable auto-refresh, inspect last/next eligible times, then press Pause or turn it off. Leave Intraday and confirm no hidden-view polling; switch stocks and confirm no earlier ticker's response appears.
5. During a later regular session, inspect naturally arriving bars without requiring prices to change. During closure, confirm historical-session labels and suppressed repeat downloads rather than a false stale/live claim.
6. Confirm the daily prediction's dates, probability and model version remain independent of intraday activity. Its saved research metrics remain in Model information.

## Remaining limitations and scope boundary

The feed is unofficial, endpoint availability can change, exact delay/consolidation are unverified, and application request limits are not provider entitlements. Returned bars can be absent or revised. The intraday price basis differs from adjusted daily charts and must not be mixed into daily model features. Five selected monitoring stocks and successful local checks do not establish universal coverage, future reliability or public-redistribution permission.

No credentials are required for this adapter; no keys were requested in chat or placed in source, logs or browser output. Before any future public deployment, review current Yahoo/exchange data-use and redistribution permissions or obtain an appropriate supported feed agreement. No paid plan or external account was created.

This work stops after Stage 5. It includes no SHAP, database-backed prediction history, AI chat, strategy-profit reporting, trading execution, brokerage connection, GitHub upload or deployment. [Stage 5 methodology](stage5-methodology.md) and [README](../README.md) document exact local operating controls and conventions.

## Final handover

Already complete before this final continuation: provider/cache/validation/calendar layers, five-stock historical real access, the 420-test full-suite pass, corrected volume chart and its 23-test focused pass, and both resumed live-server phases. The 52-test report overlaps with the full suite; these counts are not added together.

Finished in this continuation: inspection of saved live results and current processes, a fresh 184-file checksum comparison and HTTP health check, documentation reconciliation and server-log handover. Git reports the existing project files as untracked and no tracked diff; unrelated files were preserved. The running project server is **PID 36324** at **http://127.0.0.1:8501**. It was already serving the correction, so another restart was unnecessary. Its main page and health endpoint returned HTTP 200.

The [completion verification](../reports/stage5_completion_verification.json) records a fresh match against the current 184-file baseline, with no additions, removals or changed hashes. The original four mutable differences remain explicit; no data was reverted to satisfy an older baseline. All research, Stage 3, model, selection and final-evaluation guard artifacts remain preserved.

Stage 5 implementation and nonvisual verification are complete. The remaining user check is the manual visual checklist above, particularly desktop/narrow layout, hover and zero-inclusive volume reset after intentional zoom. Feed delay and future provider availability remain service limitations. No Stage 6 work was started.
