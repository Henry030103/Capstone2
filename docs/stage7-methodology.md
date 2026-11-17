# Stage 7 methodology — prediction history and outcome tracking

Stage 7 keeps an auditable record of daily forecasts and compares them with what actually happened. It does not train, tune or replace the fixed Stage 4 model, and it never recomputes the locked final test.

## Storage

- One local SQLite database, `data/history/predictions.sqlite3` (excluded from Git with the rest of `data/`). The path can be overridden with the `CAPSTONE_HISTORY_DB` environment variable; tests always use a temporary database.
- All access goes through `src/history.py`, so the backend can later be replaced (for example by an external database for deployment) without changing the dashboard.
- A `schema_info` table records the layout version (`1`); an unknown version fails closed.
- SQLite's built-in locking with a 10-second busy timeout and `INSERT OR IGNORE` let two browser sessions save at the same time without duplicates or errors.

## Table `predictions` (append-only)

Each row stores: kind, ticker, input and target exchange dates, label and direction, Bullish/Bearish probabilities, model version and revision, monitoring data revision, the exact ten input values as JSON, generation and save times (UTC), and the target session's official open and close times.

- **Unique key:** ticker + input date + target date + model version + kind. Streamlit reruns therefore cannot create duplicates; the **first** saved forecast for a day is kept, even if a later data refresh slightly revises the input row.
- **Append-only:** database triggers abort every `UPDATE` or `DELETE`.
- Before saving, the forecast is validated: one of the five evaluated stocks; target date is the exchange session after the input date; probabilities finite, within 0–1 and summing to 1; direction consistent with the 0.50 threshold; generated after the input session closed and not in the future; finite input values for the same stock.

## Two kinds, never mixed

**Recorded** — a genuine forward record. It is accepted only if it is saved **before the target session opens**, using the Nasdaq calendar's official open time (daylight saving and holidays included). This is stricter than "before the close": a forecast saved during the target session could already reflect part of that day. Forecasts viewed after the open are shown normally but are not stored, and the panel says why.

**Retrospective** — calculated afterwards from saved monitoring history by `python -m src.history backfill`:

- only input dates strictly after the locked research period (the later of the final test's target and feature end, read from the model metadata: 31 Dec 2025);
- only rows passing the same Stage 3 eligibility (60 consecutive valid sessions, finite features);
- only targets whose session has already completed, so a retrospective row can never overlap the live forecast;
- the same saved pipeline and `infer_from_row` as the dashboard.

Retrospective rows use today's adjusted prices rather than the data as it existed on each day, and were never shown to anyone in advance. They are extra out-of-sample evidence, not a replacement for the locked final test. Summaries refuse to combine the two kinds.

## Table `outcomes` (separate, final once written)

An outcome is attached only when the target session has closed (by the official close time) **and** the saved daily data contains that session.

- Same rule as the Stage 3 labels: target close above input close → Bullish (1); below → Bearish (0).
- Both closes are taken from the **same** saved data generation, so later dividend adjustments, which rescale past prices together, do not distort the comparison. The resolving generation is recorded.
- Equal closes, invalid prices, or a target session missing from data that already extends past it → `unresolvable` with a reason; nothing is guessed. If the data simply has not been refreshed yet, the forecast stays `pending`.
- Outcomes are also protected by triggers; a later data revision cannot rewrite them.

## Summary measures

For one kind at a time: counts of pending, scored, correct, incorrect and unresolvable forecasts; model accuracy, Macro F1 and balanced accuracy; and the Stage 4 **previous-direction baseline** (feature-date `return_1d ≥ 0` → Bullish) on exactly the same scored rows.

## When saving happens

- **Dashboard:** when a current forecast is shown in the Next-trading-day prediction panel, it is saved once and a short note confirms it. Any history failure shows a short note only; the forecast is never hidden.
- **Signal history tab:** opening it resolves the selected stock's pending outcomes from the current saved data.
- **Commands** (project root, project interpreter):
  - `python -m src.history record` — save current forecasts for all five stocks (useful with Windows Task Scheduler so days are not missed).
  - `python -m src.history resolve` — attach outcomes.
  - `python -m src.history backfill` — calculate retrospective forecasts.
  - `python -m src.history summary` — print both summaries separately.
  - `python -m src.verify_stage7` — run backfill, resolve, record and summary with a protected-file hash check and a timestamped report.

Forecasts are only recorded when the app or the `record` command runs. On a host that sleeps, some days may be missing; that is a coverage gap, not a data error.
