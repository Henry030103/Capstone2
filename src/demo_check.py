"""Stage 11.6: pre-demonstration readiness check for the laptop copy.

    python -m src.demo_check            # local checks only (no network)
    python -m src.demo_check --online   # also check that the hosted app answers

Run it the day before and on the morning of the demonstration. Each check reports
OK, WARN (works, but act before the demo) or FAIL (fix before the demo). It only
reads: it never downloads, refreshes, records forecasts or prints the Gemini key.
Exit code 1 means at least one FAIL.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sqlite3
import sys
from contextlib import closing
import urllib.error
import urllib.request

from config.datasets import DATA_ROOT
from config.stocks import RESEARCH_STOCKS

OK, WARN, FAIL = "OK", "WARN", "FAIL"
DEMO_STOCKS = (*RESEARCH_STOCKS, "MY.1155")          # the five evaluated stocks and Maybank
ONLINE_URL = "https://capstone2-stockmarketdesk.streamlit.app"
DAILY_JOB_MAX_AGE = timedelta(days=4)                 # covers a weekend plus one missed evening
BACKUP_MAX_AGE = timedelta(days=7)


def _result(name: str, status: str, detail: str) -> dict:
    return {"check": name, "status": status, "detail": detail}


def check_model() -> dict:
    from src import prediction
    try:
        _, metadata, _ = prediction.load_active_model()
    except Exception as error:  # noqa: BLE001 - reported, never raised
        return _result("Saved model", FAIL, f"Could not load with checksums: {error}")
    return _result("Saved model", OK, f"{metadata['model_version']} loaded; checksums verified")


def check_data(stocks=DEMO_STOCKS, now: datetime | None = None, data_root: Path | None = None) -> dict:
    from src import markets, storage
    stale, missing = [], []
    for ticker in stocks:
        try:
            frame, _ = storage.load_monitoring(ticker, data_root)
        except Exception:  # noqa: BLE001 - a missing or unreadable dataset counts as missing
            missing.append(ticker)
            continue
        last = frame["Date"].max().date()
        if last < markets.latest_completed_session(markets.market_for(ticker), now):
            label = "MAYBANK" if ticker == "MY.1155" else ticker
            stale.append(f"{label} (saved to {last.isoformat()})")
    if missing:
        return _result("Saved prices", FAIL, "No saved data: " + ", ".join(missing) + ". Open them or press Refresh.")
    if stale:
        return _result("Saved prices", WARN, "Needs Refresh: " + ", ".join(stale))
    return _result("Saved prices", OK, f"All {len(stocks)} demo stocks up to date")


def check_forecast_and_explanation(ticker: str = "AAPL", data_root: Path | None = None) -> dict:
    from src import explanations, prediction, storage
    try:
        frame, metadata = storage.load_monitoring(ticker, data_root)
        result = prediction.predict_monitoring(frame, ticker, storage.monitoring_revision(ticker, data_root),
                                               metadata.get("quality_report"))
        if result.get("status") == "unavailable":
            return _result("Forecast and explanation", FAIL, f"{ticker}: {result.get('reason')}")
        context = explanations.build_context(explanations.source_reference())
        explanations.explain_prediction(context, result)
    except Exception as error:  # noqa: BLE001
        return _result("Forecast and explanation", FAIL, f"{ticker}: {error}")
    return _result("Forecast and explanation", OK,
                   f"{ticker}: {result['direction']} for {result['target_date']} ({result['status']}); explanation built")


def check_history(path: Path | None = None) -> dict:
    from src import history
    database = history.database_path(path)
    if not database.exists():
        return _result("Forecast history", FAIL, f"Missing: {database}")
    summary = history.command_summary(path).get(history.RECORDED, {})
    return _result("Forecast history", OK,
                   f"{summary.get('total', 0)} recorded, {summary.get('pending', 0)} pending, "
                   f"{summary.get('correct', 0)} correct")


def check_daily_job(log: Path | None = None, now: datetime | None = None) -> dict:
    log = Path(log or DATA_ROOT / "logs" / "daily_job.jsonl")
    now = now or datetime.now(timezone.utc)
    if not log.exists():
        return _result("Daily job", WARN, "Has never run (no log). Check Task Scheduler.")
    lines = [line for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        return _result("Daily job", WARN, "Log is empty. Check Task Scheduler.")
    last = json.loads(lines[-1])
    finished = datetime.fromisoformat(last.get("finished_at_utc") or last["started_at_utc"])
    age = now - finished
    when = finished.astimezone(timezone(timedelta(hours=8))).strftime("%a %d %b %H:%M")
    if last.get("failed"):
        return _result("Daily job", WARN, f"Last run {when} (MYT) had failures: {', '.join(last['failed'])}")
    if age > DAILY_JOB_MAX_AGE:
        return _result("Daily job", WARN, f"Last run {when} (MYT), {age.days} days ago. Is the laptop on at 7 pm?")
    return _result("Daily job", OK, f"Last run {when} (MYT); saved {', '.join(last.get('saved') or []) or 'nothing new'}")


def check_backup(folder: Path | None = None, now: datetime | None = None) -> dict:
    from src import backup
    folder = Path(folder or backup.default_folder())
    now = now or datetime.now(timezone.utc)
    zips = sorted(folder.glob("capstone2-data-*.zip"), key=lambda p: p.stat().st_mtime) if folder.exists() else []
    if not zips:
        return _result("Backup", WARN, f"No backup in {folder}. Run: python -m src.backup create")
    newest = zips[-1]
    age = now - datetime.fromtimestamp(newest.stat().st_mtime, timezone.utc)
    if age > BACKUP_MAX_AGE:
        return _result("Backup", WARN, f"Newest is {age.days} days old ({newest.name}). Make a new one.")
    return _result("Backup", OK, f"{newest.name} ({age.days} days old). Keep a copy off the laptop too.")


def check_assistant_key() -> dict:
    from src import assistant
    try:
        configured = assistant.load_settings().configured
    except Exception as error:  # noqa: BLE001
        return _result("Assistant key", FAIL, f"Settings could not be read: {type(error).__name__}")
    if not configured:
        return _result("Assistant key", WARN, "No GEMINI_API_KEY on this laptop; the chat panel will show set-up steps")
    return _result("Assistant key", OK, "A key is configured (not shown)")


def _recorded_count(path: Path) -> int | None:
    try:
        with closing(sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)) as connection:
            return connection.execute("SELECT COUNT(*) FROM predictions WHERE kind = 'recorded'").fetchone()[0]
    except sqlite3.Error:
        return None


def check_snapshot(laptop: Path | None = None, snapshot: Path | None = None) -> dict:
    from src import history
    laptop = history.database_path(laptop)
    snapshot = Path(snapshot or history.SNAPSHOT_PATH)
    here, there = _recorded_count(laptop), _recorded_count(snapshot)
    if there is None:
        return _result("Online history snapshot", WARN, "Snapshot missing or unreadable")
    if here is None or there >= here:
        return _result("Online history snapshot", OK, f"Snapshot holds {there} recorded forecasts")
    return _result("Online history snapshot", WARN,
                   f"Snapshot has {there} recorded forecasts, laptop {here}. To update online: "
                   "python -m src.history snapshot, commit, push, Reboot app")


def check_online(url: str = ONLINE_URL, timeout: float = 30.0) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": "capstone-demo-check"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            code = response.status
    except urllib.error.HTTPError as error:
        code = error.code
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        return _result("Online app", FAIL, f"Not reachable: {error}")
    if code < 400:
        return _result("Online app", OK, f"Answers (HTTP {code}). Open it once before the demo to wake it.")
    return _result("Online app", WARN, f"HTTP {code}. Open it in a browser and check Manage app.")


def run(online: bool = False) -> list[dict]:
    checks = [check_model, check_data, check_forecast_and_explanation, check_history,
              check_daily_job, check_backup, check_assistant_key, check_snapshot]
    if online:
        checks.append(check_online)
    results = []
    for check in checks:
        try:
            results.append(check())
        except Exception as error:  # noqa: BLE001 - one broken check must not hide the others
            results.append(_result(check.__name__, FAIL, f"Check crashed: {type(error).__name__}: {error}"))
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Pre-demonstration readiness check (reads only).")
    parser.add_argument("--online", action="store_true", help="Also check that the hosted app answers.")
    args = parser.parse_args(argv)
    results = run(online=args.online)
    width = max(len(r["check"]) for r in results)
    for r in results:
        print(f"{r['status']:<5} {r['check']:<{width}}  {r['detail']}")
    fails = sum(r["status"] == FAIL for r in results)
    warns = sum(r["status"] == WARN for r in results)
    print(f"\n{len(results)} checks: {len(results) - fails - warns} OK, {warns} WARN, {fails} FAIL")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
