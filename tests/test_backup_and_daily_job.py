"""Stage 11: backup/restore of the data folder, the history snapshot and the daily job (temporary folders only)."""

from datetime import datetime, timezone
import json
import zipfile

import pytest

from src import backup, daily_job, history

NOW = datetime(2026, 11, 28, 10, tzinfo=timezone.utc)


def _data(root):
    (root / "monitoring" / "AAPL").mkdir(parents=True)
    (root / "monitoring" / "AAPL" / "active.json").write_text('{"v": 1}', encoding="utf-8")
    (root / "history").mkdir()
    (root / "history" / "predictions.sqlite3").write_bytes(b"\x00binary\x01")
    (root / "monitoring" / "AAPL" / ".update.lock").write_text("", encoding="utf-8")
    return root


def test_backup_round_trip_is_byte_identical_and_skips_locks(tmp_path):
    source = _data(tmp_path / "data")
    zip_path = backup.create(tmp_path / "backups", data_root=source, now=NOW)
    manifest = backup.verify(zip_path)
    assert manifest["file_count"] == 2 and ".update.lock" not in json.dumps(manifest)
    restored = tmp_path / "restored"
    report = backup.restore(zip_path, data_root=restored)
    assert report["restored_files"] == 2 and report["previous_data_kept_at"] is None
    for name in ("monitoring/AAPL/active.json", "history/predictions.sqlite3"):
        assert (restored / name).read_bytes() == (source / name).read_bytes()


def test_restore_never_overwrites_existing_data_without_replace(tmp_path):
    source = _data(tmp_path / "data")
    zip_path = backup.create(tmp_path / "backups", data_root=source, now=NOW)
    (source / "newer.txt").write_text("keep me", encoding="utf-8")
    with pytest.raises(backup.BackupError, match="already contains data"):
        backup.restore(zip_path, data_root=source)
    report = backup.restore(zip_path, data_root=source, replace=True, now=NOW)
    kept = tmp_path / report["previous_data_kept_at"].split("\\")[-1].split("/")[-1]
    assert (kept / "newer.txt").read_text(encoding="utf-8") == "keep me"       # set aside, not deleted
    assert not (source / "newer.txt").exists()


def test_damaged_or_foreign_backups_are_refused(tmp_path):
    zip_path = backup.create(tmp_path / "backups", data_root=_data(tmp_path / "data"), now=NOW)
    damaged = tmp_path / "damaged.zip"
    with zipfile.ZipFile(zip_path) as original, zipfile.ZipFile(damaged, "w") as copy:
        for item in original.namelist():
            data = original.read(item)
            copy.writestr(item, b"tampered" if item.endswith("active.json") else data)
    with pytest.raises(backup.BackupError, match="damaged"):
        backup.verify(damaged)
    foreign = tmp_path / "foreign.zip"
    with zipfile.ZipFile(foreign, "w") as archive:
        archive.writestr("readme.txt", "hello")
    with pytest.raises(backup.BackupError, match="not a valid"):
        backup.verify(foreign)
    with pytest.raises(backup.BackupError, match="nothing to back up"):
        backup.create(tmp_path / "backups", data_root=tmp_path / "empty")


def test_daily_job_reports_each_step_and_isolates_failures(monkeypatch):
    def refresh(ticker):
        if ticker == "MSFT":
            raise TimeoutError("provider down")
        return {"status": "updated"}

    monkeypatch.setattr(history, "command_resolve", lambda tickers: {t: {"resolved": 0} for t in tickers})
    monkeypatch.setattr(history, "command_record",
                        lambda tickers: {t: {"status": "saved" if t == "AAPL" else "not_saved"} for t in tickers})
    monkeypatch.setattr(daily_job.forecast_summary, "warm", lambda tickers: {t: "saved" for t in tickers})
    report = daily_job.run(("AAPL", "MSFT"), refresh=refresh)
    assert report["refresh"] == {"AAPL": "updated", "MSFT": "failed: TimeoutError: provider down"}
    assert report["saved"] == ["AAPL"] and report["failed"] == ["MSFT"]
    assert report["summaries"] == {"AAPL": "saved", "MSFT": "saved"}   # Watchlist forecasts saved too


def _history_with_one_forecast(path):
    import sqlite3
    with sqlite3.connect(path) as connection:
        connection.executescript(history.SCHEMA)
        connection.execute("INSERT INTO schema_info VALUES ('schema_version', ?)", (str(history.HISTORY_SCHEMA_VERSION),))
        connection.execute(
            "INSERT INTO predictions (kind, ticker, input_date, target_date, label, direction, probability_bullish,"
            " probability_bearish, model_version, model_revision, monitoring_revision, features_json,"
            " generated_at_utc, recorded_at_utc, target_open_utc, target_close_utc) VALUES"
            " ('recorded','AAPL','2026-11-27','2026-11-30',1,'Bullish',0.51,0.49,'m','r','x','{}',"
            " '2026-11-28T10:00:00+00:00','2026-11-28T10:00:00+00:00','2026-11-30T14:30:00+00:00',"
            " '2026-11-30T21:00:00+00:00')")
    return path


def test_snapshot_seeds_only_a_new_default_database(tmp_path, monkeypatch):
    snapshot = _history_with_one_forecast(tmp_path / "snapshot.sqlite3")
    monkeypatch.setattr(history, "SNAPSHOT_PATH", snapshot)
    monkeypatch.delenv(history.DATABASE_ENV)
    default = tmp_path / "data" / "history" / "predictions.sqlite3"
    monkeypatch.setattr(history, "DEFAULT_DATABASE", default)
    assert len(history.load_history()) == 1                       # a new hosted copy starts from the snapshot
    history.connect().close()
    assert default.exists()
    import sqlite3
    newer = _history_with_one_forecast(tmp_path / "newer.sqlite3")
    with sqlite3.connect(newer) as connection:                  # a later snapshot with a second forecast
        connection.execute("INSERT INTO predictions SELECT NULL, kind, 'MSFT', input_date, target_date, label,"
                           " direction, probability_bullish, probability_bearish, model_version, model_revision,"
                           " monitoring_revision, features_json, generated_at_utc, recorded_at_utc,"
                           " target_open_utc, target_close_utc FROM predictions")
    monkeypatch.setattr(history, "SNAPSHOT_PATH", newer)
    assert len(history.load_history()) == 1                       # an existing database is never replaced


def test_snapshot_command_copies_the_history(tmp_path):
    source = _history_with_one_forecast(tmp_path / "laptop.sqlite3")
    report = history.command_snapshot(path=source, target=tmp_path / "deploy" / "history_snapshot.sqlite3")
    assert report["forecasts"] == 1 and report["recorded"] == 1
    assert len(history.load_history(path=tmp_path / "deploy" / "history_snapshot.sqlite3")) == 1
