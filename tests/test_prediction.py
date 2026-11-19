"""Small synthetic inference fixtures; no full research fitting or evaluation."""

from datetime import date, datetime, timedelta, timezone

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.dummy import DummyClassifier
from sklearn.pipeline import Pipeline

from config.features import FEATURE_COLUMNS, feature_configuration
from config.stocks import RESEARCH_STOCKS
from src import prediction, storage
from src.market_calendar import expected_sessions, session_schedule


def model_metadata(version="synthetic-v1"):
    return {"model_version": version, "model_type": "Synthetic test model",
            "selected_features": list(FEATURE_COLUMNS),
            "input_columns": [*FEATURE_COLUMNS, "Ticker"],
            "supported_tickers": list(RESEARCH_STOCKS),
            "feature_configuration": feature_configuration(),
            "class_mapping": {"Bearish": 0, "Bullish": 1}, "threshold": 0.5}


def history(count=80, ticker="AAPL"):
    days = expected_sessions(date(2026, 1, 2), date(2026, 6, 30))[:count]
    close = 100 + np.arange(len(days)) * .2 + np.sin(np.arange(len(days)))
    return pd.DataFrame({"Date": pd.to_datetime(days), "Ticker": ticker,
                         "Open": close - .1, "High": close + 2, "Low": close - 2,
                         "Close": close, "Volume": 1000 + np.arange(len(days))})


class Probabilities:
    def __init__(self, classes=(0, 1), probabilities=(.3, .7)):
        self.classes_ = np.asarray(classes)
        self.probabilities = probabilities
        self.calls = 0

    def predict_proba(self, row):
        self.calls += 1
        return np.asarray([self.probabilities])


@pytest.fixture(autouse=True)
def clear_caches():
    prediction._cached_prediction.clear()
    prediction._load_trusted_model.clear()
    yield
    prediction._cached_prediction.clear()
    prediction._load_trusted_model.clear()


def test_latest_input_uses_allowlist_and_never_future_metadata():
    frame = history()
    frame["Label"] = 1
    frame["TargetDate"] = "2099-01-01"
    frame["NextClose"] = 999999
    frame["Partition"] = "test"
    row, input_date = prediction.prepare_latest_input(frame, "AAPL", model_metadata())
    assert list(row.columns) == [*FEATURE_COLUMNS, "Ticker"]
    assert len(row) == 1
    assert input_date == frame["Date"].max().date()
    assert row["Ticker"].iloc[0] == "AAPL"
    assert np.isfinite(row[list(FEATURE_COLUMNS)].to_numpy()).all()


@pytest.mark.parametrize("change,match", [
    ({"selected_features": ["NextClose"]}, "unapproved"),
    ({"selected_features": ["return_1d", "return_1d"]}, "unapproved"),
    ({"input_columns": [*FEATURE_COLUMNS, "Ticker", "Label"]}, "allowlist"),
    ({"threshold": .6}, "threshold"),
    ({"class_mapping": {"Bearish": 1, "Bullish": 0}}, "mapping"),
    ({"feature_configuration": {}}, "definitions"),
    ({"supported_tickers": ["AAPL", "META"]}, "universe"),
])
def test_metadata_mismatch_rejected(change, match):
    with pytest.raises(prediction.PredictionUnavailable, match=match):
        prediction.validate_model_metadata({**model_metadata(), **change})


def test_unlisted_ticker_has_understandable_reason():
    result = prediction.predict_monitoring(history(ticker="ZZZZQ"), "ZZZZQ", "test")
    assert result["status"] == "unavailable"
    assert "not a listed US or Bursa Malaysia stock" in result["reason"]


def test_scope_is_evaluated_for_five_and_applied_for_other_listed_stocks():
    assert prediction.prediction_scope("AAPL") == "evaluated"
    assert prediction.prediction_scope("TSLA") == "applied"
    assert prediction.checked_ticker("tsla") == "TSLA"


def test_input_range_flags_extreme_inputs_and_never_blocks():
    from config.applied_model import EXTREME_Z
    pipeline, metadata, _ = prediction.load_active_model()
    row, _ = prediction.prepare_latest_input(history(), "AAPL", metadata)
    normal = prediction.input_range(pipeline, row, metadata)
    assert normal["checked"] and normal["extreme"] == []
    extreme_row = row.copy()
    extreme_row.loc[0, "macd"] = 500.0                                     # dollars, far beyond training
    flagged = prediction.input_range(pipeline, extreme_row, metadata)
    assert flagged["extreme"][0]["feature"] == "macd" and flagged["extreme"][0]["sd"] > EXTREME_Z
    unchecked = prediction.input_range(Probabilities(), row, metadata)       # no preprocessing step
    assert unchecked["checked"] is False and unchecked["extreme"] == []


@pytest.mark.parametrize("count", [0, 1, 59])
def test_insufficient_history_never_imputed(count):
    with pytest.raises(prediction.PredictionUnavailable, match="history|60 consecutive"):
        prediction.prepare_latest_input(history(count), "AAPL", model_metadata())


@pytest.mark.parametrize("column,value", [("Close", np.nan), ("Volume", -1), ("High", 1), ("Low", 1000)])
def test_invalid_latest_row_never_backtracks(column, value):
    frame = history()
    frame.loc[frame.index[-1], column] = value
    with pytest.raises(prediction.PredictionUnavailable, match="latest saved session"):
        prediction.prepare_latest_input(frame, "AAPL", model_metadata())


def test_missing_recent_session_restarts_history():
    frame = history().drop(index=65)
    with pytest.raises(prediction.PredictionUnavailable, match="60 consecutive"):
        prediction.prepare_latest_input(frame, "AAPL", model_metadata())


def test_wrong_or_duplicate_stock_keys_rejected():
    frame = history()
    with pytest.raises(prediction.PredictionUnavailable, match="exclusively"):
        prediction.prepare_latest_input(frame, "MSFT", model_metadata())
    with pytest.raises(ValueError, match="Duplicate"):
        prediction.prepare_latest_input(pd.concat([frame, frame.tail(1)]), "AAPL", model_metadata())


@pytest.mark.parametrize("classes,probabilities,expected", [
    ((0, 1), (.5, .5), "Bullish"),
    ((0, 1), (.500001, .499999), "Bearish"),
    ((1, 0), (.7, .3), "Bullish"),
    ((1, 0), (.2, .8), "Bearish"),
])
def test_probability_class_order_and_exact_threshold(classes, probabilities, expected):
    result = prediction.infer_from_row(Probabilities(classes, probabilities), pd.DataFrame({"return_1d": [0.]}))
    assert result["direction"] == expected
    assert result["probability"] == pytest.approx(max(probabilities))
    assert result["probabilities"]["Bullish"] == probabilities[list(classes).index(1)]


@pytest.mark.parametrize("probabilities", [(np.nan, .4), (.8, .8), (-.1, 1.1)])
def test_invalid_probability_output_rejected(probabilities):
    with pytest.raises(prediction.PredictionUnavailable, match="valid class probabilities"):
        prediction.infer_from_row(Probabilities(probabilities=probabilities), pd.DataFrame({"x": [0]}))


@pytest.mark.parametrize("feature_day,target_day", [
    (date(2026, 1, 9), date(2026, 1, 12)),
    (date(2026, 1, 16), date(2026, 1, 20)),
    (date(2026, 7, 2), date(2026, 7, 6)),
    (date(2026, 11, 25), date(2026, 11, 27)),
])
def test_target_next_exchange_session_including_holidays(feature_day, target_day):
    assert prediction.next_session(feature_day) == target_day


def test_expiry_uses_actual_early_close():
    feature = date(2026, 11, 25)
    target = date(2026, 11, 27)
    before = datetime(2026, 11, 27, 17, 59, tzinfo=timezone.utc)
    after = datetime(2026, 11, 27, 18, 0, tzinfo=timezone.utc)
    assert prediction.freshness_status(feature, target, before)["status"] == "available"
    result = prediction.freshness_status(feature, target, after)
    assert result["status"] == "historical"
    assert result["is_expired"] and result["is_stale"]


def test_naive_prediction_time_rejected():
    with pytest.raises(prediction.PredictionUnavailable, match="timezone"):
        prediction.freshness_status(date(2026, 1, 2), date(2026, 1, 5), datetime(2026, 1, 5))


def test_incomplete_input_withheld_before_classifier(monkeypatch):
    frame = history()
    monkeypatch.setattr(prediction, "model_revision", lambda: pytest.fail("Incomplete inputs must not load the model"))
    latest = frame["Date"].max().date()
    before_close = session_schedule(latest, latest)["market_close"].iloc[0].to_pydatetime() - timedelta(minutes=1)
    result = prediction.predict_monitoring(frame, "AAPL", "test", now=before_close)
    assert result["status"] == "unavailable"
    assert "not completed" in result["reason"]


def test_blocking_quality_never_calls_model(monkeypatch):
    monkeypatch.setattr(prediction, "model_revision", lambda: pytest.fail("Invalid quality must not load a model"))
    result = prediction.predict_monitoring(history(), "AAPL", "test", {"status": "failed"})
    assert result["status"] == "unavailable"
    assert "quality" in result["reason"]


def test_cache_invalidates_for_monitoring_and_model_revisions_and_freshness(monkeypatch):
    frame = history()
    model = Probabilities()
    revision = ["model-v1"]
    monkeypatch.setattr(prediction, "load_active_model", lambda: (model, model_metadata(revision[0]), revision[0]))
    monkeypatch.setattr(prediction, "model_revision", lambda: revision[0])
    latest = frame["Date"].max().date()
    now = session_schedule(latest, latest)["market_close"].iloc[0].to_pydatetime()
    first = prediction.predict_monitoring(frame, "AAPL", "monitoring-v1", now=now)
    assert first["status"] == "available"
    assert model.calls == 1
    same = prediction.predict_monitoring(frame, "AAPL", "monitoring-v1", now=now)
    assert model.calls == 1 and same["generated_at_utc"] == first["generated_at_utc"]
    prediction.predict_monitoring(frame, "AAPL", "monitoring-v2", now=now)
    assert model.calls == 2
    revision[0] = "model-v2"
    changed = prediction.predict_monitoring(frame, "AAPL", "monitoring-v2", now=now)
    assert changed["model_version"] == "model-v2" and model.calls == 3
    target = prediction.next_session(latest)
    closed = session_schedule(target, target)["market_close"].iloc[0].to_pydatetime()
    expired = prediction.predict_monitoring(frame, "AAPL", "monitoring-v2", now=closed)
    assert expired["status"] == "historical" and model.calls == 3
    assert expired["target_date"] == target.isoformat()


def trusted_artifact(root):
    directory = root / "synthetic-v1"
    directory.mkdir(parents=True)
    metadata = model_metadata()
    rows = pd.DataFrame({**{name: [0., 1.] for name in FEATURE_COLUMNS}, "Ticker": ["AAPL", "MSFT"]})
    model = Pipeline([("classifier", DummyClassifier(strategy="prior"))]).fit(rows, [0, 1])
    joblib.dump(model, directory / "pipeline.joblib")
    storage.write_json(directory / "metadata.json", metadata)
    storage.write_json(directory / "selection_record.json", {"purpose": "synthetic test"})
    storage.write_json(directory / "final_evaluation.json", {"purpose": "synthetic test"})
    files = {path.name: storage.file_record(path, directory) for path in directory.iterdir()}
    storage.write_json(directory / "artifact_manifest.json", {"model_version": "synthetic-v1", "status": "complete", "files": files})
    storage.write_json(root / "active.json", {"path": directory.name, "model_version": "synthetic-v1",
                                             "manifest_sha256": storage.sha256_file(directory / "artifact_manifest.json")})
    return model, directory, rows


def test_trusted_model_save_load_probability_equivalence(tmp_path, monkeypatch):
    root = tmp_path / "models"
    original, directory, rows = trusted_artifact(root)
    monkeypatch.setattr(prediction, "MODEL_ROOT", root)
    loaded, metadata, revision = prediction.load_active_model()
    np.testing.assert_array_equal(original.predict_proba(rows), loaded.predict_proba(rows))
    assert metadata["model_version"] == "synthetic-v1" and revision
    assert prediction.load_active_model()[0] is loaded


def test_tampered_pipeline_rejected_before_joblib_load(tmp_path, monkeypatch):
    root = tmp_path / "models"
    _, directory, _ = trusted_artifact(root)
    monkeypatch.setattr(prediction, "MODEL_ROOT", root)
    (directory / "pipeline.joblib").write_bytes(b"not a trusted model")
    monkeypatch.setattr(prediction.joblib, "load", lambda path: pytest.fail("Checksum must be checked before joblib"))
    with pytest.raises(prediction.PredictionUnavailable, match="checksum"):
        prediction.load_active_model()


def test_artifact_pointer_cannot_escape_trusted_directory(tmp_path, monkeypatch):
    root = tmp_path / "models"
    root.mkdir()
    monkeypatch.setattr(prediction, "MODEL_ROOT", root)
    storage.write_json(root / "active.json", {"path": "../untrusted", "model_version": "bad"})
    with pytest.raises(prediction.PredictionUnavailable, match="outside"):
        prediction.load_active_model()
