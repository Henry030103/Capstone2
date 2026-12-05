# StockInsight: handover and maintenance guide

This guide is for whoever runs, maintains or extends StockInsight after the developer: a supervisor, examiner or future student. It explains how the system fits together, the routine jobs, and how to fix the usual problems. For how to *use* the dashboard, see the [user guide](user-guide.md).

All commands run in **PowerShell** from the project folder (`C:\Final Year Project\Capstone 2`) and use the project's own Python, `.venv\Scripts\python.exe`.

Written for release `v1.0` (Stage 11, November 2026) and updated on 29 November 2026 for Stage 12: the redesigned stock page, company information and financials, and the optional accounts and My desk features.

## Contents

1. [What is where](#1-what-is-where)
2. [Setting up on a new computer](#2-setting-up-on-a-new-computer)
3. [Starting and stopping the dashboard](#3-starting-and-stopping-the-dashboard)
4. [Rules that must not be broken](#4-rules-that-must-not-be-broken)
5. [Routine jobs](#5-routine-jobs)
6. [The online copy (Streamlit Community Cloud)](#6-the-online-copy-streamlit-community-cloud)
7. [The Gemini key and assistant settings](#7-the-gemini-key-and-assistant-settings)
8. [Backup and restore](#8-backup-and-restore)
9. [Testing](#9-testing)
10. [Common changes](#10-common-changes)
11. [Troubleshooting](#11-troubleshooting)
12. [Known issues and limitations](#12-known-issues-and-limitations)
13. [Where to find more detail](#13-where-to-find-more-detail)
14. [Optional accounts (login) and My desk](#14-optional-accounts-login-and-my-desk)
15. [Outside services the page depends on](#15-outside-services-the-page-depends-on)

## 1. What is where

### How the parts fit together

```text
Yahoo Finance (yfinance) ──► src/collection.py ──► data/monitoring/<stock>/ (validated, versioned)
Nasdaq Trader / Yahoo screener ──► src/universe.py ──► data/universe/ (stock lists)
                                                          │
saved model (models/) ──► src/prediction + explanations ──┤
                                                          ▼
                        app.py ──► src/dashboard.py (Streamlit page and tabs)
                                                          │
                     data/history/predictions.sqlite3 ◄───┤ (forecast record)
                     Google Gemini (free tier) ◄──────────┤ (assistant, facts only)
Yahoo Finance profile + statements ──► src/company_profile.py, src/company_financials.py
        (company info, key stats, financial charts; descriptive only, cached 30 days)
Google favicon service ◄── the viewer's browser (company logo image)
Supabase (optional, off by default) ◄── src/accounts.py (sign in, watchlist, My desk data)
```

### Folders

| Folder or file | What it holds | On GitHub? |
| --- | --- | --- |
| `app.py` | Entry point: `streamlit run app.py` | Yes |
| `src/` | All program code. `dashboard*.py` files are the screen; the others do the work | Yes |
| `config/` | Settings: stocks, markets, calendars, model and feature definitions, UAT tasks | Yes |
| `models/` | The saved Stage 4 model (`stage4_daily-v1_68147cd646af7d04`), the pointer `active.json`, the final-test guard and the packaged SHAP background | Yes |
| `deploy/history_snapshot.sqlite3` | Copy of the forecast history, used to seed the online copy | Yes |
| `reference/` | Offline fallback copies of the stock lists | Yes |
| `docs/` | Methods, results for every stage, guides, UAT forms | Yes |
| `reports/` | Saved evaluation and test reports | Yes |
| `tests/` | About 900 automated tests | Yes |
| `scripts/daily_job.cmd` | Wrapper used by the Windows scheduled task | Yes |
| `data/` | All downloaded prices, research snapshots, forecast history, logs, and the saved company profiles and financials (`data/universe/company/`) | **No** (too large; Yahoo terms) |
| `.streamlit/secrets.toml` | The Gemini key | **No, never** |
| `.venv/` | The installed Python packages | No |

### The main code files

| File | Job |
| --- | --- |
| `src/dashboard.py` | Page layout, sidebar, stock selector, tabs |
| `src/collection.py` | Downloads, validates and saves daily history; the Refresh button |
| `src/on_demand.py` | First-view downloads for any stock, limits, tidy-up of unused data |
| `src/universe.py` | US and Bursa stock lists |
| `src/markets.py`, `config/bursa_calendar.py` | Trading calendars, market hours, Bursa holiday corrections |
| `src/dashboard_prediction.py`, `src/dashboard_risk.py` | The direction forecast and risk outlook panels |
| `src/explanations.py` | "Why this prediction?" (SHAP) |
| `src/history.py` | Forecast record: record, resolve, backfill, summary, snapshot |
| `src/assistant.py`, `src/dashboard_assistant.py` | The chat assistant: facts packet, rules, Gemini calls, limits |
| `src/daily_job.py` | The daily recording job |
| `src/backup.py` | Backup and restore of `data/` |
| `src/dashboard_theme.py` | The grey and white palette (`PALETTE`) and all page styling. Contrast is checked by `tests/test_accessibility.py` |
| `src/dashboard_periods.py` | The period tiles (1 day to all time) |
| `src/dashboard_gauges.py` | The three dials (risk, direction, indicator summary) as images, and the indicator tally |
| `src/dashboard_facts.py` | The Key facts card (sentences worked out from saved prices) |
| `src/company_profile.py`, `src/dashboard_company.py` | Company info and key stats from Yahoo, the logo address, the formatting |
| `src/company_financials.py`, `src/dashboard_financials.py` | Income statements, the waterfall steps, the two financial charts |
| `src/accounts.py`, `src/dashboard_account.py` | Optional Supabase accounts and the sidebar panel (section 14) |
| `src/desk.py`, `src/dashboard_desk.py` | My desk: alerts, what changed, your-call scorecard, notes |

## 2. Setting up on a new computer

1. Install **Python 3.13 (64-bit)** from python.org and **Git**.
2. Clone into a **short path** (Windows path-length limit; see Troubleshooting):

   ```powershell
   git clone https://github.com/Henry030103/Capstone2.git "C:\Capstone2"
   ```

   The repository is private; you need to be added as a collaborator.
3. Create the environment and install the pinned packages:

   ```powershell
   py -3.13 -m venv .venv
   ```

   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

   For testing tools too: `.venv\Scripts\python.exe -m pip install -r requirements-dev.txt`.
4. (Optional) Add the Gemini key, see [section 7](#7-the-gemini-key-and-assistant-settings).
5. (Optional) Restore the latest data backup, see [section 8](#8-backup-and-restore). Without it, the dashboard still works: it downloads each stock the first time it is opened. Signal history then starts from the snapshot in `deploy/`.
6. Start the dashboard (section 3) and open Apple to check.

A fresh clone was tested in Stage 10: all tests passed and the model loaded with its checksums intact.

## 3. Starting and stopping the dashboard

```powershell
.venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
```

Open **http://127.0.0.1:8501**. Keep the terminal open; press **Ctrl+C** in it to stop. If port 8501 is busy, use another, for example `--server.port 8502`.

## 4. Rules that must not be broken

These protect the validity of the research results. Breaking them silently invalidates the evaluation reported in the dissertation.

1. **Do not edit the frozen research modules.** Their SHA-256 fingerprints are recorded in Stage 3 (`VERSIONED_MODULES` in `src/prepare_research.py`): `src/features.py`, `src/labels.py`, `src/research_splits.py`, `src/prepare_research.py`, `src/market_calendar.py`, `src/validation.py`, `src/storage.py` and `config/features.py`. A change makes the saved research data fail its checks. If behaviour must change, add a separate, tested copy (as Stage 9 did for Bursa).
2. **Do not retrain or replace the model, and never re-run the final test.** `models/stage4_final_test_guard.json` records that the locked test was run once. The model files are checked by SHA-256 when loaded.
3. **Do not change line endings of model files.** `.gitattributes` keeps `models/**` as binary. Removing that rule broke forecasts on fresh clones (defect D-08).
4. **Never commit the key or `data/`.** Both are in `.gitignore`. Before pushing, `git status` should never list `.streamlit/secrets.toml` or anything under `data/`.
5. **Keep the online app private.** Yahoo's data is for personal use; "Make this app public" must stay off.
6. **The forecast history is append-only.** Never edit or delete rows in `predictions.sqlite3`; forecasts are saved before their target day and outcomes are added only after it.
7. **Company information, key stats and financials are descriptive only.** Never feed them into the model, the risk outlook or the assistant's facts, and never present a missing figure as zero or estimate it.
8. **Do not add downloads of price data.** The data-use statement says nothing is offered for download (Yahoo terms). The stylesheet hides Streamlit's *Download as CSV* table button everywhere (`src/dashboard_theme.py`, tested in `tests/test_dashboard_theme.py`); keep it that way and do not add `st.download_button` for Yahoo-derived data.
9. **Accounts stay off unless the privacy and ethics checks are done.** Never put the Supabase `service_role` key anywhere in this project; only the public anon key is used. The notes box must keep its "do not enter personal information" warning.
10. **Never describe the direction needle as confidence.** It shows direction only; model scores were not more accurate when higher.

## 5. Routine jobs

### Daily (automatic): record forecasts

The Windows scheduled task **"Capstone2 daily forecasts"** runs `scripts\daily_job.cmd` on **weekdays at 7:00 pm** Malaysia time (after the US close, before the next US open). It:

1. refreshes the five evaluated stocks;
2. scores earlier forecasts whose target day has finished;
3. records forecasts for the next session.

If the laptop was off at 7 pm, it runs when the laptop is next on. To run it by hand:

```powershell
.venv\Scripts\python.exe -m src.daily_job
```

**Check it worked:** the last line of `data\logs\daily_job.jsonl` shows each stock's result, and `data\logs\daily_job.out` holds any error text. Or see the live record:

```powershell
.venv\Scripts\python.exe -m src.history summary
```

To pause or remove the job: Start menu → **Task Scheduler** → Task Scheduler Library → "Capstone2 daily forecasts" → Disable or Delete.

### Before a demonstration

Run `.venv\Scripts\python.exe -m src.demo_check --online` and follow the [demo script](demo-script.md).

### Weekly: back up the data

```powershell
.venv\Scripts\python.exe -m src.backup create
```

Then copy the new zip from `Documents\Capstone2 backups` to a USB drive or cloud storage. See section 8.

### When you want the online Signal history updated

```powershell
.venv\Scripts\python.exe -m src.history snapshot
```

Then commit and push `deploy/history_snapshot.sqlite3`, and in Streamlit choose **Manage app → Reboot app**. The online copy only reads the snapshot when it has no history of its own, which is true after every reboot.

### Monthly or as needed: refresh the stock lists

The lists of US and Bursa stocks are updated automatically about once a day when the dashboard is used. To force it:

```powershell
.venv\Scripts\python.exe -m src.universe
```

### Once a year: Bursa holidays

`config/bursa_calendar.py` corrects the exchange calendar library for Malaysian holidays it misses. **Dates after 2026 come from the library alone.** When Bursa Malaysia publishes its 2027 trading calendar, compare its holidays with the library's, add any missing closures to `EXTRA_HOLIDAYS` (or wrongly listed holidays to `EXTRA_SESSIONS`), update `CHECKED_ON`, and run the tests. This file is not frozen.

## 6. The online copy (Streamlit Community Cloud)

| Item | Value |
| --- | --- |
| Address | `https://capstone2-stockmarketdesk.streamlit.app` |
| Source | GitHub `Henry030103/Capstone2`, branch `main`, file `app.py`, Python 3.13 |
| Access | Private, invite-only |
| Dashboard | share.streamlit.io, signed in with the developer's account |

- **Updating:** every push to `main` updates the app automatically within a minute or two.
- **Inviting a viewer:** open the app → **Share** (top right) → enter their email → Invite. They sign in with that email.
- **Sleeping:** an app with no visitors for 12 hours goes to sleep. The first visitor sees a "wake up" button; it starts again in about a minute.
- **Files do not last.** Downloaded prices and any forecasts recorded online disappear when the app restarts. The laptop holds the authoritative record.
- **Logs and restart:** in the app, open **Manage app** (bottom right) to see the log and choose **Reboot app**.
- **Memory:** peak use measured at about 300 MB, within the free limit (about 1 GB).

## 7. The Gemini key and assistant settings

The assistant needs a Google Gemini API key (free tier, from Google AI Studio). **The key is a password: never paste it into chat, code, documents or commits.**

- **Laptop:** the file `.streamlit/secrets.toml` holds one line, `GEMINI_API_KEY = "..."`. Restart the dashboard after changing it.
- **Online:** Manage app → **Settings → Secrets**, the same line. Save; the app restarts.

**To replace (rotate) the key:** create a new key in Google AI Studio → update both places above → check the assistant answers → **delete the old key** in AI Studio.

Optional settings, in the same secrets file or as environment variables:

| Setting | Default | Meaning |
| --- | --- | --- |
| `ASSISTANT_MODEL` | `gemini-3.8-flash` | Main model |
| `ASSISTANT_FALLBACK_MODELS` | `gemini-3.5-flash-lite, gemini-3.1-flash-lite` | Used when the main model is busy or out of quota |
| `ASSISTANT_SESSION_LIMIT` | 20 | Questions per visit |
| `ASSISTANT_DAILY_LIMIT` | 200 | Questions per day for the whole copy |
| `ASSISTANT_LOG_CHATS` | off | Saves questions and answers to `data/assistant/chat_log.jsonl`. Turn on **only** for UAT sessions with consent |

If Google retires a model name, the assistant moves to the fallbacks automatically. To change models, set `ASSISTANT_MODEL` and run `python -m src.verify_stage10_chat` to re-check answer quality.

Without a key, the chat panel shows set-up steps and everything else works.

## 8. Backup and restore

`data/` is not on GitHub, so it needs its own backup.

| Command | What it does |
| --- | --- |
| `python -m src.backup create [--to FOLDER]` | Zips `data/` with a SHA-256 manifest, then re-reads and checks the zip. Default folder: `Documents\Capstone2 backups`. Secrets are never included. |
| `python -m src.backup verify <zip>` | Checks a backup against its manifest. |
| `python -m src.backup restore <zip>` | Checks the backup, then restores into an empty or missing `data/` folder only. |
| `python -m src.backup restore <zip> --replace` | Renames the current `data/` to `data.before-restore-<time>` (kept, never deleted), then restores. |

(Prefix each with `.venv\Scripts\python.exe -m` instead of `python -m`.)

Keep at least one recent copy **off the laptop**.

## 9. Testing

Run the whole suite (about 4 minutes, ~900 tests):

```powershell
.venv\Scripts\python.exe -m pytest -q
```

The tests use temporary folders and fake downloads; they never contact Yahoo or touch `data/`. A guard in `tests/conftest.py` fails any test that tries.

Other checks:

| Command | Checks |
| --- | --- |
| `python -m src.demo_check [--online]` | Readiness before a demonstration: model, saved prices, forecast and explanation, history, daily job, backup, key (never shown), snapshot, and optionally the online app. Reads only |
| `python -m src.cold_start_check` | Starts the app on an empty temporary data folder and downloads real data, as a host would (needs internet) |
| `python -m src.verify_stage10_chat` | 36 live questions to the assistant, including 16 trick questions (needs the key) |
| `python -m src.benchmark` | Page and forecast timings |
| `python -m pip_audit -r requirements.txt` | Known security problems in packages |

Run the full suite after **any** change, and before every push.

## 10. Common changes

| Change | How |
| --- | --- |
| Add a stock to the default list | Any listed US or Bursa stock already works through search. To add one to the configured list, add it to `DASHBOARD_STOCKS` in `config/stocks.py` (never `RESEARCH_STOCKS`). |
| Change wording on the page | Edit the relevant `src/dashboard_*.py` file. Many tests check wording; update them in the same change. |
| Update a package | Change its pinned version in `requirements.txt`, reinstall, run all tests and `pip_audit`, then check that a Linux build exists for Python 3.13 before pushing (the online host runs Linux). |
| Change the Refresh cooldown or download limits | `REFRESH_COOLDOWN_SECONDS` in `config/datasets.py`; `SESSION_NEW_PER_HOUR`, `DAILY_NEW_LIMIT` and `UNUSED_DAYS` in `src/on_demand.py`. |
| Use a different data folder | Set the environment variable `CAPSTONE_DATA_ROOT` to the folder before starting. |
| Rebuild the packaged SHAP background | Only if the model changes (it should not): `python -m src.explanations package`. |
| Regenerate UAT forms | `python -m src.uat_materials` (texts in `config/uat.py`). |
| Analyse UAT results | `python -m src.uat_analysis data\uat\uat_results.xlsx` |

## 11. Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `pip install` fails with a very long path | Windows' 260-character limit. Clone into a short folder such as `C:\Capstone2`, or enable long paths, then reinstall. |
| Every forecast says the model failed its checksum | Model files changed, usually line endings. Check `.gitattributes` still has `models/** -text`, then `git checkout -- models`. |
| "No saved monitoring dataset" and the download fails | Yahoo is unreachable or limiting requests. Wait and press Refresh. Check internet access. |
| "Saved data needs a refresh" every day | The daily job is not running. Check Task Scheduler and `data\logs\daily_job.out`. |
| A Bursa stock is marked stale on a Malaysian holiday, or a holiday counts as missing | The holiday is not in the calendar. Add it to `config/bursa_calendar.py` (section 5). |
| Assistant: "API key was rejected" | The key was deleted or mistyped. Replace it (section 7). |
| Assistant: busy or quota messages | The free tier is limited per minute and per day. Wait, or try the next day. |
| Online app shows an error after a push | Manage app → read the log. Usually a package without a Linux build, or a test that was not run. Revert the commit if needed. |
| Online app "Not found" or sign-in loop | Sign in with the invited email; check the app still exists in share.streamlit.io. |
| The company logo does not appear (a circle with the ticker shows) | The logo service or the company's website address is unavailable. Harmless; see section 15. |
| Company info, key stats or Financials say "Not available" | Yahoo did not return a profile or statements (rate limit, no data for this stock, or no internet). Saved copies last 30 days in `data/universe/company/`; delete the stock's `.json` files there to force a fresh fetch. |
| No Account box in the sidebar | Accounts are off. Check `AUTH_ENABLED`, `SUPABASE_URL` and `SUPABASE_ANON_KEY` in the secrets (section 14). |
| Sign in says the account service did not answer | Supabase is unreachable or the project is paused (free projects pause when unused). Open the Supabase dashboard and restore the project. |
| Confirmation emails do not arrive | Supabase's built-in email sender allows only a few emails an hour. Use your own SMTP settings, wait, or create and auto-confirm users by hand (section 14). |
| Restored data but Signal history is empty | Check `data/history/predictions.sqlite3` exists; if not, restore again or seed from `deploy/` by deleting the empty file. |

## 12. Known issues and limitations

- **Technical indicators** first opens in about 9 seconds per stock, because it uses the frozen Stage 3 feature code (Low; see Stage 11 results).
- **Direction forecasts** are near chance (about 50–53% correct). The risk outlook is the more reliable signal.
- **Intraday** feed delay is not verified; it is not a real-time feed.
- **Yahoo Finance** is unofficial and for personal use only. A public or commercial release needs a licensed data provider.
- **Online files** reset on restart; the laptop is the authoritative record.
- **Gemini free tier** questions may be read by Google; users are told not to type personal information.
- **Bursa holidays** after 2026 are not yet checked against Bursa's official calendar.
- **Company data from Yahoo** (profile, key stats, income statements) is unofficial, can be delayed, and is often missing for Malaysian stocks. Founding year and listing date are not shown because Yahoo does not supply them reliably.
- **Logos** come from Google's public favicon service, so they are small icons, not official logos, and the viewer's browser contacts Google to load them.
- **The indicator summary rules** (price against averages, RSI below 30 or above 70, MACD sign, 5-day momentum) are descriptive choices of this project, not part of the tested research.
- **Accounts (login)** were built and tested against an in-memory fake of Supabase. They are not proven against the real service until the setup in `docs/login-setup.md` section 4 has been done. A browser refresh signs a user out by design.
- **Alerts** on My desk appear only when someone opens the page; nothing is emailed.

## 13. Where to find more detail

| Topic | Document |
| --- | --- |
| Overall plan and stage status | [Development roadmap](development-roadmap.md) |
| Data, features and labels | [Stage 2](stage2-methodology.md) and [Stage 3](stage3-methodology.md) methodology |
| Model training and the locked test | [Stage 4 methodology](stage4-methodology.md) and [results](stage4-results.md) |
| Intraday, explanations, history, assistant | Stage [5](stage5-methodology.md), [6](stage6-methodology.md), [7](stage7-methodology.md), [8](stage8-methodology.md) methodology |
| All stocks, risk outlook, Bursa | [Stage 9](stage9-methodology.md), [risk outlook results](risk-outlook-results.md), [Bursa results](stage9-partb-results.md) |
| Testing | [Stage 10 test plan](stage10-test-plan.md) and [results](stage10-results.md) |
| User acceptance testing | [UAT materials](uat/README.md) |
| Deployment | [Stage 11 results](stage11-results.md) |
| Data terms and privacy | [Data use and privacy](data-use-and-privacy.md) |
| Assistant knowledge | [Assistant guide](assistant-guide.md) |
| Login, My desk and the Supabase setup | [Login setup](login-setup.md) and `docs/supabase-setup.sql` |

## 14. Optional accounts (login) and My desk

Off by default. With it off there is no Account box, nothing is stored about visitors, and every feature is visible to everyone. Full setup, with the order of steps, is in [login-setup.md](login-setup.md); this section is the maintenance summary.

**Switching it on.** Add three lines to `.streamlit/secrets.toml` (laptop) and to **Manage app → Settings → Secrets** (online), then reboot: `AUTH_ENABLED = "true"`, `SUPABASE_URL`, `SUPABASE_ANON_KEY`. Run `docs/supabase-setup.sql` once in the Supabase SQL Editor first. To switch it off again, set `AUTH_ENABLED = "false"`. **Google sign-in** is a further switch, `GOOGLE_SIGN_IN = "true"`, used only after the Google Cloud and Supabase steps in section 7 of login-setup.md; leave it out to hide the button.

**What it changes when on.**

- A sidebar **Account** box (sign in, create account, password reset, sign out, save defaults, delete saved settings).
- **Financial charts** and the **Signal history** tab are for signed-in users only; the assistant gives guests 5 questions per visit instead of 20.
- The watchlist and default view are saved to the account.
- **My desk** in the top bar (signed-in users): alerts from the user's own rules, what changed since the last visit, the "You vs the model" scorecard, and a watchlist overview. On a stock page: *My notes and alerts* and the **I think Up / I think Down** buttons.

**What is stored (Supabase).** Email address and password hash (managed by Supabase Auth), plus the tables `user_settings` (watchlist, default view, last-seen snapshot), `user_stock_notes` (private note and alert rules) and `user_guesses` (the user's calls, the model's direction and the later outcome). All have row-level security so a user reaches only their own rows. The statement of exactly what is stored is in [data-use-and-privacy.md](data-use-and-privacy.md).

**Routine tasks.**

| Task | How |
| --- | --- |
| See or delete a user | Supabase dashboard → **Authentication → Users**. Deleting a user also deletes their rows (cascade). |
| Create a participant's account by hand (UAT) | Authentication → Users → **Add user**, tick *Auto Confirm User*. |
| Fix email limits | Authentication → SMTP Settings: add your own SMTP provider. |
| Free project paused | Open the project in the Supabase dashboard and restore it. |
| Check isolation after a change to the SQL | Sign in as two different users and confirm each sees only their own notes, calls and watchlist. |

**Tests.** `tests/test_accounts.py`, `tests/test_accounts_desk.py`, `tests/test_dashboard_account.py`, `tests/test_dashboard_desk.py` and `tests/test_desk.py` use `tests/fake_supabase.py`; a fixture in `tests/conftest.py` keeps accounts off and blocks any real call to the account service during tests.

## 15. Outside services the page depends on

| Service | Used for | If it is down |
| --- | --- | --- |
| Yahoo Finance (`yfinance`) | Prices, company profile, key stats, income statements | Prices keep working from saved data; profile and financials show "Not available" |
| Google favicon service | The company logo image (loaded by the viewer's browser) | The ticker symbol is shown instead |
| Google Gemini | The assistant | The chat panel shows a message; everything else works |
| Supabase (only if accounts are on) | Sign in and saved account data | Guests are unaffected; sign in shows a message; saved settings load on the next sign in |
| Streamlit Community Cloud | Hosting the online copy | The laptop copy is the fallback (see the demo script) |
