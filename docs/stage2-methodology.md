# Stage 2 methodology and limitations

## Proposal alignment and boundary

The preserved [proposal PDF](<Tan Hong Zhang_24009490_CP1_Proposal.pdf>) was read using extracted text, especially PDF pages 37-42: section 3.2, Table 3.4 (dataset scope), Table 3.5 (attributes), cleaning, and later transformation plans.

Stage 2 follows the Nasdaq/USD setting, five-stock evaluation universe, daily Yahoo Finance/yfinance source, auto-adjusted OHLC, separately preserved raw/clean records, frozen historical evidence with checksums, and separately updated monitoring. Newer monitoring is already described in the proposal; the implementation makes its completed-session cutoff, versions, and refresh safeguards explicit.

This stage stops before features and labels. Indicator warm-up exclusions, final-row removal for next-day labels, scaling, encoding, class-distribution analysis, models, and explanations are not performed. The final valid daily observation remains available for monitoring.

## Universes and periods

`RESEARCH_STOCKS` is a read-only mapping; `DASHBOARD_STOCKS` is separately expandable. Both start with AAPL, MSFT, AMZN, GOOGL, and NVDA. Dashboard additions do not silently change formal research coverage.

Research requests run from 2016-01-01 inclusive to 2026-01-01 exclusive. Actual expected boundary sessions are 2016-01-04 and 2025-12-31. Snapshots have distinct identifiers and are frozen by collection policy. Default collection verifies/reuses intact compatible data; another snapshot requires `--new-snapshot`.

Monitoring starts in January 2016 and calculates its endpoint each run. It can extend beyond 2025 for dashboard use without altering research evidence. Initial research snapshot `research_20261029T131113911416Z_274351db` contains 2,514 cleaned rows per stock; initial monitoring has 2,721 per stock through 2026-10-28. Actual manifests/reports supersede theoretical annual trading-day estimates.

## Provider values and requests

Requests explicitly set daily interval, `auto_adjust=True`, `back_adjust=False`, `repair=False`, `rounding=False`, `actions=False`, `keepna=True`, `prepost=False`, `ignore_tz=False`, and `threads=False`. Requests are sequential, with a 30-second timeout per HTTP response, at most three attempts, and one-/two-second backoffs. yfinance can make several HTTP calls per attempt; this is not a total 30-second operation deadline.

OHLC are automatically adjusted USD values returned under those settings, without a second manual adjustment. Volume is returned daily share volume, not dollar turnover. It is preserved without an independent application adjustment; Yahoo's own historical split conventions can affect it.

Corporate actions can revise old adjusted values in later downloads. Monitoring refreshes the entire history rather than appending recent adjusted rows. Frozen data reproduces the provider response at its recorded retrieval time. It is not a point-in-time database of what every adjusted historical value was known to be on its original date; later modelling must consider that limitation.

## Completed sessions and exchange dates

The Nasdaq schedule comes from `pandas_market_calendars`. The current exchange date uses `America/New_York`, and aware scheduled closing timestamps are compared with collection time. This accounts for weekends, exchange holidays, daylight saving, and early closes.

The latest expected completed session is the last scheduled session whose actual close has passed. The exclusive request endpoint is one calendar day later. Validation also excludes observations beyond that completed bound, preventing unfinished current daily bars from entering clean monitoring.

The expected session and latest valid provider-supplied session are recorded separately. A completed bar can be published late. Available delayed data may be retained with explicit freshness/missing-session warnings; completion does not imply immediate provider availability. Calendar failure stops collection rather than assuming weekdays are sessions. Saved history can remain visible with an unverified-freshness warning.

Retrieval timestamps use UTC. Observation dates identify New York exchange sessions: aware source instants convert to New York before date extraction; naive daily labels retain their date. Numeric indexes are not guessed to be dates, and observations are not shifted to Kuala Lumpur calendar dates.

## Shared cleaning and quality

The clean schema is `Date, Ticker, Open, High, Low, Close, Volume`. Flat columns and either field/ticker order of yfinance MultiIndex columns are supported. Required columns and ticker must be unambiguous; another ticker's response is rejected instead of relabelled.

Dates and numeric fields are converted safely. Missing values, conversion failures, NaN, and positive/negative infinity are counted. OHLC must be positive and finite. Volume must be finite and nonnegative. High must not fall below Open/Close/Low; Low must not exceed Open/Close/High.

OHLC comparisons allow only `1e-8 + 1e-9 * max(abs(a), abs(b))`. This rounding tolerance does not repair, adjust, or round stored values. Display formatting is separate from numerical storage precision.

Exact duplicate extras are removed deterministically, keeping the first occurrence. Original-record identity is checked before coercion so distinct invalid strings do not become false exact duplicates when both become NaN. All records sharing conflicting ticker/date keys are quarantined. Clean data is sorted by ticker/date with unique keys.

Invalid, outside-request, non-session, and incomplete/future observations are excluded with reasons. Original responses remain available for investigation. No prices are filled, interpolated, or invented. No indicator warm-up or final-label rows are removed.

Expected sessions come from the exchange calendar; weekends and holidays are not missing observations. Zero-volume records are retained with warnings. Absolute adjusted-close moves above 30% against the previous available clean observation are flagged and retained. Missing sessions are separately reported, so movements across gaps are not assumed to be one-session returns.

Reports contain original/cleaned counts and coverage, missing/non-finite counts, conversion failures, exact/conflicting duplicates, quarantine and exclusion reasons, missing sessions, unexpected/outside/incomplete dates, zero-volume dates, unusual moves, unresolved issues, and status. Non-finite counts include NaN and infinity, overlapping with missing counts; these totals are not disjoint.

```text
original rows = cleaned rows + quarantined rows + removed exact-duplicate extras
```

Schema/calendar failures and an empty valid result are blocking. Other findings can yield `usable_with_warnings`, followed by collection coverage checks. A saved file is not a declaration of perfect data.

## Coverage safeguards

Initial history must start at the first expected session and include at least 95% of expected completed sessions. This detects gross truncation while allowing smaller explicitly reported provider gaps. Research must include the final December 2025 session. Remaining gaps still need review before later modelling.

The initial five stocks have histories covering this start. Adding a stock listed after 2016 requires an explicit listing-date coverage policy before shorter history can be accepted; the current guard otherwise rejects it rather than silently reducing the requested period.

Replacement monitoring must not end earlier than previous valid data and must retain all its previously valid dates. Empty responses, blocking validation, stale endpoints, truncated coverage, or lost prior dates prevent replacement. The old active data remains available. A valid endpoint can still lag the calendar, with an explicit delay warning.

A full refresh with an unchanged endpoint may save revised adjusted values and metadata, but the outcome does not claim that new observations were added.

If a refresh fills an older missing session without extending the endpoint, its message distinguishes restored historical observations from a newer completed market session.

## Storage and integrity

Research originals/manifest live in `data/raw/<snapshot_id>/`; clean data, quality, and quarantine live in `data/processed/<snapshot_id>/`. Manifests record purpose, identifier, retrieval timestamp/timezone, provider, requested stocks/dates/settings, package versions, actual counts/coverage, status/warnings, paths, and SHA-256 hashes.

Raw Parquet uses pandas/pyarrow metadata to preserve values, indexes/timezones, and normal yfinance MultiIndex columns before cleaning. Unsupported labels can use positional names while recording original label representations and the reason. Serialization applies no numerical adjustment or rounding.

Monitoring versions under `data/monitoring/<ticker>/versions/<version_id>/` contain raw, clean, quarantine, quality, and metadata files. These are staged and reloaded/checked before publication. One atomic `active.json` replacement publishes current version, metadata path/hash, and previous pointer. Readers verify ticker/generation, counts, coverage, and hashes rather than mixing different updates.

`load_previous_monitoring` reads/verifies the recoverable previous version. Retained version directories support investigation; no destructive cleanup or automatic rollback is performed. Failed attempts preserve metadata and returned raw/quality data when available under `attempts/`. A request without a returned DataFrame cannot create a raw market file.

Research immutability is a collection-policy guarantee, not protection against every manual filesystem edit. Hashes detect accidental changes. Monitoring never writes research paths, and reuse rejects integrity failures.

## Refresh and caching

UI and CLI share full-history refresh. `refresh-state.json` records attempts in UTC; its 300-second cooldown includes failures. Per-stock non-blocking file locks prevent overlapping updates. A shared provider lock prevents simultaneous request sequences in this checkout. Busy/cooldown outcomes are explicit.

Ordinary page interactions read saved monitoring only. Cache keys include active-pointer revision hashes; successful selected-stock publication invalidates its prior cache entry. A five-minute TTL also bounds saved-data caching. Date controls use actual coverage and separate stock/version state. Missing monitoring is never replaced with another ticker or research data.

## Verification and limits

Synthetic fixtures are confined to tests covering column normalization, timezone/calendar edges, invalid OHLCV, duplicates, failed/stale/truncated downloads, snapshot integrity, atomic retention, cache invalidation, stock switches, and filtering. Real AAPL collection was checked before both dataset purposes were collected across all five stocks.

`python -m src.verify_data` checks saved real data without provider calls and writes `reports/stage2_data_verification.json`. The completion message records performed checks. HTTP health alone does not prove visual chart rendering; use the README checklist if browser inspection is unavailable.

Provider data can be delayed, missing, revised, or erroneous. Automated checks do not establish economic correctness or data-use permission. Check current licensing, redistribution, display, and usage terms before public deployment. Stage 2 has no scheduled updates, application database, features, labels, models, or deployment.

Primary references: [yfinance download API](https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html), [pandas_market_calendars API](https://pandas-market-calendars.readthedocs.io/en/latest/pandas_market_calendars.html), [calendar/early-close examples](https://pandas-market-calendars.readthedocs.io/en/latest/usage.html), [Streamlit cache](https://docs.streamlit.io/develop/api-reference/caching-and-state/st.cache_data), [date input](https://docs.streamlit.io/develop/api-reference/widgets/st.date_input), and [Plotly charts](https://docs.streamlit.io/develop/api-reference/charts/st.plotly_chart).
