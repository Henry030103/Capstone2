"""Stage 11.6: the pre-demonstration readiness check (temporary files only, no network)."""

from datetime import datetime, timedelta, timezone
import json
import os
import sqlite3

from src import demo_check

NOW = datetime(2026, 12, 2, 12, 0, tzinfo=timezone.utc)


def _log(path, finished, failed=(), saved=("AAPL",)):
    path.write_text(json.dumps({"started_at_utc": finished.isoformat(), "finished_at_utc": finished.isoformat(),
                                "failed": list(failed), "saved": list(saved)}) + "\n", encoding="utf-8")


def test_daily_job_recent_success_is_ok(tmp_path):
    log = tmp_path / "daily_job.jsonl"
    _log(log, NOW - timedelta(hours=20))
    assert demo_check.check_daily_job(log, NOW)["status"] == demo_check.OK


def test_daily_job_missing_old_or_failed_is_warning(tmp_path):
    log = tmp_path / "daily_job.jsonl"
    assert demo_check.check_daily_job(log, NOW)["status"] == demo_check.WARN
    _log(log, NOW - timedelta(days=6))
    result = demo_check.check_daily_job(log, NOW)
    assert result["status"] == demo_check.WARN and "6 days ago" in result["detail"]
    _log(log, NOW - timedelta(hours=2), failed=("NVDA",))
    result = demo_check.check_daily_job(log, NOW)
    assert result["status"] == demo_check.WARN and "NVDA" in result["detail"]


def test_backup_age(tmp_path):
    assert demo_check.check_backup(tmp_path, NOW)["status"] == demo_check.WARN
    backup = tmp_path / "capstone2-data-20261201-100000.zip"
    backup.write_bytes(b"zip")
    fresh = (NOW - timedelta(days=1)).timestamp()
    os.utime(backup, (fresh, fresh))
    assert demo_check.check_backup(tmp_path, NOW)["status"] == demo_check.OK
    old = (NOW - timedelta(days=10)).timestamp()
    os.utime(backup, (old, old))
    assert demo_check.check_backup(tmp_path, NOW)["status"] == demo_check.WARN


def _history(path, recorded):
    with sqlite3.connect(path) as connection:
        connection.execute("CREATE TABLE IF NOT EXISTS predictions (kind TEXT)")
        connection.executemany("INSERT INTO predictions VALUES (?)", [("recorded",)] * recorded + [("retrospective",)])


def test_snapshot_behind_laptop_is_warning(tmp_path):
    laptop, snapshot = tmp_path / "laptop.sqlite3", tmp_path / "snapshot.sqlite3"
    _history(laptop, 20)
    _history(snapshot, 14)
    result = demo_check.check_snapshot(laptop, snapshot)
    assert result["status"] == demo_check.WARN and "14" in result["detail"] and "20" in result["detail"]
    _history(snapshot, 6)                       # now 20 recorded in the snapshot too
    assert demo_check.check_snapshot(laptop, snapshot)["status"] == demo_check.OK


def test_snapshot_missing_is_warning(tmp_path):
    _history(tmp_path / "laptop.sqlite3", 3)
    result = demo_check.check_snapshot(tmp_path / "laptop.sqlite3", tmp_path / "missing.sqlite3")
    assert result["status"] == demo_check.WARN


def test_missing_saved_prices_fail(tmp_path):
    result = demo_check.check_data(("AAPL",), NOW, data_root=tmp_path)
    assert result["status"] == demo_check.FAIL and "AAPL" in result["detail"]


def test_missing_history_database_fails(tmp_path):
    assert demo_check.check_history(tmp_path / "none.sqlite3")["status"] == demo_check.FAIL


def test_a_crashing_check_is_reported_not_raised(monkeypatch):
    def broken():
        raise RuntimeError("boom")
    for name in ("check_model", "check_data", "check_forecast_and_explanation", "check_history",
                 "check_daily_job", "check_backup", "check_assistant_key", "check_snapshot"):
        monkeypatch.setattr(demo_check, name, broken)
    results = demo_check.run()
    assert len(results) == 8 and all(r["status"] == demo_check.FAIL and "boom" in r["detail"] for r in results)


def test_exit_code_reflects_failures(monkeypatch, capsys):
    monkeypatch.setattr(demo_check, "run", lambda online=False: [demo_check._result("A", demo_check.WARN, "x")])
    assert demo_check.main([]) == 0
    monkeypatch.setattr(demo_check, "run", lambda online=False: [demo_check._result("A", demo_check.FAIL, "x")])
    assert demo_check.main([]) == 1
    assert "1 FAIL" in capsys.readouterr().out


def test_key_is_never_printed(monkeypatch, capsys):
    monkeypatch.setenv("GEMINI_API_KEY", "test-not-a-real-key-123456")
    result = demo_check.check_assistant_key()
    assert result["status"] == demo_check.OK and "test-not-a-real-key" not in json.dumps(result)
