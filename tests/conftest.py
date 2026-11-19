"""Shared test safety.

Tests never write to the real prediction history, never read the real
assistant usage/log folder, and never see a real Gemini API key, so no test
can call Google even after a key is added to .streamlit/secrets.toml.
"""

import os

import pytest

from src import assistant, history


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
