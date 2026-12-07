"""Saved forecast summaries (fast Watchlist), the direction arrow and the coin-flip wording."""

import json

from src import forecast_summary, prediction
from src.dashboard_gauges import direction_dial
from src.dashboard_prediction import coin_flip_text


def _result(direction="Bullish", extreme=None, status="available"):
    return {"status": status, "direction": direction, "input_range": {"extreme": extreme or []},
            "input_date": "2026-12-04", "target_date": "2026-12-07", "explanation_input": {"x": 1.0}}


def test_summary_keeps_only_what_the_watchlist_shows():
    summary = forecast_summary.summarise(_result(extreme=[{"feature": "rsi_14"}]))
    assert summary == {"direction": "Bullish", "out_of_range": True,
                       "input_date": "2026-12-04", "target_date": "2026-12-07"}
    assert forecast_summary.summarise({"status": "unavailable", "reason": "no data"}) is None


def test_saved_summary_is_used_only_while_data_and_model_match():
    forecast_summary.save("AAPL", "data-v1", "model-v1", _result("Bearish"))
    assert forecast_summary.load("AAPL", "data-v1", "model-v1")["direction"] == "Bearish"
    assert forecast_summary.load("AAPL", "data-v2", "model-v1") is None      # new prices
    assert forecast_summary.load("AAPL", "data-v1", "model-v2") is None      # new model
    assert forecast_summary.load("MSFT", "data-v1", "model-v1") is None


def test_broken_or_missing_files_are_ignored(monkeypatch):
    path = forecast_summary.cache_dir() / "AAPL.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{not json", encoding="utf-8")
    assert forecast_summary.load("AAPL", "d", "m") is None
    path.write_text(json.dumps({"schema": 99}), encoding="utf-8")
    assert forecast_summary.load("AAPL", "d", "m") is None
    forecast_summary.save("AAPL", "missing", "m", _result())           # no data version: nothing saved
    assert forecast_summary.load("AAPL", "missing", "m") is None


def test_direction_summary_works_it_out_once_then_reuses_it(monkeypatch):
    calls = []
    monkeypatch.setattr(prediction, "model_revision", lambda: "model-v1")
    monkeypatch.setattr(prediction, "predict_monitoring",
                        lambda frame, ticker, revision, quality: calls.append(ticker) or _result("Bearish"))
    first = forecast_summary.direction_summary(None, "NVDA", "data-v1", None)
    second = forecast_summary.direction_summary(None, "NVDA", "data-v1", None)
    assert first == second and first["direction"] == "Bearish" and calls == ["NVDA"]
    forecast_summary.direction_summary(None, "NVDA", "data-v2", None)   # newer prices: worked out again
    assert calls == ["NVDA", "NVDA"]


def test_unavailable_forecasts_are_not_saved(monkeypatch):
    calls = []
    monkeypatch.setattr(prediction, "model_revision", lambda: "model-v1")
    monkeypatch.setattr(prediction, "predict_monitoring",
                        lambda *args: calls.append(1) or {"status": "unavailable", "reason": "too short"})
    for _ in range(2):
        outcome = forecast_summary.direction_summary(None, "AAPL", "data-v1", None)
        assert outcome == {"status": "unavailable", "reason": "too short"}
    assert len(calls) == 2


def test_remember_saves_what_the_stock_page_showed(monkeypatch):
    monkeypatch.setattr(prediction, "model_revision", lambda: "model-v1")
    forecast_summary.remember("GOOGL", "data-v1", _result("Bullish"))
    assert forecast_summary.load("GOOGL", "data-v1", "model-v1")["direction"] == "Bullish"


def test_tests_never_write_to_the_real_data_folder():
    from config.datasets import DATA_ROOT
    assert DATA_ROOT not in forecast_summary.cache_dir().parents


def test_direction_dial_differs_by_direction_and_has_a_text_alternative():
    up, down, other = direction_dial("Bullish"), direction_dial("Bearish"), direction_dial("Neutral")
    assert len({up, down, other}) == 3
    assert 'alt="Direction dial: up (bullish)' in up and 'alt="Direction dial: down (bearish)' in down
    assert "not confidence" in up and "<script" not in up


def test_coin_flip_wording_is_plain_and_honest():
    assert coin_flip_text(50) == "Right about 50 of 100 times in testing: about the same as a coin flip."
    assert "a little better than a coin flip" in coin_flip_text(54)
    assert "Not yet tested" in coin_flip_text(None)
