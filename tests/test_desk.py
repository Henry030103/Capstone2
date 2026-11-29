"""Synthetic-only tests of the My desk logic: changes, alerts, guess results and the scorecard."""

import pandas as pd
import pytest

from src import desk


def snap(date="2026-11-27", close=100.0, risk="Medium", direction="Bearish", change_pct=1.0):
    return {"date": date, "close": close, "risk": risk, "direction": direction, "change_pct": change_pct}


# ------------------------------------------------------------------ what changed

def test_no_changes_gives_no_lines():
    now = {"AAPL": snap()}
    assert desk.change_lines({"AAPL": snap()}, now) == []


def test_price_risk_and_direction_changes_are_reported_in_one_sentence_per_stock():
    before = {"NVDA": snap(date="2026-11-24", close=100.0, risk="Medium", direction="Bearish")}
    now = {"NVDA": snap(date="2026-11-27", close=92.0, risk="High", direction="Bullish")}
    lines = desk.change_lines(before, now)
    assert lines == ["NVDA: closed down 8.0% since 2026-11-24; risk level went Medium → High; "
                     "next-day direction forecast changed Bearish → Bullish."]


def test_price_move_is_only_reported_when_newer_data_exists():
    before = {"AAPL": snap(date="2026-11-27", close=100.0)}
    assert desk.change_lines(before, {"AAPL": snap(date="2026-11-27", close=105.0)}) == []
    up = desk.change_lines(before, {"AAPL": snap(date="2026-11-28", close=105.0)})
    assert "closed up 5.0% since 2026-11-27" in up[0]


def test_unchanged_close_is_described_without_an_amount():
    lines = desk.change_lines({"A": snap(date="2026-11-26", close=10.0)}, {"A": snap(date="2026-11-27", close=10.0)})
    assert "closed unchanged since 2026-11-26" in lines[0]


def test_new_stocks_are_listed_once_at_the_end():
    lines = desk.change_lines({"AAPL": snap()}, {"AAPL": snap(risk="High"), "MSFT": snap(), "TSLA": snap()})
    assert lines[-1] == "New on your watchlist since your last visit: MSFT, TSLA."
    assert len(lines) == 2


def test_symbols_are_used_for_display():
    lines = desk.change_lines({"MY.1155": snap(risk="Low")}, {"MY.1155": snap(risk="High")}, {"MY.1155": "MAYBANK"})
    assert lines[0].startswith("MAYBANK:")


def test_missing_stored_values_never_crash_or_invent_changes():
    before = {"A": {"date": None, "close": None, "risk": None, "direction": None}}
    assert desk.change_lines(before, {"A": snap()}) == []


def test_stored_snapshot_drops_the_alert_only_field():
    stored = desk.to_stored_snapshot({"A": snap(change_pct=7.0)})
    assert stored == {"A": {"date": "2026-11-27", "close": 100.0, "risk": "Medium", "direction": "Bearish"}}


# ------------------------------------------------------------------ alerts

def test_risk_high_rule_fires_only_when_the_level_is_high():
    notes = {"A": {"rules": {"risk_high": True, "move_pct": None}}}
    assert desk.triggered_alerts(notes, {"A": snap(risk="High")}) == ["A: the risk level is High."]
    assert desk.triggered_alerts(notes, {"A": snap(risk="Medium")}) == []


def test_move_rule_uses_the_absolute_size_and_includes_the_limit():
    notes = {"A": {"rules": {"risk_high": False, "move_pct": 5.0}}}
    assert desk.triggered_alerts(notes, {"A": snap(change_pct=-5.4)}) == [
        "A: moved -5.4% in the latest session (your alert is at 5%)."]
    assert desk.triggered_alerts(notes, {"A": snap(change_pct=4.9)}) == []
    assert desk.triggered_alerts(notes, {"A": snap(change_pct=5.0)}) != []


def test_alerts_only_for_stocks_that_are_shown_and_have_rules():
    notes = {"GONE": {"rules": {"risk_high": True}}, "A": {"note": "x"}}
    assert desk.triggered_alerts(notes, {"A": snap(risk="High")}) == []


def test_missing_change_data_never_fires_a_move_alert():
    notes = {"A": {"rules": {"move_pct": 1.0}}}
    assert desk.triggered_alerts(notes, {"A": snap(change_pct=None)}) == []


# ------------------------------------------------------------------ guess results

def frame(rows):
    return pd.DataFrame({"Date": pd.to_datetime([d for d, _ in rows]), "Close": [c for _, c in rows]})


def test_actual_direction():
    f = frame([("2026-11-26", 100.0), ("2026-11-27", 103.0), ("2026-11-30", 101.0), ("2026-12-01", 101.0)])
    assert desk.actual_direction(f, "2026-11-26", "2026-11-27") == "Bullish"
    assert desk.actual_direction(f, "2026-11-27", "2026-11-30") == "Bearish"
    assert desk.actual_direction(f, "2026-11-30", "2026-12-01") == "Unchanged"


def test_actual_direction_is_unknown_until_both_days_are_saved():
    f = frame([("2026-11-26", 100.0), ("2026-11-27", 103.0)])
    assert desk.actual_direction(f, "2026-11-26", "2026-12-05") is None      # target day not saved yet
    assert desk.actual_direction(f, "2026-11-20", "2026-11-27") is None      # start day not saved
    assert desk.actual_direction(f, "2026-11-26", "2026-11-27") == "Bullish"


def test_actual_direction_handles_empty_or_odd_frames():
    assert desk.actual_direction(None, "a", "b") is None
    assert desk.actual_direction(pd.DataFrame(), "2026-11-26", "2026-11-27") is None
    assert desk.actual_direction(pd.DataFrame({"x": [1]}), "2026-11-26", "2026-11-27") is None
    bad = pd.DataFrame({"Date": ["2026-11-26", "2026-11-27"], "Close": ["n/a", 5]})
    assert desk.actual_direction(bad, "2026-11-26", "2026-11-27") is None


def g(**kw):
    base = {"id": 1, "ticker": "AAPL", "input_date": "2026-11-26", "target_date": "2026-11-27", "guess": "Bullish",
            "model_direction": "Bearish", "actual": None}
    base.update(kw)
    return base


def test_pending_resolutions_only_for_open_guesses_with_saved_data():
    f = frame([("2026-11-26", 100.0), ("2026-11-27", 103.0)])
    guesses = [g(id=1), g(id=2, actual="Bullish"), g(id=3, ticker="MSFT"), g(id=4, target_date="2026-12-09"),
               g(id=None)]
    assert desk.pending_resolutions(guesses, {"AAPL": f}) == [(1, "Bullish")]


def test_scorecard_counts():
    guesses = [
        g(id=1, guess="Bullish", model_direction="Bearish", actual="Bullish"),     # you right, model wrong
        g(id=2, guess="Bearish", model_direction="Bearish", actual="Bearish"),     # both right
        g(id=3, guess="Bullish", model_direction="Bullish", actual="Bearish"),     # both wrong
        g(id=4, guess="Bearish", model_direction="Bullish", actual="Bullish"),     # model right, you wrong
        g(id=5, guess="Bullish", actual="Unchanged"),                              # not scored
        g(id=6, actual=None),                                                      # still open
    ]
    card = desk.scorecard(guesses)
    assert card == {"resolved": 4, "you_correct": 2, "model_compared": 4, "model_correct": 2,
                    "you_beat_model": 1, "model_beat_you": 1, "open": 1, "unchanged": 1}


def test_scorecard_with_no_guesses_and_without_model_values():
    assert desk.scorecard([])["resolved"] == 0
    card = desk.scorecard([g(model_direction=None, actual="Bullish")])
    assert card["you_correct"] == 1 and card["model_compared"] == 0 and card["you_beat_model"] == 0


def test_result_text():
    assert desk.result_icon(g()) == "Waiting for the close"
    assert desk.result_icon(g(actual="Bullish")) == "You were right"
    assert desk.result_icon(g(actual="Bearish")) == "You were wrong"
    assert desk.result_icon(g(actual="Unchanged")) == "Unchanged: not scored"
