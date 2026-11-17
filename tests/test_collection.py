"""Synthetic provider responses for failure/reproducibility tests only."""

from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from filelock import FileLock
import pandas as pd
import pytest

from src import collection
from src.market_calendar import expected_sessions
from src.provider import DownloadError
from src.storage import (
    load_monitoring, monitoring_revision, sha256_file,
    verify_research_snapshot, read_json, write_json,
)


NOW = datetime(2026, 1, 2, 1, tzinfo=timezone.utc)


def synthetic_frame(end=date(2025, 12, 31)):
    dates = pd.DatetimeIndex(expected_sessions(date(2016, 1, 1), end), name="Date").tz_localize("America/New_York")
    return pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": 100.0, "Volume": 10000.0}, index=dates)


def download(frame):
    return lambda ticker, start, end: frame.copy(deep=True)


def saved_research_hashes(root):
    return {path.relative_to(root).as_posix(): sha256_file(path) for base in (root / "raw", root / "processed") if base.exists() for path in base.rglob("*") if path.is_file()}


def test_restoring_old_gap_does_not_claim_a_newer_market_session(tmp_path):
    complete = synthetic_frame()
    with_gap = complete.drop(complete.index[50])
    first = collection.refresh_monitoring("AAPL", tmp_path, NOW, downloader=download(with_gap))
    assert first["status"] == "updated"
    result = collection.refresh_monitoring(
        "AAPL", tmp_path, NOW + timedelta(minutes=6), downloader=download(complete)
    )
    assert result["status"] == "updated"
    assert result["observations_added"] == 1
    assert "no newer market session" in result["message"]
    assert "Restored 1 previously missing historical observations" in result["message"]


def test_frozen_research_reuse_explicit_new_snapshot_and_monitoring_isolation(tmp_path):
    frame = synthetic_frame()
    first = collection.collect_research(tickers=["AAPL"], data_root=tmp_path, now=NOW, downloader=download(frame))
    assert first["status"] == "complete", first
    verify_research_snapshot(first["snapshot_id"], tmp_path)
    before = saved_research_hashes(tmp_path)

    def must_not_download(*args):
        raise AssertionError("A verified research snapshot should be reused.")

    reused = collection.collect_research(tickers=["AAPL"], data_root=tmp_path, now=NOW, downloader=must_not_download)
    assert reused["status"] == "reused"
    assert reused["snapshot_id"] == first["snapshot_id"]
    result = collection.refresh_monitoring("AAPL", tmp_path, NOW, downloader=download(frame))
    assert result["status"] == "updated", result
    assert saved_research_hashes(tmp_path) == before
    new = collection.collect_research(new_snapshot=True, tickers=["AAPL"], data_root=tmp_path, now=NOW, downloader=download(frame))
    assert new["status"] == "complete" and new["snapshot_id"] != first["snapshot_id"]
    for path, checksum in before.items():
        assert sha256_file(tmp_path / path) == checksum


@pytest.mark.parametrize("failure", ["empty", "exception", "older", "truncated_start", "missing_previous", "invalid_all"])
def test_bad_refresh_keeps_previous_valid_data(tmp_path, failure):
    frame = synthetic_frame()
    assert collection.refresh_monitoring("AAPL", tmp_path, NOW, downloader=download(frame))["status"] == "updated"
    before = monitoring_revision("AAPL", tmp_path)
    old, _ = load_monitoring("AAPL", tmp_path)
    candidate = frame.copy()
    if failure == "empty":
        candidate = candidate.iloc[0:0]
    elif failure == "older":
        candidate = candidate.iloc[:-1]
    elif failure == "truncated_start":
        candidate = candidate.iloc[1:]
    elif failure == "missing_previous":
        candidate = candidate.drop(candidate.index[50])
    elif failure == "invalid_all":
        candidate["Open"] = -1

    def failing_download(*args):
        raise DownloadError("synthetic network failure")

    result = collection.refresh_monitoring("AAPL", tmp_path, NOW + timedelta(minutes=6), downloader=failing_download if failure == "exception" else download(candidate))
    assert result["status"] == "failed", result
    assert monitoring_revision("AAPL", tmp_path) == before
    current, _ = load_monitoring("AAPL", tmp_path)
    pd.testing.assert_frame_equal(current, old)
    assert list((tmp_path / "monitoring/AAPL/attempts").glob("*/attempt.json"))


def test_cooldown_and_lock_avoid_provider_calls(tmp_path):
    frame = synthetic_frame()
    assert collection.refresh_monitoring("AAPL", tmp_path, NOW, downloader=download(frame))["status"] == "updated"

    def must_not_download(*args):
        raise AssertionError("No request should occur during lock/cooldown.")

    assert collection.refresh_monitoring("AAPL", tmp_path, NOW + timedelta(seconds=10), downloader=must_not_download)["status"] == "cooldown"
    with FileLock(str(tmp_path / "monitoring/AAPL/.update.lock"), timeout=0):
        assert collection.refresh_monitoring("AAPL", tmp_path, NOW + timedelta(minutes=6), downloader=must_not_download)["status"] == "busy"


def test_same_endpoint_refresh_reports_no_new_observations_but_handles_revisions(tmp_path):
    frame = synthetic_frame()
    collection.refresh_monitoring("AAPL", tmp_path, NOW, downloader=download(frame))
    token = monitoring_revision("AAPL", tmp_path)
    revised = frame.copy()
    revised[["Open", "High", "Low", "Close"]] *= 0.99
    result = collection.refresh_monitoring("AAPL", tmp_path, NOW + timedelta(minutes=6), downloader=download(revised))
    assert result["status"] == "unchanged", result
    assert result["observations_added"] == 0
    assert "no newer market session" in result["message"]
    assert monitoring_revision("AAPL", tmp_path) != token
    clean, _ = load_monitoring("AAPL", tmp_path)
    assert clean["Close"].eq(99.0).all()


def test_corrupt_research_is_never_silently_replaced(tmp_path):
    result = collection.collect_research(tickers=["AAPL"], data_root=tmp_path, now=NOW, downloader=download(synthetic_frame()))
    clean_path = tmp_path / result["results"]["AAPL"]["files"]["clean"]["path"]
    clean_path.write_bytes(b"synthetic corruption")
    with pytest.raises(ValueError, match="SHA-256"):
        collection.collect_research(tickers=["AAPL"], data_root=tmp_path, now=NOW, downloader=download(synthetic_frame()))
    assert len(list((tmp_path / "raw").glob("research_*"))) == 1


def test_calendar_failure_stops_before_download(tmp_path, monkeypatch):
    def broken_calendar(*args):
        raise RuntimeError("synthetic unavailable exchange calendar")

    def must_not_download(*args):
        raise AssertionError("Calendar failure must not trigger a request.")

    monkeypatch.setattr(collection, "latest_completed_session", broken_calendar)
    result = collection.refresh_monitoring("AAPL", tmp_path, NOW, downloader=must_not_download)
    assert result["status"] == "failed"
    assert monitoring_revision("AAPL", tmp_path) == "missing"


@pytest.mark.parametrize("newer_failure", ["partial", "corrupt_manifest", "corrupt_file"])
def test_research_reuse_falls_back_to_older_complete_intact_snapshot(tmp_path, newer_failure):
    frame = synthetic_frame()
    first = collection.collect_research(tickers=["AAPL"], data_root=tmp_path, now=NOW, downloader=download(frame))

    def failed_download(*args):
        raise DownloadError("synthetic provider failure")

    newer = collection.collect_research(new_snapshot=True, tickers=["AAPL"], data_root=tmp_path, now=NOW + timedelta(minutes=1), downloader=failed_download if newer_failure == "partial" else download(frame))
    if newer_failure == "corrupt_manifest":
        Path(newer["manifest_path"]).write_bytes(b"synthetic broken JSON")
    elif newer_failure == "corrupt_file":
        (tmp_path / newer["results"]["AAPL"]["files"]["raw"]["path"]).write_bytes(b"synthetic corrupt raw")

    def must_not_download(*args):
        raise AssertionError("An older complete intact snapshot is already available.")

    reused = collection.collect_research(tickers=["AAPL"], data_root=tmp_path, now=NOW + timedelta(minutes=2), downloader=must_not_download)
    assert reused["status"] == "reused"
    assert reused["snapshot_id"] == first["snapshot_id"]
    assert reused["warnings"]


@pytest.mark.parametrize("tampering", ["raw", "quarantine", "schema", "ticker"])
def test_research_verifier_rejects_omitted_roles_or_bad_identity(tmp_path, tampering):
    result = collection.collect_research(tickers=["AAPL"], data_root=tmp_path, now=NOW, downloader=download(synthetic_frame()))
    manifest_path = Path(result["manifest_path"])
    manifest = read_json(manifest_path)
    if tampering in {"raw", "quarantine"}:
        manifest["results"]["AAPL"]["files"].pop(tampering)
    elif tampering == "schema":
        manifest["schema_version"] = 999
    else:
        manifest["results"]["AAPL"]["ticker"] = "MSFT"
    write_json(manifest_path, manifest)
    with pytest.raises(ValueError):
        verify_research_snapshot(result["snapshot_id"], tmp_path)


def test_postpublication_bookkeeping_failure_does_not_claim_old_data_retained(tmp_path, monkeypatch):
    original_atomic_write = collection.atomic_write_json

    def fail_completion(path, value):
        if path.name == "refresh-state.json" and value.get("status") in {"updated", "unchanged"}:
            raise OSError("synthetic refresh completion bookkeeping failure")
        return original_atomic_write(path, value)

    monkeypatch.setattr(collection, "atomic_write_json", fail_completion)
    result = collection.refresh_monitoring("AAPL", tmp_path, NOW, downloader=download(synthetic_frame()))
    assert result["status"] == "updated", result
    assert "publication succeeded" in result["message"]
    assert "previous valid monitoring data was retained" not in result["message"]
    frame, metadata = load_monitoring("AAPL", tmp_path)
    assert len(frame) > 2000
    assert metadata["version_id"] == result["metadata"]["version_id"]
    assert collection.refresh_monitoring("AAPL", tmp_path, NOW + timedelta(seconds=1), downloader=download(synthetic_frame()))["status"] == "cooldown"


def test_provider_retries_are_bounded_and_adjustment_options_explicit(monkeypatch):
    from src import provider
    calls = []
    pauses = []

    def synthetic_yahoo(*args, **kwargs):
        calls.append(kwargs)
        if len(calls) < 3:
            raise TimeoutError("synthetic provider timeout")
        return pd.DataFrame({"Close": [1.2345678901234567]})

    monkeypatch.setattr(provider.yf, "download", synthetic_yahoo)
    monkeypatch.setattr(provider.yf, "set_tz_cache_location", lambda path: None)
    result = provider.download_history("AAPL", date(2016, 1, 1), date(2026, 1, 1), sleep=pauses.append)
    assert len(calls) == 3 and pauses == [1, 2]
    assert result["Close"].iloc[0] == 1.2345678901234567
    for settings in calls:
        assert settings["end"] == "2026-01-01"
        assert settings["auto_adjust"] is True
        assert settings["back_adjust"] is False
        assert settings["repair"] is False
        assert settings["rounding"] is False
        assert settings["threads"] is False
        assert settings["keepna"] is True
        assert settings["timeout"] == 30


def test_provider_empty_responses_exhaust_only_configured_attempts(monkeypatch):
    from src import provider
    calls = []

    def empty_yahoo(*args, **kwargs):
        calls.append(1)
        return pd.DataFrame()

    monkeypatch.setattr(provider.yf, "download", empty_yahoo)
    monkeypatch.setattr(provider.yf, "set_tz_cache_location", lambda path: None)
    with pytest.raises(DownloadError, match="after 3 attempts"):
        provider.download_history("AAPL", date(2016, 1, 1), date(2026, 1, 1), sleep=lambda seconds: None)
    assert len(calls) == 3
