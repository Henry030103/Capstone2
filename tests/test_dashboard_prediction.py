"""Prediction presentation uses saved evidence and performs no training."""

from streamlit.testing.v1 import AppTest

from src import prediction


APP = """
import pandas as pd
from src.dashboard_prediction import render_prediction
render_prediction(pd.DataFrame(), 'AAPL', 'synthetic-monitoring', {})
"""


def synthetic_result(status="available"):
    return {"status": status, "direction": "Bullish", "probability": .623,
            "probabilities": {"Bearish": .377, "Bullish": .623},
            "input_date": "2026-01-16", "target_date": "2026-01-20",
            "freshness": "Up to date - completed daily data", "latest_completed_session": "2026-01-16",
            "generated_at_local": "2026-01-17T05:01:00+08:00", "generation_timezone": "Asia/Kuala_Lumpur",
            "model_version": "synthetic-model-v1", "model_type": "Synthetic test model"}


def synthetic_metadata():
    return {"model_version": "synthetic-model-v1", "model_type": "Synthetic test model",
            "supported_tickers": ["AAPL", "MSFT", "AMZN", "GOOGL", "NVDA"],
            "training_coverage": {"feature_start": "2016-04-01", "feature_end": "2024-07-01"},
            "test_coverage": {"feature_start": "2024-07-03", "feature_end": "2025-12-30"},
            "final_test_metrics": {"overall": {"macro_f1": .511, "balanced_accuracy": .515}}}


def test_prediction_and_saved_model_information_are_distinct(monkeypatch):
    monkeypatch.setattr(prediction, "predict_monitoring", lambda *args: synthetic_result())
    monkeypatch.setattr(prediction, "load_active_metadata", synthetic_metadata)
    app = AppTest.from_string(APP).run()
    assert not app.exception
    text = " ".join(element.value for element in list(app.markdown) + list(app.caption))
    assert "Bullish" in text and "62.3%" in text
    assert "2026-01-16" in text and "2026-01-20" in text
    assert "Asia/Kuala_Lumpur" in text and "synthetic-model-v1" in text
    assert "0.511" in text and "0.515" in text
    assert "separate from the probability" in text
    assert "direction, not movement size" in text
    assert "WHY THIS FORECAST" in text and "Top drivers" in text
    assert "RELIABILITY" not in text and 'md-value">Low<' not in text
    assert "about 50 of 100 correct" in text            # the test result stays in Forecast details
    assert not app.metric


def test_historical_prediction_explicitly_shows_actual_dates(monkeypatch):
    monkeypatch.setattr(prediction, "predict_monitoring", lambda *args: synthetic_result("historical"))
    monkeypatch.setattr(prediction, "load_active_metadata", synthetic_metadata)
    app = AppTest.from_string(APP).run()
    assert not app.exception
    warning = " ".join(element.value for element in app.warning)
    assert "Historical / outdated" in warning
    assert "2026-01-16" in warning and "2026-01-20" in warning
    assert "already completed" in warning


def test_unavailable_is_explained_without_forecast_probability(monkeypatch):
    monkeypatch.setattr(prediction, "predict_monitoring", lambda *args: {"status": "unavailable", "reason": "Insufficient valid history"})
    def missing_model():
        raise FileNotFoundError("No evaluated project model")
    monkeypatch.setattr(prediction, "load_active_metadata", missing_model)
    app = AppTest.from_string(APP).run()
    assert not app.exception
    assert "Prediction unavailable" in app.info[0].value
    assert "Insufficient valid history" in app.info[0].value
    assert all("62.3%" not in element.value for element in app.markdown)


def test_top_drivers_are_plain_names_with_direction_and_skip_stock_identity(monkeypatch):
    from src import dashboard_explanations as de
    features = [
        {"feature": "Ticker", "name": "Stock identity", "contribution": 0.9},
        {"feature": "momentum_5d", "name": "Five-day momentum", "contribution": 0.30},
        {"feature": "macd", "name": "MACD (USD)", "contribution": -0.20},
        {"feature": "return_1d", "name": "One-day return", "contribution": 0.10},
        {"feature": "rsi14", "name": "Wilder RSI (14)", "contribution": 0.01},
    ]
    monkeypatch.setattr(de.ex, "source_reference", lambda: {})
    monkeypatch.setattr(de, "_explanation", lambda *args: {"features": features})
    result = {**synthetic_result(), "explanation_input": {}, "model_revision": "r", "monitoring_revision": "m",
              "probabilities": {"Bearish": .4, "Bullish": .6}, "ticker": "AAPL", "input_date": "2026-01-16",
              "target_date": "2026-01-20", "model_version": "synthetic-model-v1"}
    assert de.top_drivers(result) == [("5-day momentum", True), ("MACD trend", False), ("Latest daily change", True)]
    assert de.top_driver_text(result) == "5-day momentum ↑ · MACD trend ↓ · Latest daily change ↑"
    assert de.top_driver_text({"status": "unavailable"}) == ""
