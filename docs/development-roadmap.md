# Development roadmap

This roadmap records the agreed sequence for the final-year project, **An Intelligent Decision-Support Framework for Stock Market Monitoring and Trading Signal Recommendation**. A stage is complete only when its implementation and required checks have been carried out. Planned capabilities must remain labelled as planned until they work.

| Stage | Scope | Status |
| --- | --- | --- |
| **1 — Project foundation** | Local Python environment, organised project structure, stock configuration, initial Streamlit page, and beginner Windows instructions. | **Completed** |
| **2 — Daily research and monitoring data** | Frozen research snapshots, separate monitoring data, Nasdaq completed-session checks, shared validation/cleaning, price and volume charts, and protected manual refresh. | **Completed**; automated tests passed and the user completed manual visual checks. |
| **2.5 — Dashboard redesign** | An original dark stock-platform interface, clear latest-session summary cards, period controls, aligned charts, accessible secondary information, and improved refresh feedback, using the existing Streamlit application. | **Completed implementation**; its delivery recorded 144 passed tests and a remaining manual browser review. |
| **3 — Modelling data preparation** | Exactly ten causal technical features, strict next-session historical labels, chronological research partitions, three expanding training folds, reproducibility/audit artifacts and a monitoring-only indicator view. | **Implemented and verified**; 222 tests passed, real outputs reproduced byte for byte, and source datasets stayed unchanged. Browser visual review remains manual. |
| **4 — First working model** | Leakage-safe Logistic Regression/Random Forest, saved-fold tuning, validation selection, a guarded final test, versioned complete pipelines and actual daily dashboard predictions. | **Completed**; real model trained, selected, evaluated once, saved, reloaded and integrated. 329 regression tests and later prediction-placement/live-server checks passed. The user checked the corrected prediction panel. Weak results and the remaining scope of visual checks are recorded in [Stage 4 results](stage4-results.md). |
| **5 — Intraday monitoring** | Separate five-minute regular-session bars, active-view periodic refresh, provider/timezone/delay labels, bounded cache, failure retention and preserved completed-daily model inputs. | **Completed implementation and nonvisual verification.** Historical five-stock provider checks, 420-test full suite, 23 overlapping volume/UI checks and actual-server auto/Pause/inactive/fragment checks passed. All 184 current protected files matched at completion; original baseline revisions remain documented. Browser visual inspection remains manual. See [Stage 5 results](stage5-results.md). |
| **6 — Prediction explanations** | SHAP contributions for the fixed Logistic Regression, grouped Bullish/Bearish contribution display, original feature values, plain-language summaries, training-only background, reconstruction checks and limitations. | **Implemented and verified locally** (17 Nov 2026): AAPL, MSFT, AMZN, GOOGL and NVDA reconstruction passed, 216 protected files unchanged, 442-test full suite passed. Two manual checks remain: live Intraday with explanations, and historical/unavailable messages. See [Stage 6 results](stage6-results.md). |
| **7 — Prediction history and outcome tracking** | Stored predictions with generation time, input/target dates, model and data versions; duplicate prevention; history filters; outcomes attached only after the target session completes; recorded forecasts kept separate from retrospective calculations. | **Implemented and verified locally** (17 Nov 2026): 26 new tests, 468-test full suite, 1,095 retrospective and 5 recorded forecasts, 226 protected files unchanged. See [Stage 7 results](stage7-results.md). |
| **8 — AI assistant chatbox** | Chat UI with a server-side LLM connection grounded in verified dashboard data, predictions and explanations; handles missing data, errors and usage limits; protects keys. | **Implemented and verified locally** (17 Nov 2026): Gemini free tier with backup models, a facts packet, rules and a reviewed guide; fake-AI tests and the real-answer check are recorded in [Stage 8 results](stage8-results.md). |
| **9 — Wider stock coverage and usability** | Stock search, expanded monitoring list and watchlist; unsupported-symbol and short-history handling; navigation, loading and mobile improvements. Predictions stay restricted to the five evaluated stocks. | **Part A (all US stocks) implemented and verified locally** (18 Nov 2026): 5,878 searchable stocks, first-view downloads with limits and tidy-up, market/exchange/search sidebar, watchlist and overview; applied-model forecasts for every listed stock after a generalisation test (52.1% on 50 never-seen stocks), with an input-range warning; 550 tests. See [Stage 9 results](stage9-results.md). **Part B (Bursa Malaysia): planned.** |
| **10 — Full-system testing and evaluation** | End-to-end tests, refresh isolation, history, chat grounding, failures, security and performance; user acceptance testing; defect fixes; documented limitations. The locked research evaluation is preserved. | Planned |
| **11 — Deployment and final handover** | GitHub, pinned dependencies, hosting, secrets, persistent storage, data-use permissions, backup/recovery, user guide, report and demonstration. | Planned |

## Requirements that continue across stages

- Maintain a polished, readable, beginner-friendly stock-platform interface as features are added. Keep controls purposeful and preserve accessible stock selection, clear units, usable charts, and visible status information.
- Keep intraday monitoring separate from the completed daily inputs used by the prediction model. An unfinished intraday session must not silently replace a completed daily model observation.
- Do not present unimplemented capabilities as working features. Avoid inactive prediction, explanation, assistant, or trading controls that suggest functionality already exists.
- Preserve the distinction between the fixed research universe and the expandable dashboard list. Keep frozen research snapshots separate from refreshed operational monitoring data.
- Retain the existing validation, update locking, cooldown, previous-data retention, integrity checks, and research-snapshot protection when extending the system.
- Use only the versioned ten-feature whitelist as numerical model inputs, subject to the proposal's training/validation-only reduction procedure. Ticker is the sole categorical input. Keep dates, future prices, labels, row identifiers, support calculations and audit fields separate. Stage 4 fits preprocessing on relevant training rows only and restricts predictions to the five evaluated stocks.
- Preserve chronological boundaries and training-only expanding folds. Final-test outcomes must never guide feature formulas, selections, thresholds, split changes or tuning.
- Calculate indicators from full available past history, independently per ticker. Respect expected exchange sessions, reset state conservatively after gaps, and retain the 60-session minimum history requirement for future inference.
- Continue to distinguish adjusted daily historical prices from real-time/intraday quotes. State timestamps, timezones, source, freshness, and applicable live/delayed status clearly.
- Check provider usage and display permissions before public deployment or intentional data redistribution.

## Stage 2.5 boundary

Stage 2.5 reuses the current Python virtual environment, Streamlit app, saved monitoring data, stock configuration, and collection pipeline. It changes layout, theme, calculations for latest-session display, chart presentation, navigation, and documentation. It introduces no technical-indicator features, target labels, model training, intraday downloads, automatic polling, database implementation, AI assistant, remote repository, or deployment.

The full academic title stays in the dashboard's About section while the monitoring screen uses the concise heading **Market desk**. Summary cards refer to the latest stored completed session and stay independent of historical chart filtering. Calendar-confirmed consecutive-session comparisons, aligned period filters, clear refresh outcomes, and safe missing-data behaviour are required checks for this redesign.

## Stage 3 boundary

Stage 3 reads the explicitly selected validated 2016–2025 research snapshot and creates separate versioned outputs under `data/research_derived/`. It preserves frozen raw/cleaned research files and saved monitoring generations. The preparation records input/output checksums, exact numerical definitions, per-ticker eligibility/exclusion findings, date partitions and fold boundaries. The authoritative method and reproduction commands are in [stage3-methodology.md](stage3-methodology.md).

The indicator tab reuses those feature functions with the selected stock's monitoring history. It shows adjusted Close, optional SMA5/SMA20, RSI-14 and MACD with historical reference lines. Research/test labels are not browsable in the dashboard. Reference levels are not predictions or trading instructions.

Stage 3 itself produced no model, fitted scaler/imputer/encoder, feature-selection experiment or prediction signal. Stage 4 extends that fixed preparation as described below. Stage 3's derived versions remain unchanged.

## Stage 4 boundary

Stage 4 reads `data/research_derived/stage3_daily-ten-v1_56df41c9f9659bac/`, sourced from `research_20261029T131113911416Z_274351db`. It verifies the selected artifacts and saved purges/folds, tunes eight Logistic Regression and twenty seeded Random Forest settings within training, compares full and justified reduced feature sets on main validation and locks its decision before final test access. Both models use the same explicit numerical definitions and training-fitted imputation, scaling and ticker encoding.

The selected full pipeline is refitted on the exact saved training-plus-validation rows, evaluated once, saved with checksums/metadata and reloaded. The durable final-test guard prevents accidental repetition or further ordinary retuning after the evaluation is consumed. The saved model remains fixed when the dashboard starts or market data refreshes. The method and exact Windows commands are in [Stage 4 methodology](stage4-methodology.md); [Stage 4 results](stage4-results.md) records actual training/evaluation/integration evidence and completion status.

The dashboard adds direction, model-estimated probabilities, actual input/target exchange dates, generation time/timezone, model version and freshness, using the same Stage 3 feature functions on the latest valid completed daily row. Invalid/short latest history is unavailable; an expired target is historical/outdated. Saved research evaluation stays separate from the current probability and is never recomputed on page load. Results cover the five selected stocks, not arbitrary tickers or future conditions.

Stage 4 preserved the redesigned interface and collection/refresh safeguards. That stage introduced no intraday service, SHAP explanation, database-backed prediction history, AI chat, remote repository, push or deployment. Its completion required a real model trained, evaluated, saved, reloaded and integrated with verification evidence. Stage 5 keeps that evaluated model and its final-test guard fixed.

## Stage 5 boundary

Stage 5 implements the agreed initial periodic intraday view, using five-minute Yahoo/yfinance bars, a recent five-day provider request and 120-second eligible refresh checks. It covers regular Nasdaq sessions only, labels exact feed delay as unverified, and separates bar interval, refresh frequency and provider delay. New York session handling includes holidays, daylight saving and early closes.

Frozen research, completed daily monitoring and intraday observations retain three separate purposes and paths. Only `data/intraday/` receives intraday bar/cache/request-state writes. The previous Stage 4 model, selection lock, saved evaluation reports, daily feature inputs and prominent prediction panel are preserved. Intraday refreshes do not change daily prediction dates or probabilities, retrain the model, or rerun final evaluation.

The Intraday tab is explicitly active-aware. Auto-refresh starts off; manual refresh and the optional timer request only the selected ticker through shared locks, cooldowns and backoff. The timer runs in a scoped fragment so daily features/inference do not rerun on every tick. Leaving the view or pressing Pause stops future polling, and queued callbacks check current view/ticker before requesting or displaying data.

The separate cache keeps at most five available sessions in current and previous atomic envelopes per stock. Failures retain valid data with timestamps. Closed markets show the most recent available historical regular session and apply a bounded initial/final refresh policy rather than repeated unchanged downloads. Exact conventions, provider references and controls are documented in [Stage 5 methodology](stage5-methodology.md); actual access, test, checksum and running-server evidence belongs in [Stage 5 results](stage5-results.md). No user API key, account purchase or paid subscription is required for this initial adapter.

Completion requires actual provider access and meaningful isolated software checks; mocked tests alone do not establish a working real connection. Browser visual verification and any real open/closed-session checks not carried out must remain explicitly incomplete. Stage 5 adds no SHAP, database-backed prediction history, AI chat, trading execution, brokerage connection, GitHub upload or deployment.

## Later scope

Wider stock coverage, final system testing and deployment (Stages 9–11) remain later stages. SHAP explanations were added in Stage 6, prediction history in Stage 7 and the AI assistant in Stage 8. No later capability is started implicitly.
