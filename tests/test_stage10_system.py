"""Stage 10 system tests: the whole dashboard on the REAL saved data and the REAL saved model.

Unlike the other dashboard tests (synthetic data), these run the user's journey end to end:
saved monitoring data -> validation -> features -> saved model -> SHAP explanation -> page.

* They skip on a fresh clone, where the local ``data/`` folder does not exist.
* All network access is blocked, so the pages must work from saved data alone.
* Every data and model file must be byte-for-byte unchanged afterwards. The shared test
  setup (conftest.py) already sends the dashboard's own writes (viewing log, forecast
  history) to a temporary folder; the Signal history tests read a temporary COPY of the
  real forecast history database.
"""

from datetime import date
import hashlib
import socket

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from config.datasets import PROJECT_ROOT
from config.stocks import DASHBOARD_STOCKS
from src import markets, storage
from test_dashboard import APP_PATH

DATA = PROJECT_ROOT / "data"
MODELS = PROJECT_ROOT / "models"
pytestmark = pytest.mark.skipif(not (DATA / "monitoring" / "AAPL").exists(),
                                reason="real saved data not present (fresh clone)")

ALLOWED_TO_CHANGE = ("data/assistant/",)   # usage counter of the separate live chatbox check only


def _hashes() -> dict[str, str]:
    result = {}
    for root in (DATA, MODELS):
        for path in sorted(root.rglob("*")):
            relative = path.relative_to(PROJECT_ROOT).as_posix()
            if path.is_file() and not relative.startswith(ALLOWED_TO_CHANGE) and not relative.endswith(".lock"):
                result[relative] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


@pytest.fixture(scope="module")
def protected():
    before = _hashes()
    yield before
    after = _hashes()
    changed = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    assert not changed, f"protected files changed: {changed[:10]}"


@pytest.fixture
def offline(monkeypatch):
    attempts = []

    original = socket.socket.connect

    def refuse(self, address, *args, **kwargs):
        if isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1", "localhost"):
            return original(self, address, *args, **kwargs)     # Streamlit's own local event-loop pipe
        attempts.append(address)
        raise OSError("network blocked by Stage 10 system test")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    return attempts


@pytest.fixture
def real_history_copy(isolated_history_database):
    """Point the dashboard at a copy of the real forecast history (the original is never opened)."""
    import shutil
    real = DATA / "history" / "predictions.sqlite3"
    if not real.exists():
        pytest.skip("no saved forecast history")
    isolated_history_database.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(real, isolated_history_database)
    return isolated_history_database


def _run(app):
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    return app


def _texts(app) -> str:
    parts = [e.value for e in list(app.markdown) + list(app.caption) + list(app.info) + list(app.warning)
             + list(app.subheader) + list(app.header)]
    parts += [str(e.proto.body) for e in app.get("html")]
    return " ".join(str(p) for p in parts)


def _open(ticker: str) -> AppTest:
    app = AppTest.from_file(str(APP_PATH), default_timeout=120)
    _run(app)
    if markets.is_bursa(ticker):
        app.selectbox(key="market").set_value("MY")
        _run(app)
    app.selectbox(key="selected_stock").set_value(ticker)
    return _run(app)


def _saved_last_date(ticker: str) -> str:
    frame, _ = storage.load_monitoring(ticker)
    return pd.Timestamp(frame["Date"].max()).date().isoformat()


# The proposal's user journey (Section 3.2.2): select a stock, check when its data were last
# updated, review the signal and its reliability, then examine the chart and SHAP explanation.
@pytest.mark.parametrize("ticker", list(DASHBOARD_STOCKS) + ["MY.1155"])
def test_user_journey_on_real_data(ticker, protected, offline):
    if not (DATA / "monitoring" / ticker).exists():
        pytest.skip(f"{ticker} has no saved data")
    app = _open(ticker)
    text = _texts(app)
    # 1. the selected stock is the one shown
    assert app.selectbox(key="selected_stock").value == ticker
    # 2. the latest saved data date is visible
    assert _saved_last_date(ticker) in text
    # 3. both signals are shown, each with a reliability statement in words
    assert "RISK LEVEL" in text and "RELIABILITY" in text
    assert ("PREDICTED DIRECTION" in text) or ("Prediction unavailable" in text)
    if "PREDICTED DIRECTION" in text:
        assert ("Bullish (up)" in text) or ("Bearish (down)" in text)   # text, not colour alone
        assert "Target trading date" in text
    # 4. price chart and the SHAP explanation are available
    assert len(app.get("plotly_chart")) >= 1
    assert any(e.label == "Why this prediction?" for e in app.expander) or "Prediction unavailable" in text
    # 5. the responsible-use notice is visible next to the result (a caption, not hidden in an expander),
    #    and nothing offers trading
    from src.dashboard_prediction import RESPONSIBLE_USE_NOTICE
    assert RESPONSIBLE_USE_NOTICE in [c.value for c in app.caption]
    hidden = [c.value for e in app.expander for c in e.caption]          # captions inside collapsed sections
    assert RESPONSIBLE_USE_NOTICE not in hidden
    lower = text.lower()
    assert not any(word in lower for word in ("buy now", "sell now", "place order", "brokerage account"))
    # currency matches the market
    close = next(m for m in app.metric if m.label.startswith("Adjusted close"))
    assert close.value.startswith("RM" if markets.is_bursa(ticker) else "$")
    assert offline == [], f"page tried to reach the network: {offline}"


TAB_CHECKS = {
    "Overview": "Adjusted prices in",
    "Intraday": "Intraday",
    "Technical indicators": "Technical",
    "Signal history": "Each forecast is stored once and never edited",
    "History": "",
    "Data quality": "",
    "About": "decision-support information only",
}


@pytest.mark.parametrize("ticker", ["AAPL", "MY.1155"])
def test_every_tab_renders_on_real_data(ticker, protected, offline):
    if not (DATA / "monitoring" / ticker).exists():
        pytest.skip(f"{ticker} has no saved data")
    app = _open(ticker)
    assert [tab.label for tab in app.tabs][:7] == list(TAB_CHECKS)
    for tab, expected in TAB_CHECKS.items():
        app.session_state["market_tabs"] = tab
        _run(app)
        assert expected in _texts(app), tab
    assert offline == []


def test_signal_history_shows_recorded_and_retrospective_results_on_real_data(protected, offline,
                                                                              real_history_copy):
    app = _open("AAPL")
    app.session_state["market_tabs"] = "Signal history"
    _run(app)
    app.radio(key="signal_history_kind").set_value("Retrospective (post-research)")
    _run(app)
    text = _texts(app)
    assert "Previous-direction baseline on the same rows" in text and "Retrospective forecasts were calculated" in text
    table = next(d.value for d in app.dataframe if "Status" in d.value.columns)
    assert len(table) > 100 and set(table["Stock"]) == {"AAPL"}
    app.multiselect(key="signal_history_status").set_value(["correct"])
    _run(app)
    table = next(d.value for d in app.dataframe if "Status" in d.value.columns)
    assert set(table["Status"]) == {"Correct"}


def test_bursa_signal_history_explains_it_records_the_five_evaluated_stocks(protected, offline):
    if not (DATA / "monitoring" / "MY.1155").exists():
        pytest.skip("Maybank has no saved data")
    app = _open("MY.1155")
    app.session_state["market_tabs"] = "Signal history"
    _run(app)
    assert "records the five evaluated stocks only" in _texts(app)


def test_watchlist_renders_on_real_data(protected, offline):
    app = _open("AAPL")
    app.segmented_control(key="main_view").set_value("Watchlist")
    _run(app)
    assert len(app.dataframe) >= 1
    assert offline == []


def test_saved_model_and_research_evaluation_are_the_locked_versions():
    """The locked Stage 4 evaluation is preserved: Macro F1 0.499 and the selection lock still verify."""
    import json
    folder = next(MODELS.glob("stage4_daily-v1_*"))
    evaluation = json.loads((folder / "final_evaluation.json").read_text(encoding="utf-8"))
    assert round(evaluation["model"]["overall"]["macro_f1"], 3) == 0.499
    assert evaluation["coverage"]["sample_count"] == 1838
    assert (folder / "selection_lock.json").exists()
    assert evaluation["status"] == "complete" and evaluation["test_policy"].startswith("One evaluation")
