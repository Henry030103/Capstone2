"""Shared test safety.

Tests never write to the real prediction history, never read the real
assistant usage/log folder, and never see a real Gemini API key, so no test
can call Google even after a key is added to .streamlit/secrets.toml.
"""

import os
import time

import pytest

from src import assistant, history


@pytest.fixture(autouse=True)
def retry_windows_rename_locks(monkeypatch):
    """On Windows, antivirus or the indexer can lock a folder just after it is written.

    That makes the publish rename fail with PermissionError at random, so tests
    retry a locked rename briefly. A lasting error is still raised.
    """
    real_rename = os.rename

    def rename_with_retry(source, destination, *args, **kwargs):
        for attempt in range(30):
            try:
                return real_rename(source, destination, *args, **kwargs)
            except PermissionError:
                if attempt == 29:
                    raise
                time.sleep(0.1)

    monkeypatch.setattr(os, "rename", rename_with_retry)


@pytest.fixture(autouse=True)
def no_home_stock_warm_up(monkeypatch):
    """The home-stock warm-up downloads from Yahoo; tests must never do that."""
    monkeypatch.setenv("CAPSTONE_NO_WARMUP", "1")


@pytest.fixture(autouse=True)
def isolated_history_database(tmp_path, monkeypatch):
    path = tmp_path / "history" / "predictions.sqlite3"
    monkeypatch.setenv(history.DATABASE_ENV, str(path))
    yield path


@pytest.fixture(autouse=True)
def isolated_universe(tmp_path, monkeypatch):
    """Use the committed US directory snapshot only: no network, no shared state files."""
    from src import on_demand, universe
    monkeypatch.setenv(universe.OFFLINE_ENV, "1")
    monkeypatch.setenv(universe.CACHE_DIR_ENV, str(tmp_path / "universe"))
    monkeypatch.setenv(on_demand.STATE_ENV, str(tmp_path / "on_demand"))
    universe.reset_cache()
    yield
    universe.reset_cache()


@pytest.fixture(autouse=True)
def isolated_assistant(tmp_path, monkeypatch):
    monkeypatch.setenv(assistant.DATA_DIR_ENV, str(tmp_path / "assistant"))
    for name in ("GEMINI_API_KEY", "ASSISTANT_PROVIDER", "ASSISTANT_MODEL", "ASSISTANT_DAILY_LIMIT",
                 "ASSISTANT_SESSION_LIMIT", "ASSISTANT_LOG_CHATS"):
        monkeypatch.delenv(name, raising=False)
    # Only environment variables count in tests; .streamlit/secrets.toml is never read.
    monkeypatch.setattr(assistant, "_secret", lambda name: os.environ.get(name) or None)
    yield tmp_path / "assistant"


@pytest.fixture(autouse=True)
def accounts_off_unless_a_test_turns_them_on(monkeypatch):
    """Optional accounts must never read a developer's real secrets.toml or reach Supabase in tests."""
    from src import accounts
    monkeypatch.setattr(accounts, "_secret", lambda name: os.environ.get(name) or None)
    for name in ("AUTH_ENABLED", "SUPABASE_URL", "SUPABASE_ANON_KEY"):
        monkeypatch.delenv(name, raising=False)

    def refuse(*args, **kwargs):
        raise AssertionError("a test tried to reach the real account service")
    monkeypatch.setattr(accounts, "_http", refuse)
    yield


@pytest.fixture(autouse=True)
def dashboard_opens_without_the_home_page(monkeypatch):
    """Most interface tests are about the dashboard itself; home page tests switch it back on."""
    monkeypatch.setenv("STOCKINSIGHT_HOME", "off")


@pytest.fixture(autouse=True)
def tidy_up_never_touches_real_data(monkeypatch):
    """Stage 10 (D-09): the on-demand tidy-up deletes files, so a test must always give it a
    temporary data folder. Calling it on the real data folder fails the test instead."""
    from src import on_demand
    original = on_demand.cleanup

    def guarded(now=None, *, data_root=None, dry_run=False):
        if data_root is None:
            raise AssertionError("tests must pass a temporary data_root to on_demand.cleanup")
        return original(now, data_root=data_root, dry_run=dry_run)

    monkeypatch.setattr(on_demand, "cleanup", guarded)


@pytest.fixture(autouse=True)
def no_real_first_view_downloads(monkeypatch):
    """Stage 11: configured stocks are now downloaded on first view when no data is saved. Tests
    must never reach Yahoo, so a first-view download only runs with a fake downloader or a
    temporary data folder; otherwise it is refused like an unavailable provider."""
    from src import on_demand
    original = on_demand.first_download

    def guarded(ticker, session, *, now=None, data_root=None, downloader=None):
        if downloader is None or data_root is None:
            raise on_demand.OnDemandError("test", "Downloads are disabled in tests.")
        return original(ticker, session, now=now, data_root=data_root, downloader=downloader)

    monkeypatch.setattr(on_demand, "first_download", guarded)


@pytest.fixture(autouse=True)
def isolated_forecast_summaries(tmp_path, monkeypatch):
    """Saved forecast summaries go to a temporary folder, never the real data folder."""
    from src import forecast_summary
    monkeypatch.setenv(forecast_summary.CACHE_ENV, str(tmp_path / "forecast_summaries"))
