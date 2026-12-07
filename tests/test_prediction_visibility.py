"""Synthetic UI placement checks; never load or fit the research experiment."""

from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from config.stocks import RESEARCH_STOCKS
from src import dashboard, prediction


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"
PANEL_TITLE = "Next Trading Day Direction"


def result_for(ticker):
    index = list(RESEARCH_STOCKS).index(ticker)
    direction = "Bullish" if index % 2 == 0 else "Bearish"
    probability = .61 + .017 * index
    bullish = probability if direction == "Bullish" else 1 - probability
    return {
        "status": "available" if ticker == "AAPL" else "historical",
        "direction": direction, "probability": probability,
        "probabilities": {"Bearish": 1 - bullish, "Bullish": bullish},
        "input_date": "2026-01-02", "target_date": "2026-01-05",
        "freshness": "Up to date - completed daily data",
        "latest_completed_session": "2026-01-02",
        "generated_at_local": "2026-01-03T09:01:02+08:00",
        "generation_timezone": "Asia/Kuala_Lumpur",
        "model_version": "synthetic-visibility-v1", "model_type": "Synthetic model",
    }


def metadata():
    return {
        "model_version": "synthetic-visibility-v1", "model_type": "Synthetic model",
        "supported_tickers": list(RESEARCH_STOCKS),
        "training_coverage": {"feature_start": "2016-04-01", "feature_end": "2024-07-01"},
        "test_coverage": {"feature_start": "2024-07-03", "feature_end": "2025-12-30"},
        "final_test_metrics": {"overall": {"macro_f1": .511, "balanced_accuracy": .515}},
    }


@pytest.fixture
def visible_backend(monkeypatch):
    frames = {}
    for index, ticker in enumerate(RESEARCH_STOCKS):
        base = 100 + index * 20
        frames[ticker] = pd.DataFrame({
            "Ticker": [ticker] * 3,
            "Date": pd.to_datetime(["2025-12-30", "2025-12-31", "2026-01-02"]),
            "Open": [base, base + 1, base + 2],
            "High": [base + 3, base + 4, base + 5],
            "Low": [base - 1, base, base + 1],
            "Close": [base + 1, base + 2, base + 3],
            "Volume": [1000, 1100, 1200],
        })
    state = {"mode": "valid", "inference_calls": []}

    def load(ticker):
        if state["mode"] == "missing":
            raise FileNotFoundError("Synthetic monitoring history is missing")
        if state["mode"] == "invalid":
            raise ValueError("Synthetic invalid OHLCV")
        frame = frames[ticker].copy()
        return frame, {
            "purpose": "monitoring", "ticker": ticker,
            "retrieved_at_utc": "2026-01-03T01:00:00+00:00",
            "quality_report": {"status": "usable", "missing_expected_sessions": []},
            "warnings": [],
        }

    def infer(frame, ticker, *args):
        assert set(frame["Ticker"]) == {ticker}
        state["inference_calls"].append(ticker)
        return result_for(ticker)

    def forbid_refresh(*args, **kwargs):
        pytest.fail("Prediction UI tests must not refresh or collect data")

    monkeypatch.setattr(dashboard.storage, "load_monitoring", load)
    monkeypatch.setattr(dashboard.storage, "monitoring_revision", lambda ticker: state["mode"])
    monkeypatch.setattr(dashboard.market_calendar, "latest_completed_session", lambda: date(2026, 1, 2))
    monkeypatch.setattr(dashboard.collection, "refresh_monitoring", forbid_refresh)
    monkeypatch.setattr(prediction, "predict_monitoring", infer)
    monkeypatch.setattr(prediction, "load_active_metadata", metadata)
    dashboard.load_saved_monitoring.clear()
    yield state
    dashboard.load_saved_monitoring.clear()


def run_app():
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    assert not app.exception, [error.message for error in app.exception]
    return app


def walk(node):
    yield node
    for child in getattr(node, "children", {}).values():
        yield from walk(child)


def assert_panel_order(app):
    panel = app.get_by_key("prediction-panel")
    children = list(app.main.children.values())
    # Direct child identity rules out a panel nested under any tab or chart.
    assert any(child is panel for child in children)
    tabs = app.get_by_key("market_tabs")
    assert any(child is tabs for child in children)
    panel_index = next(i for i, child in enumerate(children) if child is panel)
    tabs_index = next(i for i, child in enumerate(children) if child is tabs)
    metric_blocks = [i for i, child in enumerate(children)
                     if any('class="md-hero"' in str(getattr(getattr(node, "proto", None), "body", "")) for node in walk(child))]
    assert metric_blocks and max(metric_blocks) < panel_index < tabs_index
    # The price chart now sits directly under the price header, still above the forecast panel.
    chart_blocks = [i for i, child in enumerate(children)
                    if any(getattr(node, "type", None) == "plotly_chart" for node in walk(child))]
    assert chart_blocks and min(metric_blocks) < min(chart_blocks) < panel_index
    assert [node.value for node in panel.subheader] == [PANEL_TITLE]
    assert any('class="md-hero"' in str(e.proto.body) for e in app.get("html"))
    assert any(node.label == "Model information" for node in panel.expander)
    return panel


def test_panel_is_above_tabs_and_below_historical_summary_for_all_five_stocks(visible_backend):
    app = run_app()
    for ticker in RESEARCH_STOCKS:
        app.selectbox(key="selected_stock").set_value(ticker).run()
        assert not app.exception
        panel = assert_panel_order(app)
        expected = result_for(ticker)
        text = " ".join(node.value for node in list(panel.markdown) + list(panel.caption))
        assert f'md-value">{expected["direction"]}' in text
        assert f"{expected['probability']:.1%}" in text
        assert "Input trading date:" in text and expected["input_date"] in text
        assert "Target trading date:" in text and expected["target_date"] in text
        assert expected["model_version"] in text
        assert "PREDICTED DIRECTION" in text
        assert "historical accuracy" in text and "guarantee" in text
        assert "Saved final test Macro F1" in text
        if expected["status"] == "historical":
            assert any("Historical / outdated" in node.value for node in panel.warning)
        else:
            assert expected["freshness"] in text
    assert set(visible_backend["inference_calls"]) == set(RESEARCH_STOCKS)


@pytest.mark.parametrize("tab", ["Technical indicators", "History", "About"])
def test_prediction_stays_outside_tabs_after_switching_views_and_chart_period(visible_backend, tab):
    app = run_app()
    app.session_state["market_tabs"] = tab
    app.run()
    assert not app.exception
    panel = assert_panel_order(app)
    before = [node.value for node in panel.markdown]
    next(widget for widget in app.radio if widget.label == "Chart period").set_value("All").run()
    assert not app.exception
    panel = assert_panel_order(app)
    assert [node.value for node in panel.markdown] == before


@pytest.mark.parametrize("failure", ["missing", "invalid"])
def test_early_monitoring_failure_has_visible_labelled_prediction_panel(visible_backend, failure):
    visible_backend["mode"] = failure
    app = run_app()
    panel = app.get_by_key("prediction-panel")
    assert any(child is panel for child in app.main.children.values())
    assert [node.value for node in panel.subheader] == [PANEL_TITLE]
    message = " ".join(node.value for node in panel.info)
    assert "Prediction unavailable" in message
    assert message.strip() != "Prediction unavailable"
    assert not any('md-value">Bullish' in node.value or 'md-value">Bearish' in node.value for node in panel.markdown)
    assert not visible_backend["inference_calls"]


def test_feature_pipeline_unavailable_result_is_visible_above_tabs(visible_backend, monkeypatch):
    monkeypatch.setattr(prediction, "predict_monitoring", lambda *args: {
        "status": "unavailable", "reason": "Latest daily row has insufficient consecutive history",
    })
    app = run_app()
    panel = assert_panel_order(app)
    assert any("Latest daily row has insufficient consecutive history" in node.value for node in panel.info)
    assert not any('class="md-value"' in node.value for node in panel.markdown)
