"""Stage 9 on-demand downloads, guardrails, newer-listing coverage and tidy-up (synthetic data, no network)."""

from datetime import date, datetime, timedelta, timezone
import json
import os

from filelock import FileLock
import pandas as pd
import pytest

from src import collection, on_demand, storage
from src.market_calendar import expected_sessions


NOW = datetime(2026, 1, 2, 1, tzinfo=timezone.utc)


def history(start=date(2016, 1, 1), end=date(2025, 12, 31)):
    dates = pd.DatetimeIndex(expected_sessions(start, end), name="Date").tz_localize("America/New_York")
    return pd.DataFrame({"Open": 100.0, "High": 101.0, "Low": 99.0, "Close": 100.0, "Volume": 10000.0}, index=dates)


def downloader(frame, calls=None):
    def download(ticker, start, end):
        if calls is not None:
            calls.append(ticker)
        return frame.copy(deep=True)
    return download


def test_first_download_of_listed_stock_publishes_and_records_view(tmp_path):
    session = on_demand.SessionDownloads()
    result = on_demand.first_download("TSLA", session, now=NOW, data_root=tmp_path, downloader=downloader(history()))
    assert result["status"] == "updated"
    frame, metadata = storage.load_monitoring("TSLA", tmp_path)
    assert len(frame) > 2000 and metadata["coverage_start"] == "2016-01-01"
    assert metadata["listed_after_coverage_start"] is False
    viewed = json.loads((on_demand.state_dir() / "last_viewed.json").read_text())
    assert "TSLA" in viewed and on_demand.daily_downloads(NOW) == 1
    again = on_demand.first_download("TSLA", session, now=NOW, data_root=tmp_path,
                                     downloader=lambda *a: pytest.fail("must not download twice"))
    assert again["status"] == "unchanged"


def test_unlisted_symbol_is_refused_before_any_request(tmp_path):
    with pytest.raises(on_demand.OnDemandError) as caught:
        on_demand.first_download("ZZZZQ", on_demand.SessionDownloads(), now=NOW, data_root=tmp_path,
                                 downloader=lambda *a: pytest.fail("must not download"))
    assert caught.value.kind == "not_listed"
    assert not (tmp_path / "monitoring").exists()


def test_newer_listing_starts_at_first_session_without_false_gaps(tmp_path):
    late = history(start=date(2023, 6, 1))
    result = on_demand.first_download("FIGR", on_demand.SessionDownloads(), now=NOW, data_root=tmp_path,
                                      downloader=downloader(late))
    assert result["status"] == "updated", result["message"]
    _, metadata = storage.load_monitoring("FIGR", tmp_path)
    assert metadata["coverage_start"] == expected_sessions(date(2023, 6, 1), date(2023, 6, 10))[0].isoformat()
    assert metadata["listed_after_coverage_start"] is True
    assert metadata["quality_report"]["missing_expected_sessions"] == []


def test_evaluated_stocks_keep_the_strict_2016_rule(tmp_path):
    late = history(start=date(2023, 6, 1))
    result = collection.refresh_monitoring("AAPL", tmp_path, NOW, downloader=downloader(late))
    assert result["status"] == "failed" and "truncated at the start" in result["message"]


def test_session_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(on_demand, "SESSION_NEW_PER_HOUR", 2)
    session = on_demand.SessionDownloads()
    for ticker in ("TSLA", "JPM"):
        on_demand.first_download(ticker, session, now=NOW, data_root=tmp_path, downloader=downloader(history()))
    with pytest.raises(on_demand.OnDemandError) as caught:
        on_demand.first_download("NFLX", session, now=NOW, data_root=tmp_path, downloader=downloader(history()))
    assert caught.value.kind == "session_limit"
    session.started = [t - 3700 for t in session.started]    # an hour later the limit resets
    session.check()


def test_daily_limit_for_whole_site(tmp_path, monkeypatch):
    monkeypatch.setattr(on_demand, "DAILY_NEW_LIMIT", 1)
    on_demand.first_download("TSLA", on_demand.SessionDownloads(), now=NOW, data_root=tmp_path,
                             downloader=downloader(history()))
    with pytest.raises(on_demand.OnDemandError) as caught:
        on_demand.first_download("JPM", on_demand.SessionDownloads(), now=NOW, data_root=tmp_path,
                                 downloader=downloader(history()))
    assert caught.value.kind == "daily_limit"


def test_busy_provider_returns_friendly_busy_without_cooldown(tmp_path, monkeypatch):
    monkeypatch.setattr(on_demand, "PROVIDER_WAIT_SECONDS", 0.2)
    root = storage.root_path(tmp_path)
    root.mkdir(parents=True, exist_ok=True)
    with FileLock(str(root / ".provider-download.lock")):
        with pytest.raises(on_demand.OnDemandError) as caught:
            on_demand.first_download("TSLA", on_demand.SessionDownloads(), now=NOW, data_root=tmp_path,
                                     downloader=lambda *a: pytest.fail("must not download"))
    assert caught.value.kind == "busy"
    assert not (tmp_path / "monitoring" / "TSLA" / "refresh-state.json").exists()   # no cooldown started
    assert on_demand.daily_downloads(NOW) == 0


def test_touch_is_throttled():
    on_demand.touch("TSLA", NOW)
    on_demand.touch("TSLA", NOW + timedelta(minutes=10))
    record = json.loads((on_demand.state_dir() / "last_viewed.json").read_text())
    assert record["TSLA"] == NOW.isoformat()
    on_demand.touch("TSLA", NOW + timedelta(hours=2))
    record = json.loads((on_demand.state_dir() / "last_viewed.json").read_text())
    assert record["TSLA"] == (NOW + timedelta(hours=2)).isoformat()


def publish_versions(tmp_path, ticker, count):
    for minutes in range(count):
        frame = history(end=date(2025, 12, 31) - timedelta(days=7 * (count - 1 - minutes)))
        result = collection.refresh_monitoring(ticker, tmp_path, NOW + timedelta(minutes=6 * minutes),
                                               downloader=downloader(frame))
        assert result["status"] in {"updated", "unchanged"}, result["message"]


def test_cleanup_prunes_versions_and_removes_unused_but_never_protected(tmp_path, monkeypatch):
    monkeypatch.setattr(storage, "DATA_ROOT", tmp_path, raising=False)
    publish_versions(tmp_path, "TSLA", 3)
    publish_versions(tmp_path, "JPM", 1)
    publish_versions(tmp_path, "AAPL", 1)
    on_demand.touch("TSLA", NOW + timedelta(days=40), force=True)
    on_demand.touch("JPM", NOW, force=True)
    old = (NOW - timedelta(days=60)).timestamp()
    os.utime(tmp_path / "monitoring" / "AAPL", (old, old))
    preview = on_demand.cleanup(NOW + timedelta(days=40), data_root=tmp_path, dry_run=True)
    assert preview["removed_stocks"] == ["JPM"] and preview["pruned_versions"] == 1
    assert (tmp_path / "monitoring" / "JPM").exists()                       # dry run deletes nothing
    report = on_demand.cleanup(NOW + timedelta(days=40), data_root=tmp_path)
    assert report["removed_stocks"] == ["JPM"]
    assert not (tmp_path / "monitoring" / "JPM").exists()
    assert (tmp_path / "monitoring" / "AAPL" / "active.json").exists()       # protected evaluated stock kept
    versions = [p for p in (tmp_path / "monitoring" / "TSLA" / "versions").iterdir() if p.is_dir()]
    assert len(versions) == 2                                                 # active + previous only
    storage.load_monitoring("TSLA", tmp_path)                                 # still loads
    storage.load_previous_monitoring("TSLA", tmp_path)


def test_cleanup_disk_cap_removes_oldest_viewed_first(tmp_path, monkeypatch):
    publish_versions(tmp_path, "TSLA", 1)
    publish_versions(tmp_path, "JPM", 1)
    on_demand.touch("TSLA", NOW, force=True)
    on_demand.touch("JPM", NOW + timedelta(days=1), force=True)
    monkeypatch.setattr(on_demand, "DISK_CAP_BYTES", 1)
    report = on_demand.cleanup(NOW + timedelta(days=2), data_root=tmp_path)
    assert report["removed_stocks"][0] == "TSLA"


def test_cleanup_skips_a_stock_being_updated(tmp_path):
    publish_versions(tmp_path, "TSLA", 1)
    lock = FileLock(str(tmp_path / "monitoring" / "TSLA" / ".update.lock"))
    with lock:
        report = on_demand.cleanup(NOW + timedelta(days=90), data_root=tmp_path)
    assert report["skipped_busy"] == ["TSLA"] and (tmp_path / "monitoring" / "TSLA").exists()


@pytest.mark.parametrize("with_data", [True, False])
def test_cleanup_runs_at_most_daily(tmp_path, with_data):
    # A temporary data folder only: the tidy-up must never run on the real data during tests.
    if with_data:
        (tmp_path / "monitoring").mkdir()
    first = on_demand.cleanup_if_due(NOW, data_root=tmp_path)
    assert first is not None
    assert on_demand.cleanup_if_due(NOW + timedelta(hours=3), data_root=tmp_path) is None
    assert on_demand.cleanup_if_due(NOW + timedelta(days=1, hours=1), data_root=tmp_path) is not None


# --- warm-up of the home stocks -------------------------------------------------

def test_warm_up_downloads_only_missing_stocks(tmp_path):
    on_demand.first_download("TSLA", on_demand.SessionDownloads(), now=NOW, data_root=tmp_path, downloader=downloader(history()))
    calls = []
    result = on_demand.warm_up(["TSLA", "JPM"], data_root=tmp_path, now=NOW, downloader=downloader(history(), calls))
    assert result["TSLA"] == "present" and result["JPM"] in {"updated", "unchanged"}
    assert on_demand.has_data("JPM", tmp_path) and len(calls) == 1          # one download, for JPM only


def test_warm_up_never_raises_when_a_download_fails(tmp_path):
    def broken(*args):
        raise RuntimeError("provider down")
    result = on_demand.warm_up(["TSLA"], data_root=tmp_path, now=NOW, downloader=broken)
    assert "TSLA" in result and not on_demand.has_data("TSLA", tmp_path)
    assert on_demand.warm_up(["ZZZZQ"], data_root=tmp_path, now=NOW)["ZZZZQ"].startswith(("failed", "not_listed", "error"))


def test_start_warm_up_is_off_in_tests_and_does_nothing_when_nothing_is_missing(tmp_path, monkeypatch):
    assert on_demand.start_warm_up(["TSLA"], data_root=tmp_path) is None            # CAPSTONE_NO_WARMUP=1 in tests
    monkeypatch.delenv(on_demand.WARMUP_ENV)
    on_demand.first_download("TSLA", on_demand.SessionDownloads(), now=NOW, data_root=tmp_path, downloader=downloader(history()))
    assert on_demand.start_warm_up(["TSLA"], data_root=tmp_path) is None            # nothing missing: no thread


def test_start_warm_up_runs_in_the_background_when_stocks_are_missing(tmp_path, monkeypatch):
    monkeypatch.delenv(on_demand.WARMUP_ENV)
    started = []
    monkeypatch.setattr(on_demand, "warm_up", lambda tickers, **kw: started.append(list(tickers)))
    thread = on_demand.start_warm_up(["TSLA", "JPM"], data_root=tmp_path)
    assert thread is not None and thread.daemon
    thread.join(timeout=5)
    assert started == [["TSLA", "JPM"]]
