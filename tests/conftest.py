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
def isolated_assistant(tmp_path, monkeypatch):
    monkeypatch.setenv(assistant.DATA_DIR_ENV, str(tmp_path / "assistant"))
    for name in ("GEMINI_API_KEY", "ASSISTANT_PROVIDER", "ASSISTANT_MODEL", "ASSISTANT_DAILY_LIMIT",
                 "ASSISTANT_SESSION_LIMIT", "ASSISTANT_LOG_CHATS"):
        monkeypatch.delenv(name, raising=False)
    # Only environment variables count in tests; .streamlit/secrets.toml is never read.
    monkeypatch.setattr(assistant, "_secret", lambda name: os.environ.get(name) or None)
    yield tmp_path / "assistant"
