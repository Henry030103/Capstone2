# Stage 7 results — implemented and verified locally

## Software checks (17 November 2026)

- New Stage 7 tests (`tests/test_history.py`): **26 passed**. They cover duplicate prevention and persistence, refusal after the target opens, early-close and daylight-saving session times, invalid forecast rejection, append-only triggers, outcome timing, the Stage 3 label rule (correct, incorrect, equal close), missing target sessions, final outcomes, retrospective boundaries, separate summaries, baseline comparison, corrupt databases, and the panel still showing a forecast when history fails.
- Full regression suite: **468 passed** (442 before Stage 7 + 26 new), with upstream market-calendar deprecation warnings only.
- `tests/conftest.py` redirects every test to a temporary database, so tests never write to the real history.

## Real-data verification

`python -m src.verify_stage7` → status **passed**, report `reports/stage7_20261117T104302041696Z/verification.json`.

- Retrospective backfill: **219 forecasts per stock, 1,095 total**. Input dates 2026-01-02 to 2026-11-13, targets up to 2026-11-16. All resolved; none unresolvable.
- Recorded: **5 genuine forecasts** (input 2026-11-16 → target 2026-11-17) saved between 10:49:24 and 10:49:34 UTC on 17 November (05:49 New York), before that day's 09:30 US open. They are pending until the session closes and data is refreshed.
- Protected files: all **226** data/model files outside `data/history/` unchanged.
- No training or final evaluation was invoked.

## Retrospective post-research results

These rows are calculated afterwards and are labelled retrospective everywhere. They do not replace the locked final test (Macro F1 0.499).

| Scope | Scored | Model accuracy | Model Macro F1 | Previous-direction baseline accuracy |
| --- | ---: | ---: | ---: | ---: |
| All five stocks | 1,095 | 0.509 | 0.509 | 0.496 |
| AAPL | 219 | 0.493 | 0.481 | 0.443 |
| MSFT | 219 | 0.489 | 0.489 | 0.498 |
| AMZN | 219 | 0.543 | 0.543 | 0.516 |
| GOOGL | 219 | 0.498 | 0.498 | 0.493 |
| NVDA | 219 | 0.521 | 0.504 | 0.530 |

The post-research period agrees with the locked research evaluation: performance is near chance and only marginally above the trivial baseline overall, with mixed per-stock results. This is reported as a finding, not hidden.

## Dashboard check

A separate preview server (port 8502) showed:

- the panel note "Already recorded in Signal history";
- the new **Signal history** tab with stock, forecast-type and status filters, and separate recorded/retrospective summaries with the baseline;
- the table: input/target dates, predicted vs actual direction, probability, status and save time in Asia/Kuala_Lumpur.

Two presentation fixes followed: singular "1 forecast" and probabilities shown to one decimal, matching the panel.

## Remaining

- The browser check above was performed by Claude in the preview pane. Your own visual check in the normal app is still recommended.
- The first recorded outcomes appear after 17 November's session closes and market data is refreshed.
- Scheduled daily recording (Windows Task Scheduler) is optional and not configured.
- Persistence on a hosted deployment is deferred to the deployment trial (Stage 11, option B).
