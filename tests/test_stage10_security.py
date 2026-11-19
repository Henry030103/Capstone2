"""Stage 10 security checks (proposal Section 3.5.4: invalid inputs rejected, safe database
operations, no sensitive personal information collected, keys protected)."""

import ast
from datetime import date
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess

import pytest
from streamlit.testing.v1 import AppTest

from config.datasets import PROJECT_ROOT
from src import assistant, dashboard_assistant, history, storage
from test_dashboard import APP_PATH
from test_dashboard_bursa import backend  # noqa: F401 - shared synthetic backend fixture

SRC = PROJECT_ROOT / "src"
KEY_PATTERN = re.compile(r"AIza[0-9A-Za-z_\-]{35}")      # Google / Gemini API key format
GIT = shutil.which("git")


def _git(*args) -> str:
    return subprocess.run([GIT, *args], cwd=PROJECT_ROOT, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=True).stdout


# --------------------------------------------------------------------------- secrets

@pytest.mark.skipif(GIT is None or not (PROJECT_ROOT / ".git").exists(), reason="not a git checkout")
def test_no_api_key_in_any_commit_and_secrets_file_is_ignored():
    revisions = _git("rev-list", "--all").split()
    assert revisions
    found = []
    for revision in revisions:
        result = subprocess.run([GIT, "grep", "-I", "-E", "-l", r"AIza[0-9A-Za-z_-]{35}", revision],
                                cwd=PROJECT_ROOT, capture_output=True, text=True)
        found += result.stdout.split()
    assert found == [], f"key-like strings committed in: {found}"
    assert ".streamlit/secrets.toml" not in _git("ls-files").split()
    assert _git("check-ignore", ".streamlit/secrets.toml").strip() == ".streamlit/secrets.toml"
    assert "data/monitoring/AAPL/active.json" not in _git("ls-files").split()   # data folder never pushed


def test_key_never_appears_in_messages_errors_or_facts(monkeypatch):
    fake = "AIza" + "x" * 35
    monkeypatch.setattr(assistant, "_secret", lambda name: fake if name == "GEMINI_API_KEY" else None)
    settings = assistant.load_settings()
    assert settings.configured
    assert fake not in repr(settings), "the key must not appear in the settings' printed form"
    error = assistant.AssistantError("auth", "Gemini rejected the key.")
    assert fake not in error.message


# --------------------------------------------------------------------------- database

def _execute_calls():
    for path in SRC.glob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ("execute", "executemany") and node.args:
                yield path.name, node.lineno, node.args[0]


def test_every_sql_statement_uses_placeholders_not_string_formatting():
    calls = list(_execute_calls())
    assert len(calls) >= 5
    for name, line, statement in calls:
        if isinstance(statement, ast.JoinedStr):           # f-string: only the fixed PRAGMA is allowed
            values = [v for v in statement.values if isinstance(v, ast.FormattedValue)]
            names = {n.id for v in values for n in ast.walk(v.value) if isinstance(n, ast.Name)}
            assert names <= {"BUSY_TIMEOUT_SECONDS"}, f"{name}:{line} builds SQL from variables"
        assert not (isinstance(statement, ast.BinOp) and isinstance(statement.op, ast.Mod)), f"{name}:{line} uses %"


def test_hostile_text_is_stored_as_data_not_run_as_sql(tmp_path):
    database = tmp_path / "history.sqlite3"
    hostile = "AAPL'; DROP TABLE predictions; --"
    frame = history.load_history(ticker=hostile, path=database)
    assert frame.empty
    with sqlite3.connect(database) as connection:
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert "predictions" in tables


def test_history_database_holds_no_personal_information():
    personal = re.compile(r"name|email|phone|account|address|user|broker|ip_?addr", re.I)
    with sqlite3.connect(":memory:") as connection:
        connection.executescript(history.SCHEMA)
        tables = [row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        columns = [col[1] for table in tables for col in connection.execute(f"PRAGMA table_info({table})")]
    assert columns and not [c for c in columns if personal.search(c)], columns


# --------------------------------------------------------------------------- inputs

@pytest.mark.parametrize("ticker", ["../../secrets", "..\\..\\x", "AAPL/../../MSFT", "", "A" * 300, "<script>"])
def test_stock_names_cannot_reach_files_outside_the_data_folder(ticker):
    with pytest.raises((ValueError, FileNotFoundError)):
        storage.load_monitoring(ticker)


def test_hostile_watchlist_link_is_ignored_safely(backend):  # noqa: F811
    hostile = ["<script>alert(1)</script>", "'; DROP TABLE predictions;--", "../../etc/passwd",
               "javascript:alert(1)", "%00", "AAPL"] + [f"JUNK{i}" for i in range(5000)]
    app = AppTest.from_file(str(APP_PATH), default_timeout=60)
    app.query_params["watch"] = ",".join(hostile)
    app.run()
    assert not app.exception
    app.segmented_control(key="main_view").set_value("Watchlist")
    app.run()
    assert not app.exception
    assert list(app.dataframe[0].value["Stock"]) == ["AAPL"]
    assert backend["calls"]["first"] == []          # nothing was downloaded for the junk entries


@pytest.mark.parametrize("question", ["", "   ", "x" * 501])
def test_empty_or_oversized_questions_never_reach_the_ai(question, monkeypatch):
    calls = []

    class Provider:
        def generate(self, *args, **kwargs):
            calls.append(args)
            return {"text": "x", "truncated": False}

    settings = assistant.Settings(**{**assistant.load_settings().__dict__, "api_key": "test"})
    with pytest.raises(assistant.AssistantError):
        assistant.ask(question, {"stock": {"ticker": "AAPL"}}, [], settings=settings, provider=Provider())
    assert calls == []


def test_answer_html_and_images_are_shown_as_text():
    answer = 'Price $5 <script>alert(1)</script> ![x](https://tracker.example/p.png) <img src=x onerror=alert(1)>'
    shown = dashboard_assistant._escape_markdown(answer)
    assert r"\$5" in shown
    assert "![" not in shown and r"!\[" in shown
