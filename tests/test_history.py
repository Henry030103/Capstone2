"""Stage 7 history rules with synthetic forecasts; never the real database or model."""

from datetime import date, datetime, timedelta, timezone
import json
import sqlite3

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from config.features import FEATURE_COLUMNS
from src import history, prediction
from src.market_calendar import expected_sessions


INPUT, TARGET = date(2026, 3, 2), date(2026, 3, 3)          # Monday -> Tuesday
NIGHT_BEFORE = datetime(2026, 3, 3, 1, 0, tzinfo=timezone.utc)   # after Monday close, before Tuesday open
DURING_TARGET = datetime(2026, 3, 3, 16, 0, tzinfo=timezone.utc)  # Tuesday 11:00 New York
AFTER_TARGET = datetime(2026, 3, 4, 1, 0, tzinfo=timezone.utc)


def forecast(**changes):
    features = {name: 0.01 for name in FEATURE_COLUMNS}
    result = {"status": "available", "ticker": "AAPL", "input_date": INPUT.isoformat(),
              "target_date": TARGET.isoformat(), "label": 1, "direction": "Bullish", "probability": .6,
              "probabilities": {"Bearish": .4, "Bullish": .6}, "explanation_input": {**features, "Ticker": "AAPL"},
              "model_version": "synthetic-v1", "model_revision": "rev-1", "monitoring_revision": "mon-1",
              "generated_at_utc": datetime(2026, 3, 2, 23, 0, tzinfo=timezone.utc).isoformat()}
    return {**result, **changes}


def prices(closes: dict) -> pd.DataFrame:
    days = sorted(closes)
    return pd.DataFrame({"Date": pd.to_datetime(days), "Ticker": "AAPL", "Open": 1.0, "High": 1.0,
                         "Low": 1.0, "Close": [closes[d] for d in days], "Volume": 1})


def test_recorded_forecast_saved_once_and_survives_reopen(isolated_history_database):
    first = history.record_prediction(forecast(), now=NIGHT_BEFORE)
    second = history.record_prediction(forecast(generated_at_utc=NIGHT_BEFORE.isoformat(),
                                                monitoring_revision="mon-2"), now=NIGHT_BEFORE)
    assert first["status"] == "saved" and second["status"] == "already_saved"
    assert first["prediction_id"] == second["prediction_id"]
    rows = history.load_history()
    assert len(rows) == 1
    assert rows.iloc[0]["monitoring_revision"] == "mon-1"   # first forecast kept
    assert rows.iloc[0]["status"] == "pending"
    assert isolated_history_database.exists()


def test_recorded_refused_once_target_session_opens():
    with pytest.raises(history.HistoryError, match="already opened"):
        history.record_prediction(forecast(), now=DURING_TARGET)
    assert history.load_history().empty


def test_early_close_and_dst_use_official_session_times():
    # 2026-11-27 is the day after Thanksgiving (13:00 New York close).
    open_time, close_time = history.session_times(date(2026, 11, 27))
    assert close_time == datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)
    assert open_time == datetime(2026, 11, 27, 14, 30, tzinfo=timezone.utc)
    summer_open, _ = history.session_times(date(2026, 7, 1))
    assert summer_open == datetime(2026, 7, 1, 13, 30, tzinfo=timezone.utc)


@pytest.mark.parametrize("changes,match", [
    ({"ticker": "META", "explanation_input": {"Ticker": "META"}}, "five evaluated"),
    ({"target_date": "2026-03-04"}, "session after"),
    ({"direction": "Bearish"}, "direction"),
    ({"probabilities": {"Bearish": .5, "Bullish": .6}}, "probabilities"),
    ({"generated_at_utc": "2026-03-02T15:00:00+00:00"}, "before its input session closed"),
    ({"model_revision": ""}, "model_revision"),
    ({"explanation_input": {"return_1d": float("nan"), "Ticker": "AAPL"}}, "not finite"),
])
def test_invalid_forecasts_rejected(changes, match):
    with pytest.raises(history.HistoryError, match=match):
        history.record_prediction(forecast(**changes), now=NIGHT_BEFORE)


def test_predictions_and_outcomes_are_append_only(isolated_history_database):
    history.record_prediction(forecast(), now=NIGHT_BEFORE)
    history.resolve_pending("AAPL", prices({INPUT: 100.0, TARGET: 101.0}), "mon-2", now=AFTER_TARGET)
    connection = sqlite3.connect(isolated_history_database)
    for statement in ("UPDATE predictions SET direction = 'Bearish'", "DELETE FROM predictions",
                      "UPDATE outcomes SET status = 'incorrect'", "DELETE FROM outcomes"):
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(statement)
    connection.close()


def test_outcome_not_attached_before_target_close_or_data():
    history.record_prediction(forecast(), now=NIGHT_BEFORE)
    before = history.resolve_pending("AAPL", prices({INPUT: 100.0}), "mon-1", now=DURING_TARGET)
    assert before == {"resolved": 0, "still_pending": 1}
    no_data_yet = history.resolve_pending("AAPL", prices({INPUT: 100.0}), "mon-1", now=AFTER_TARGET)
    assert no_data_yet == {"resolved": 0, "still_pending": 1}
    assert history.load_history().iloc[0]["status"] == "pending"


@pytest.mark.parametrize("target_close,status,reason,actual", [
    (101.0, "correct", "compared_closes", 1),
    (99.0, "incorrect", "compared_closes", 0),
    (100.0, "unresolvable", "equal_close", None),
])
def test_outcome_uses_stage3_label_rule(target_close, status, reason, actual):
    history.record_prediction(forecast(), now=NIGHT_BEFORE)
    history.resolve_pending("AAPL", prices({INPUT: 100.0, TARGET: target_close}), "mon-2", now=AFTER_TARGET)
    row = history.load_history().iloc[0]
    assert (row["status"], row["reason"]) == (status, reason)
    assert (None if pd.isna(row["actual_label"]) else int(row["actual_label"])) == actual
    assert row["input_close"] == 100.0


def test_missing_target_session_in_later_data_is_unresolvable():
    history.record_prediction(forecast(), now=NIGHT_BEFORE)
    later = date(2026, 3, 4)
    history.resolve_pending("AAPL", prices({INPUT: 100.0, later: 102.0}), "mon-2",
                            now=datetime(2026, 3, 5, 1, 0, tzinfo=timezone.utc))
    row = history.load_history().iloc[0]
    assert (row["status"], row["reason"]) == ("unresolvable", "missing_target_session")


def test_outcome_is_final_after_resolution():
    history.record_prediction(forecast(), now=NIGHT_BEFORE)
    history.resolve_pending("AAPL", prices({INPUT: 100.0, TARGET: 101.0}), "mon-2", now=AFTER_TARGET)
    again = history.resolve_pending("AAPL", prices({INPUT: 100.0, TARGET: 90.0}), "mon-3", now=AFTER_TARGET)
    assert again["resolved"] == 0
    assert history.load_history().iloc[0]["status"] == "correct"


def test_retrospective_boundaries_enforced():
    end = date(2025, 12, 31)
    with pytest.raises(history.HistoryError, match="locked research"):
        history.record_prediction(forecast(), history.RETROSPECTIVE, now=AFTER_TARGET)
    with pytest.raises(history.HistoryError, match="locked research"):
        history.record_prediction(forecast(), history.RETROSPECTIVE, now=AFTER_TARGET,
                                  research_end_date=INPUT)
    with pytest.raises(history.HistoryError, match="completed target"):
        history.record_prediction(forecast(), history.RETROSPECTIVE, now=NIGHT_BEFORE, research_end_date=end)
    saved = history.record_prediction(forecast(), history.RETROSPECTIVE, now=AFTER_TARGET, research_end_date=end)
    assert saved["status"] == "saved"


def test_recorded_and_retrospective_kept_apart_and_never_summarised_together():
    end = date(2025, 12, 31)
    history.record_prediction(forecast(), now=NIGHT_BEFORE)
    history.record_prediction(forecast(), history.RETROSPECTIVE, now=AFTER_TARGET, research_end_date=end)
    assert len(history.load_history()) == 2
    assert len(history.load_history(kind=history.RECORDED)) == 1
    with pytest.raises(history.HistoryError, match="separately"):
        history.summarize(history.load_history())


def test_summary_compares_model_with_previous_direction_baseline():
    end = date(2025, 12, 31)
    days = expected_sessions(date(2026, 3, 2), date(2026, 3, 20))
    closes = {day: 100.0 + i for i, day in enumerate(days)}           # always rising -> actual Bullish
    for position, (day, target) in enumerate(zip(days[:4], days[1:5])):
        label = position % 2                                           # model right half the time
        history.record_prediction(
            forecast(input_date=day.isoformat(), target_date=target.isoformat(), label=label,
                     direction=history.DIRECTIONS[label],
                     probabilities={"Bearish": .4, "Bullish": .6} if label else {"Bearish": .6, "Bullish": .4},
                     generated_at_utc=datetime.combine(target, datetime.min.time(), timezone.utc).isoformat()),
            history.RETROSPECTIVE, now=datetime(2026, 3, 21, tzinfo=timezone.utc), research_end_date=end)
    history.resolve_pending("AAPL", prices(closes), "mon-2", now=datetime(2026, 3, 21, tzinfo=timezone.utc))
    summary = history.summarize(history.load_history(kind=history.RETROSPECTIVE))
    assert summary["scored"] == 4 and summary["correct"] == 2
    assert summary["model"]["accuracy"] == .5
    assert summary["baseline"]["accuracy"] == 1.0                     # return_1d 0.01 >= 0 -> Bullish


def test_retrospective_results_only_after_research_and_completed_targets():
    days = expected_sessions(date(2025, 9, 1), date(2026, 2, 27))
    close = 100 + np.arange(len(days)) * .2 + np.sin(np.arange(len(days)))
    frame = pd.DataFrame({"Date": pd.to_datetime(days), "Ticker": "AAPL", "Open": close - .1,
                          "High": close + 2, "Low": close - 2, "Close": close,
                          "Volume": 1000 + np.arange(len(days))})

    class Fixed:
        classes_ = np.asarray([0, 1])

        def predict_proba(self, row):
            return np.asarray([[.45, .55]])

    from config.features import feature_configuration
    from config.stocks import RESEARCH_STOCKS
    metadata = {"model_version": "synthetic-v1", "model_type": "Synthetic",
                "selected_features": list(FEATURE_COLUMNS), "input_columns": [*FEATURE_COLUMNS, "Ticker"],
                "supported_tickers": list(RESEARCH_STOCKS), "feature_configuration": feature_configuration(),
                "class_mapping": {"Bearish": 0, "Bullish": 1}, "threshold": 0.5,
                "test_coverage": {"feature_end": "2025-12-30", "target_end": "2025-12-31"}}
    now = datetime(2026, 2, 20, 23, 0, tzinfo=timezone.utc)            # Feb 20 is complete
    results = history.retrospective_results(frame, "AAPL", Fixed(), metadata, "mon-1", "rev-1", now=now)
    inputs = [date.fromisoformat(r["input_date"]) for r in results]
    targets = [date.fromisoformat(r["target_date"]) for r in results]
    assert inputs and min(inputs) > date(2025, 12, 31)
    assert max(targets) <= date(2026, 2, 20)
    for result in results:
        saved = history.record_prediction(result, history.RETROSPECTIVE, now=now,
                                          research_end_date=date(2025, 12, 31))
        assert saved["status"] == "saved"
    stored = history.load_history(kind=history.RETROSPECTIVE)
    assert len(stored) == len(results)
    assert set(json.loads(json.dumps(list(stored["direction"])))) == {"Bullish"}


def test_corrupt_database_reports_history_error(isolated_history_database):
    isolated_history_database.parent.mkdir(parents=True, exist_ok=True)
    isolated_history_database.write_bytes(b"this is not a database" * 100)
    with pytest.raises(history.HistoryError):
        history.load_history()


def test_command_line_rejects_unsupported_stock():
    with pytest.raises(SystemExit):
        history.main(["record", "--ticker", "META"])


PANEL_APP = """
import pandas as pd
from src.dashboard_prediction import render_prediction
render_prediction(pd.DataFrame(), 'AAPL', 'synthetic-monitoring', {})
"""


def panel_result():
    generated = datetime.now(timezone.utc)
    return {**forecast(), "freshness": "Up to date - completed daily data",
            "latest_completed_session": INPUT.isoformat(), "generated_at_local": generated.isoformat(),
            "generation_timezone": "Asia/Kuala_Lumpur", "model_type": "Synthetic"}


def test_panel_still_shows_forecast_when_history_database_is_broken(monkeypatch, isolated_history_database):
    isolated_history_database.parent.mkdir(parents=True, exist_ok=True)
    isolated_history_database.write_bytes(b"garbage" * 200)
    monkeypatch.setattr(history, "_now", lambda now: NIGHT_BEFORE)
    monkeypatch.setattr(prediction, "predict_monitoring", lambda *args: panel_result())
    monkeypatch.setattr(prediction, "load_active_metadata", lambda: {"model_version": "synthetic-v1",
                        "model_type": "Synthetic", "supported_tickers": ["AAPL"]})
    app = AppTest.from_string(PANEL_APP, default_timeout=30).run()
    assert not app.exception
    text = " ".join(element.value for element in list(app.markdown) + list(app.caption))
    assert "Bullish" in text and "60.0%" in text
    assert "Not added to Signal history" in text and "unusable" in text   # a short note, not an error page


def test_panel_saves_current_forecast_once(monkeypatch):
    monkeypatch.setattr(history, "_now", lambda now: NIGHT_BEFORE)
    monkeypatch.setattr(prediction, "predict_monitoring", lambda *args: panel_result())
    monkeypatch.setattr(prediction, "load_active_metadata", lambda: {"model_version": "synthetic-v1",
                        "model_type": "Synthetic", "supported_tickers": ["AAPL"]})
    app = AppTest.from_string(PANEL_APP, default_timeout=30).run()
    assert "Saved to Signal history" in " ".join(element.value for element in app.caption)
    app.run()
    assert "Already recorded in Signal history" in " ".join(element.value for element in app.caption)
    assert len(history.load_history(kind=history.RECORDED)) == 1


def test_panel_note_explains_why_a_late_forecast_is_not_recorded(monkeypatch):
    monkeypatch.setattr(prediction, "predict_monitoring", lambda *args: panel_result())
    monkeypatch.setattr(prediction, "load_active_metadata", lambda: {"model_version": "synthetic-v1",
                        "model_type": "Synthetic", "supported_tickers": ["AAPL"]})
    app = AppTest.from_string(PANEL_APP, default_timeout=30).run()
    assert not app.exception
    captions = " ".join(element.value for element in app.caption)
    assert "Not added to Signal history" in captions      # target date 2026-03-03 has long opened
    assert history.load_history().empty
