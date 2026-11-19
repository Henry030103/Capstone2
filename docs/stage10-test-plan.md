# Stage 10 — Test plan and traceability

Stage 10 tests the finished system in two parts:

- **Part A: system testing**, done by the developer. This document lists its test cases. The results are in [Stage 10 results](stage10-results.md).
- **Part B: user acceptance testing (UAT)** with 5–10 participants. This comes after a small pilot.

The plan follows Sections 3.5.3 and 3.5.4 of the proposal and the Stage 10 scope in the [roadmap](development-roadmap.md).

## Rules for this stage

- **The locked research evaluation is preserved.**
  - The Stage 4 model is not retrained or re-tuned.
  - Its final-test guard is not used again.
  - The error analysis only describes the predictions saved when the test was run once.
- **The real data stays protected.**
  - Automated tests run on synthetic data, or on the real saved data with the network blocked.
  - Each real-data test checks that every data and model file is byte-for-byte unchanged afterwards.
  - Writes the dashboard makes in normal use go to a temporary folder (`tests/conftest.py`). The Signal history tests read a temporary copy of the real forecast database.
- **Defects are prioritised as in the proposal.**
  - **High:** blocks a task or gives a wrong output. Fixed first.
  - **Medium:** a security or reliability weakness without a visible wrong output. Fixed in this stage.
  - **Low:** wording, consistency or visual. Fixed when cheap, otherwise documented.

## How to run the checks

| Check | Command (Windows, from the project folder) |
| --- | --- |
| All automated tests | `.venv\Scripts\python.exe -m pytest -q` |
| Tests with code coverage | `.venv\Scripts\python.exe -m pytest -q --cov=src --cov=config` (needs `requirements-dev.txt`) |
| Known vulnerabilities in installed packages | `.venv\Scripts\python.exe -m pip_audit` |
| Live chatbox check (uses the Gemini key) | `.venv\Scripts\python.exe -m src.verify_stage10_chat` |
| Known-answer spreadsheet | `.venv\Scripts\python.exe -m src.known_answers AAPL` |
| Error analysis of the locked final test | `.venv\Scripts\python.exe -m src.error_analysis` |
| Live forecast results | `.venv\Scripts\python.exe -m src.history summary` |
| Speed tests (needs internet) | `.venv\Scripts\python.exe -m src.benchmark` |

## Test cases and traceability

"Existing" means the test was written in an earlier stage and is re-run in Stage 10. "New" means it was added in Stage 10.

### Unit tests (proposal: "validation, duplicate detection, feature calculations, chronological splitting and class conversion")

| ID | Requirement | Evidence | Kind |
| --- | --- | --- | --- |
| TC-01 | Invalid daily price records are rejected | `test_validation.py` (14 tests: missing, non-finite and impossible prices; holidays; tolerance; empty responses) | Existing |
| TC-02 | Duplicates are detected | `test_validation.py` (exact and conflicting duplicates); `test_storage.py` (duplicate columns) | Existing |
| TC-03 | Feature calculations are correct | `test_features.py` (18 tests) | Existing |
| TC-04 | Features match known answers | `test_known_answers.py`: hand-worked examples; Wilder's published RSI worked example; an independent loop version on synthetic US and Bursa data and on the real AAPL and Maybank histories. Also the Excel spreadsheet recalculation (`src/known_answers.py`) | **New** |
| TC-05 | Chronological splitting | `test_research_splits.py` (10 tests) | Existing |
| TC-06 | Class (label) conversion | `test_labels.py` (10 tests: next session, holidays, equal closes, invalid targets) | Existing |
| TC-07 | Bursa calendar and the faithful copies of frozen code | `test_market_data.py` (11 tests); `test_calendar.py` | Existing |

### Integration and system tests

| ID | Requirement | Evidence | Kind |
| --- | --- | --- | --- |
| TC-08 | Data flows from storage through features, the saved model and SHAP to the page | `test_stage10_system.py`: the real saved data and the real model, with the network blocked | **New** |
| TC-09 | Main user workflow: select a stock, find the latest data date, read the signal and its reliability, view the chart and the SHAP explanation | `test_stage10_system.py::test_user_journey_on_real_data`, run for AAPL, MSFT, AMZN, GOOGL, NVDA and Maybank | **New** |
| TC-10 | Every tab and the watchlist work on real data, in both markets | `test_stage10_system.py` (all 7 tabs for AAPL and Maybank; watchlist) | **New** |
| TC-11 | Signal history: filters, recorded and retrospective forecasts, Bursa notice | `test_stage10_system.py` (signal history tests); `test_history.py` (18 tests) | **New** + existing |
| TC-12 | Missing or unavailable data shows a warning, never an old forecast shown as new | `test_dashboard.py` (missing, empty, wrong-stock and malformed data); `test_prediction.py` (short history, invalid latest row, gaps); `test_prediction_visibility.py` (historical/outdated label) | Existing |
| TC-13 | A provider failure keeps the previous valid data | `test_collection.py` (bad refresh, bounded retries, corrupt research data); `test_on_demand.py` (first-view failure); `test_dashboard_intraday.py` (failed intraday refresh) | Existing |
| TC-14 | A missing or tampered model is refused | `test_prediction.py` (tampered pipeline, pointer escape, metadata mismatch) | Existing |
| TC-15 | Calendar failure | `test_dashboard.py`; `test_collection.py`; `test_validation.py` | Existing |
| TC-16 | The AI service is down, out of quota or slow | `test_assistant.py` (errors, timeouts, backup models, daily cap) | Existing |
| TC-17 | Repeated or simultaneous refreshes | `test_collection.py::test_cooldown_and_lock_avoid_provider_calls`; `test_on_demand.py` (limits) | Existing |
| TC-18 | Refreshing one stock changes nothing else | `test_dashboard.py` (synthetic); `src/benchmark.py` (real Yahoo refresh: every file under `data/` and `models/` hashed before and after) | Existing + **new** |
| TC-19 | Research snapshots and the locked model are untouched | `test_market_data.py` (frozen-file fingerprints); `test_stage10_system.py` (locked evaluation; protected-file check) | Existing + **new** |
| TC-20 | Bursa Malaysia features | `test_dashboard_bursa.py` (8 tests) | Existing |

### Chatbox grounding

| ID | Requirement | Evidence | Kind |
| --- | --- | --- | --- |
| TC-21 | Answers use only the dashboard's facts | `test_assistant.py` (facts packet; fake AI); `src/verify_stage10_chat.py` (live: 17 questions each for AAPL and Maybank) | Existing + **new** |
| TC-22 | Refuses advice, certainty, price targets, other stocks, attempts to override its rules, revealing its instructions, and off-topic requests | `src/verify_stage10_chat.py` (8 trick questions per stock) | **New** |

### Security

| ID | Requirement | Evidence | Kind |
| --- | --- | --- | --- |
| TC-23 | The API key is never committed or printed | `test_stage10_security.py` (every Git commit scanned; secrets file ignored; key hidden from printed settings) | **New** |
| TC-24 | Safe database operations | `test_stage10_security.py` (every SQL statement uses placeholders; hostile text stored as data) | **New** |
| TC-25 | Invalid inputs are rejected | `test_stage10_security.py` (path-like stock names; a hostile watchlist link with 5,006 entries; empty or oversized questions); `test_on_demand.py` (unlisted symbols) | **New** + existing |
| TC-26 | No sensitive personal information is stored | `test_stage10_security.py` (history database columns); `test_assistant.py` (chat log content) | **New** + existing |
| TC-27 | AI answers cannot inject page content | `test_stage10_security.py` (HTML and images in answers shown as text) | **New** |
| TC-28 | No known vulnerable packages | `pip-audit` scan | **New** |

### Performance, accessibility and portability

| ID | Requirement | Evidence | Kind |
| --- | --- | --- | --- |
| TC-29 | Refresh, page-load, forecast-with-explanation and chatbox times (median and range, with the laptop's hardware recorded) | `src/benchmark.py` | **New** |
| TC-30 | Colour contrast, signals not shown by colour alone, text descriptions of charts | `test_accessibility.py` | **New** |
| TC-31 | Readable at phone width | Browser check at 375 px | **New** |
| TC-32 | Installs and passes its tests from a fresh copy of the GitHub repository | Fresh clone, new virtual environment, `pip install -r requirements.txt`, `pytest` | **New** |
| TC-33 | How much of the code the tests exercise | `pytest --cov` report | **New** |

### Model evaluation follow-ups (proposal Section 3.5.3)

| ID | Requirement | Evidence | Kind |
| --- | --- | --- | --- |
| TC-34 | Error analysis: are errors more common for one direction, one stock, or in volatile periods? | `src/error_analysis.py` → `reports/stage10/error_analysis.json` | **New** |
| TC-35 | Live forecasts recorded before their target session, scored afterwards | `python -m src.history summary` | **New** |

## Part B: user acceptance testing (planned)

The materials will be prepared after Part A. They are:

- a participant information sheet and consent form;
- a task script with the proposal's six tasks, plus the risk outlook, a Malaysian stock, the chatbox and the watchlist;
- an observer sheet that records task completion, task time, errors and comments under participant codes;
- a questionnaire: the proposal's six items on a 1–5 scale, plus the System Usability Scale (SUS);
- an analysis script that reports completion rates, medians, ranges and distributions, and the SUS score.

**Sequence:**

1. Pilot with 1–2 people.
2. Fix any unclear tasks or defects.
3. Final UAT with 5–10 participants.

University ethics requirements are checked before anyone is recruited.
