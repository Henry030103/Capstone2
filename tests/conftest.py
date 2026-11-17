"""Shared test safety: tests never write to the real prediction history database."""

import pytest

from src import history


@pytest.fixture(autouse=True)
def isolated_history_database(tmp_path, monkeypatch):
    path = tmp_path / "history" / "predictions.sqlite3"
    monkeypatch.setenv(history.DATABASE_ENV, str(path))
    yield path
