# Stage 5: periodic intraday market monitoring

Stage 5 adds a recent-session intraday view for the local academic dashboard. It monitors provider-returned five-minute bars; it is not a tick feed, executable quote service or trading system. The completed-daily prediction panel and the Stage 4 model remain separate. Actual provider access, software/live checks and any remaining visual verification are recorded in [Stage 5 results](stage5-results.md).

## Three separate data purposes

| Purpose | Location | Stage 5 treatment |
| --- | --- | --- |
| Frozen research and Stage 3 preparation | `data/raw/`, `data/processed/`, `data/research_derived/` | Read-only protected inputs; no regeneration or refresh. |
| Completed daily monitoring used by the saved model | `data/monitoring/` | Retains its existing explicit daily-refresh path, feature functions and prediction behavior. Intraday actions do not write here. |
| Recent intraday market observations | `data/intraday/` | Separate bounded cache, request state and metadata for market display only. |

Before implementation, `reports/stage5_protected_inputs_before.json` recorded SHA-256 hashes for 164 existing research, research-derived, completed-daily-monitoring and model files. Subsequent checks compare these protected inputs and the evaluated model's metadata, selection locks, final reports and guard. Stage 5 invokes neither model training nor final evaluation.

Historical baseline differences remain evidence rather than being edited away. The 31 October check recorded two later mutable AAPL pointer/state changes and verified 169 then-current protected files unchanged during its cached live check. On 9 November, `stage5_resume_input_audit.json` records four mutable differences from the original baseline (AAPL and MSFT pointers/state), 160 unchanged original files and 20 added files in valid later daily generations. Its separate 184-file current snapshot is used for resumed before/after isolation checks. No valid newer daily generation is reverted to satisfy the old baseline, and timestamps alone do not establish who requested a daily refresh.

The evaluated model continues to support exactly AAPL, MSFT, AMZN, GOOGL and NVDA. The intraday stock configuration is independently expandable; adding a monitoring ticker cannot extend the model's evaluated universe.

## Provider assessment and permitted scope

The chosen initial provider is Yahoo Finance through the existing `yfinance` integration. Its documented intraday intervals include `5m`, its supported periods include `5d`, and the API documents a general 60-day intraday lookback restriction. This prototype requests only a recent five-day range and exposes the latest or last five available regular sessions, rather than an arbitrary historical range. Adjustment, pre/post-market and timezone behavior are set explicitly. [Official download API](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html).

This is suitable for a small, local educational prototype with bounded periodic requests and explicit limitations. It does not establish a guaranteed real-time service. The project states that yfinance is an unofficial client for Yahoo's public APIs, intended for research/education, and directs users to Yahoo's terms; the data API is described as personal-use oriented. No paid plan, external account or user-supplied API key is created for this implementation. [Official yfinance project documentation](https://ranaroussi.github.io/yfinance/).

No stable numeric Yahoo/yfinance request quota or latency SLA was established by the checked documentation. The application's cooldowns are conservative local limits, not a promise that Yahoo permits that request rate. Direct access to the official Yahoo exchange/delay help page returned HTTP 429, while its indexed official text described market-specific coverage and delays. That general quote-coverage table does not verify latency or consolidation for this five-minute history endpoint. The UI therefore says **Delay not verified**; a recent timestamp never changes that label into a real-time claim. [Yahoo exchanges and data-delay reference](https://help.yahoo.com/kb/SLN2310.html).

Yahoo's indexed help text states that the information is informational and restricts redistribution; the separately linked policy pages were not accessible to the documentation reader during review. This work therefore does not claim that public redistribution, commercial use or deployment rights were cleared. Before public deployment, review the applicable current Yahoo terms and exchange/data permissions, and use an appropriate supported provider agreement if necessary. [Yahoo API terms](https://policies.yahoo.com/us/en/yahoo/terms/product-atos/apiforydn/index.htm), [Yahoo terms](https://legal.yahoo.com/us/en/yahoo/terms/otos/index.html).

Provider access can fail because of rate limits, upstream changes, cookie/session handling or unavailable data. The adapter never silently switches to a different feed or supplies synthetic prices.

## Bar, refresh and delay meanings

These are separate concepts:

- **Bar interval: five minutes.** One candle aggregates observations for that interval. Its Close is a bar-close value, not a current executable quote.
- **Refresh interval: 120 seconds.** When enabled and eligible, the app checks the selected ticker at this frequency. A check can reuse cached data or be blocked by cooldown, market closure, an in-flight request or backoff.
- **Provider delay: not verified.** Polling faster does not remove an upstream feed delay or guarantee a new bar.

Provider-specific requests are kept outside rendering. The settings in `config/intraday.py` define the provider, independently configured stock list, interval, lookback, timeout/retry limits, cache policy and staleness rules.

| Setting | Initial value and meaning |
| --- | --- |
| Provider / bar interval / lookback | Yahoo through yfinance / `5m` / `5d`. |
| Per-ticker refresh / cache reuse | 120 seconds; cache reuse gates requests, rather than deleting the last valid data. |
| Shared intraday-provider request spacing | At least 15 seconds between logical request starts across selected tickers. |
| Timeout and attempts | 15 seconds per timed provider response; at most two logical history attempts. |
| Retry delay | Two seconds between generic failed attempts; no immediate retry after a rate-limit exception. |
| Failure backoff | Per-ticker 120 seconds, then exponential increases capped at 600 seconds; an identified rate limit imposes a shared minimum 600-second backoff and respects a larger reported retry delay. |
| Open-session age warning | 900 seconds, separate from unknown provider delay. |
| Closed-session final check | Ten-minute application grace after the scheduled close; at most two logical transactions per ticker/session, including failures. |
| Retention | At most five recent regular sessions in current and previous atomic cache envelopes. |

One yfinance history attempt can perform several underlying HTTP calls for its session/cookie, timezone and chart data. These controls bound application request sequences and individual timeouts; they do not constitute a Yahoo HTTP quota or strict total wall-clock deadline.

## Timestamp and price conventions

Internal observation and retrieval timestamps are timezone-aware UTC. Session membership and trading dates are determined in `America/New_York`, using the existing Nasdaq exchange-calendar implementation. Display conversion does not change the stored instant.

The project interprets the provider index as the **beginning of each five-minute bar**. The corresponding bar end is calculated from that beginning and interval, respecting the scheduled regular close. This convention is consistent with yfinance's conversion of Yahoo epoch timestamps into its observation index and its interval-based history processing. It is a project interpretation checked against regular-session alignment, not a guarantee of exchange-grade tick timestamps. [Official parsing source](https://github.com/ranaroussi/yfinance/blob/main/yfinance/utils.py), [official history source](https://github.com/ranaroussi/yfinance/blob/main/yfinance/scrapers/history.py).

A bar whose calculated end is after its retrieval/normalization time is marked **Provisional as retrieved**. A bar whose end had already passed when retrieved is interval-complete, but can still be revised by the provider. A cached provisional snapshot keeps that flag until a new provider response updates it: passing time alone does not supply the final trades omitted by an earlier snapshot. The UI gives the original retrieval time and explains this limitation. This time-derived status does not establish that the upstream feed is final or undelayed.

Intraday requests explicitly use `auto_adjust=False`, `back_adjust=False`, `repair=False`, `rounding=False` and `prepost=False`. The intraday price basis is described as **provider-returned OHLC with automatic adjustment disabled**. This does not claim that Yahoo history is entirely free of provider-side corporate-action conventions. The daily chart remains on its existing adjusted basis. One chart never mixes these bases.

No project code fills missing OHLC prices, interpolates missing bars or substitutes zero prices. Volume is provider/yfinance-returned share volume; yfinance itself can normalize unavailable volume to zero in its history processing, so it is not described as an untouched exchange message. An optional prior-session comparison uses only a same-ticker/provider/interval/price-basis intraday bar from the immediately preceding expected regular session, whose complete bar end matches that session's scheduled close. It is labelled as the prior final five-minute bar close rather than an official auction quote. If that reference is missing or incompatible, the comparison is unavailable. Adjusted daily Close is never substituted.

## Normalization and validation

The canonical intraday records retain ticker, bar-start timestamp, calculated bar end, OHLC, volume, regular-session date, provider, retrieval timestamp, interval, price basis and completeness status. Metadata records unknown feed delay, request configuration and quality findings.

Validation checks required fields, unambiguous ticker ownership, timezone-aware timestamps, numeric finite positive OHLC, consistent high/low bounds, finite non-negative volume, timestamp ordering, duplicate keys, unexpected future observations and regular-session membership. Invalid rows are excluded with reasons; an empty or entirely invalid response cannot replace the last valid cache. Pre-market, after-hours and overnight observations are outside this stage's scope.

Bars with an existing ticker/timestamp are revisions of that key, not additional candles. A repeated response therefore does not append duplicate bars on each refresh. Duplicate handling within a response is deterministic and reported, while conflicting or invalid input is not silently cleaned into plausible data. Gaps are reported without filling prices or automatically asserting corruption: provider behavior and lack of observations can also explain an absent interval.

## Regular sessions and freshness

The Nasdaq calendar handles New York daylight-saving transitions, weekends, holidays and early closes. Opening is inclusive and closing is exclusive. Outside a regular session, the context identifies the most recent completed session and the next scheduled open. The display identifies regular session open/closed, the session date, latest observation time, successful retrieval time, chosen display timezone, provider, bar interval and unknown feed delay. Session context retains the scheduled boundaries for validation and request eligibility.

While the market is open, freshness considers whether the latest observed bar belongs to the expected session and how old it is relative to the configured tolerance. The initial tolerance is fifteen minutes; it is an application warning threshold, not an asserted provider delay.

When closed, the view shows the most recent available regular session as completed historical data. Normal closure alone does not make that session stale. A missing expected newer session or incomplete coverage remains distinguishable from ordinary closure. The coordinator permits at most two closed-session logical requests, including failures. Following an initial closed-session request, another eligible check waits until the ten-minute grace and normal cooldown/backoff have elapsed. A successful request after that grace finalizes the session's refresh state. Once finalized or its request budget is exhausted, the next eligible check is the next regular open. This avoids repeated unchanged weekend/overnight downloads. Exact close-finalization timing is an application policy rather than a claim that every feed settles by that deadline.

## Controlled polling and view isolation

The existing prominent **Next-trading-day prediction** panel remains above the tabs. Intraday controls and charts are in an explicitly selected **Intraday** view. The application uses the installed Streamlit version's active-tab detection and only registers/renders the intraday fragment when that tab is open. Placing code in a tab without checking active state would not provide this guarantee.

Auto-refresh is initially **OFF** and its ticker-specific toggle state belongs to the user's session. Manual refresh and auto-refresh use the same shared request coordinator. Turning the toggle off or pressing **Pause intraday auto-refresh** stops future polling; switching away from Intraday removes its active fragment, so hidden tabs cannot keep requesting data. An already in-flight bounded request can finish. Only the selected ticker is requested. Ticker-specific state and response ownership checks prevent an old selected-stock response from being displayed for the new selection.

Periodic reruns are scoped to the intraday fragment, rather than rerunning daily feature/model work on every timer tick. There is no infinite loop or blocking sleep in page-rendering code. Request attempts use bounded timeout/retry/backoff behavior in the provider layer. Non-overlapping locks, shared cooldown/request state and cached results reduce duplicate requests across sessions. A rate-limited response results in backoff rather than aggressive retries.

The intraday view states: **Intraday updates do not update the daily prediction model's inputs.** An unfinished intraday candle never enters the completed-daily feature pipeline or changes the model's input date, target date, probability or saved model version.

## Intraday chart range and reset behavior

Price and volume share the same actual bar timestamps. The volume axis is explicitly linear with `rangemode="tozero"`, automatic range enabled, and interactive range changes allowed. No fixed two-million-share minimum is configured. The default/reset view therefore includes zero and the complete valid volume range; small bars are not discarded or raised to a synthetic minimum. Users can zoom and pan, then double-click or use **Reset axes** to restore the complete range.

Plotly's UI revision is stable during polling of the same selected sessions, preserving a deliberate zoom. It changes with the selected session set, stock, chart type or display timezone, and the `intraday-volume-zero-v2` version clears ranges retained from the earlier chart. The original screenshot's browser zoom state was unavailable for replay. The correction addresses default/reset configuration and retained-state risk without asserting that the screenshot's precise cause was proven.

## Separate bounded cache and failure behavior

Intraday persistence is confined to `data/intraday/`. Each stock has a `current.json` envelope containing both bars and metadata, a SHA-256 payload integrity check, and a compatible request-configuration fingerprint. Publication atomically replaces the envelope. The previous valid envelope is retained as `previous.json`, allowing a consistent fallback if the current cache cannot be decoded or fails integrity checks. Two fixed cache filenames and at most five retained regular sessions prevent an unlimited download archive; this publication strategy does not recursively delete any other directory. Shared provider state and per-ticker request state remain inside the same intraday root. The existing yfinance tooling cache under `.logs/yfinance/` is distinct from observation datasets.

Provider failures never replace the valid envelope. A request lock prevents overlapping intraday request sequences across sessions; independent cache readers see a whole old or new envelope rather than mismatched data/metadata. `get_intraday` reads cached data only. `refresh_intraday` is the explicit request entry point and enforces stock support, calendar eligibility, cache reuse, cooldowns, failure backoff and the closed-session budget before calling the provider adapter.

On an unsuccessful request, the last valid intraday observations remain available with their original observation/retrieval timestamps. The UI identifies cached fallback, request failure, cooldown or backoff and the next eligible check. A failed request does not replace values with zeros, clear a good dataset or silently change provider/price basis.

If no valid cache exists, the view explains that intraday data is unavailable and offers its explicit refresh control. Synthetic test fixtures are never loaded as an application fallback.

## Using the local view

From the project folder, run the existing local app with the project's interpreter:

```powershell
Set-Location -LiteralPath 'C:\Final Year Project\Capstone 2'
& '.\.venv\Scripts\python.exe' -m streamlit run '.\app.py' --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

Open the server URL reported in [Stage 5 results](stage5-results.md). Choose a configured stock, open **Intraday**, and use **Refresh intraday** for an explicit request. Opening the view while auto-refresh is off reads cache only. Choose **Latest session** or **Last five available sessions**, line/candlestick display and New York/Kuala Lumpur/UTC display timezone. Enable auto-refresh only when periodic monitoring is wanted; turn it off, press **Pause intraday auto-refresh**, or leave Intraday to stop future polling. The daily refresh button retains its separate completed-daily purpose.

No API key is requested in chat, source code or browser output. No credentials setup is needed for this initial adapter; upstream access can still be refused. A future provider requiring credentials must use a secure local secret mechanism and must not expose keys in logs or the UI.

## Verification and limits

Focused tests use mocked provider calls and clearly synthetic fixtures for normalization, timestamps, session boundaries, revisions, invalid/empty input, provisional bars, freshness, unknown delay, cooldown/backoff/overlap, auto-refresh controls, inactive views, ticker isolation, fallback and daily-model separation. Protected input hashes are compared before and after intraday-only actions. Regression tests do not retrain or reevaluate the research model.

Bounded real-provider checks are reported separately for every supported stock, including whether the exchange was open or closed and whether two eligible polling cycles were verified. Unchanged prices do not imply polling failure. Outside market hours, closed-market behavior can be verified but real open-session behavior remains a later manual check. If provider access fails, the results must state that limitation rather than marking the connection fully verified.

Actual running-server output must be checked after loading current modules; HTTP health and headless tests alone do not prove that a long-running process discarded older imports. Browser visual inspection is reported separately. If browser access is unavailable, inspect desktop/narrow layouts, all supported stocks, timestamps/provider labels, chart hover, refresh/pause controls and preservation of the daily prediction panel manually.

This stage adds no SHAP, AI chat, strategy returns, trading execution, brokerage connection, GitHub upload or deployment. It stops after Stage 5.

The completed running-application evidence is in `reports/stage5_resume_live_server_verification.json`: both five-stock cached rendering and the auto/navigation phase passed. One eligible AAPL transaction succeeded before the 9 November regular open; the later 120-second fragment cycle was suppressed by closed-session policy and emitted no daily prediction/summary output. Pause, inactive-view queued-timer suppression and stock switching were checked against that process. Failure fallback is separately identified as mocked-test evidence; an outage was not forced. The final handover reused these results without repeating requests or the full suite, and rechecked the current 184-file protected inventory. [Stage 5 results](stage5-results.md) and `reports/stage5_completion_verification.json` preserve exact dates, baseline differences, current server health and the remaining manual visual checks.
