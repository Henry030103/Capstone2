"""Synthetic fixtures only: no research training or final-test evaluation."""
import ast
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from src import explanations as ex


@pytest.fixture
def context():
    frame = pd.DataFrame({"return_1d": [-.3, -.2, -.1, 0, .1, .2, .3, .4],
                          "rsi14": [20, 80, 30, 70, 40, 60, 50, 90],
                          "Ticker": ["AAPL", "MSFT"] * 4})
    preprocessing = ColumnTransformer([
        ("numeric", StandardScaler(), ["return_1d", "rsi14"]),
        ("ticker", OneHotEncoder(sparse_output=False), ["Ticker"]),
    ], verbose_feature_names_out=True)
    pipeline = Pipeline([("preprocessing", preprocessing),
                         ("classifier", LogisticRegression(C=1, random_state=42))])
    pipeline.fit(frame, [0, 0, 0, 1, 0, 1, 1, 1])
    metadata = {"selected_features": ["return_1d", "rsi14"],
                "input_columns": ["return_1d", "rsi14", "Ticker"],
                "supported_tickers": ["AAPL", "MSFT"]}
    ctx = ex.linear_context(pipeline, metadata, frame.iloc[:6])
    ctx["provenance"] = {"model_revision": "fixture-revision", "model_version": "fixture",
                         "background_fingerprint": "fixture-background"}
    ctx["fixture_row"] = frame.iloc[[7]]
    return ctx


def snapshot(ctx):
    row = ctx["fixture_row"]
    probability = float(ctx["pipeline"].predict_proba(row)[0, 1])
    return {"status": "available", "ticker": "MSFT", "input_date": "2026-10-29",
            "target_date": "2026-10-30", "model_revision": "fixture-revision",
            "model_version": "fixture", "monitoring_revision": "fixture-data",
            "explanation_input": row.iloc[0].to_dict(),
            "probabilities": {"Bullish": probability, "Bearish": 1 - probability}}


def test_reconstruction_and_independent_formula(context):
    row = context["fixture_row"]
    result = ex.explain_row(context, row)
    transformed = context["pipeline"].named_steps["preprocessing"].transform(row)[0]
    classifier = context["pipeline"].named_steps["classifier"]
    expected = classifier.coef_[0] * (transformed - context["background_mean"])
    np.testing.assert_allclose(list(result["transformed_contributions"].values()), expected, atol=ex.ATOL)
    assert result["absolute_error"] < ex.ATOL
    assert result["bullish_probability"] == pytest.approx(context["pipeline"].predict_proba(row)[0, 1])


def test_reversed_class_orientation(context):
    context["pipeline"].named_steps["classifier"].classes_ = np.array([1, 0])
    context["sign"] = -1
    result = ex.explain_row(context, context["fixture_row"])
    assert result["bullish_probability"] == pytest.approx(context["pipeline"].predict_proba(context["fixture_row"])[0, 0])


def test_snapshot_preserves_dates_and_ticker(context):
    original = snapshot(context)
    result = ex.explain_prediction(context, original)
    for key in ("ticker", "input_date", "target_date", "model_version"):
        assert result[key] == original[key]


@pytest.mark.parametrize("key,value", [
    ("model_revision", "changed"), ("ticker", "AAPL"),
    ("status", "unavailable"), ("explanation_input", {}),
    ("probabilities", {"Bullish": 0.001, "Bearish": .999}),
])
def test_snapshot_mismatch_rejected(context, key, value):
    result = snapshot(context)
    result[key] = value
    with pytest.raises(ValueError):
        ex.explain_prediction(context, result)


def test_nonfinite_input_rejected(context):
    row = context["fixture_row"].copy()
    row.loc[:, "return_1d"] = np.nan
    with pytest.raises(ValueError):
        ex.explain_row(context, row)


def test_input_order_rejected(context):
    with pytest.raises(ValueError):
        ex.explain_row(context, context["fixture_row"].iloc[:, ::-1])


def test_grouped_contributions_keep_total(context):
    result = ex.explain_row(context, context["fixture_row"])
    top = ex.top_features(result["features"], count=1)
    assert top[-1]["name"] == "Other features"
    assert sum(f["contribution"] for f in top) == pytest.approx(result["score"] - result["base_value"])


def test_background_order_independence_and_no_targets():
    frame = pd.DataFrame({"RowId": ["a", "b", "c", "d"],
                          "return_1d": [.1, .2, .3, .4], "Ticker": ["AAPL"] * 4,
                          "Label": [0, 1, 0, 1], "NextClose": [5, 10, 20, 30]})
    columns = ["return_1d", "Ticker"]
    a, ids_a = ex.select_background(frame, columns, size=2)
    b, ids_b = ex.select_background(frame.iloc[::-1], columns, size=2)
    pd.testing.assert_frame_equal(a, b)
    assert ids_a == ids_b and len(ids_a) == 2
    assert list(a.columns) == columns


def test_missing_source_fails_clearly(tmp_path):
    with pytest.raises(FileNotFoundError):
        ex.sha256(tmp_path / "missing.parquet")


def test_explanation_cache_invalidates(monkeypatch, context):
    from src import dashboard_explanations as ui
    ui._context.clear()
    ui._explanation.clear()
    calls = []
    monkeypatch.setattr(ex, "build_context", lambda ref: context)
    def explain(ctx, result):
        calls.append(result)
        return {"call": len(calls)}
    monkeypatch.setattr(ex, "explain_prediction", explain)
    s = ex.canonical(snapshot(context))
    a = ex.canonical({"model_revision": "one", "training_sha256": "a"})
    b = ex.canonical({"model_revision": "two", "training_sha256": "a"})
    c = ex.canonical({"model_revision": "two", "training_sha256": "b"})
    assert ui._explanation(a, s) == ui._explanation(a, s)
    assert len(calls) == 1
    ui._explanation(b, s)
    ui._explanation(c, s)
    changed = snapshot(context)
    changed["explanation_input"]["return_1d"] += .01
    ui._explanation(c, ex.canonical(changed))
    assert len(calls) == 4
    ui._context.clear()
    ui._explanation.clear()


def test_intraday_has_no_explanation_import():
    path = Path(__file__).resolve().parents[1] / "src" / "dashboard_intraday.py"
    if not path.exists():
        pytest.skip("Full project intraday module is not available in this test environment.")
    tree = ast.parse(path.read_text(encoding="utf-8"))
    imports = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imports.append(node.module or "")
            imports.extend(alias.name for alias in node.names)
    assert not any("explanation" in name for name in imports)


@pytest.mark.parametrize("status", ["available", "historical"])
def test_explanation_panel_renders(context, monkeypatch, status):
    import json
    from streamlit.testing.v1 import AppTest
    from src import dashboard_explanations as ui
    result = snapshot(context)
    result["status"] = status
    output = ex.explain_prediction(context, result)
    monkeypatch.setattr(ex, "source_reference", lambda: {"fixture": True})
    monkeypatch.setattr(ui, "_explanation", lambda *args: output)
    script = "from src.dashboard_explanations import render_explanation\nimport json\n"
    script += f"render_explanation(json.loads({json.dumps(result)!r}))\n"
    app = AppTest.from_string(script).run(timeout=30)
    assert not app.exception
    assert app.expander[0].label == "Why this prediction?"
    assert len(app.dataframe) == 1
    assert len(app.warning) == (1 if status == "historical" else 0)


def test_unavailable_panel_does_not_load_sources(monkeypatch):
    from streamlit.testing.v1 import AppTest
    def fail():
        raise AssertionError("Sources must not load for an unavailable prediction")
    monkeypatch.setattr(ex, "source_reference", fail)
    app = AppTest.from_string(
        'from src.dashboard_explanations import render_explanation\n'
        'render_explanation({"status": "unavailable"})\n').run()
    assert not app.exception
    assert len(app.info) == 1


def test_missing_artifact_shows_message(context, monkeypatch):
    import json
    from streamlit.testing.v1 import AppTest
    def missing():
        raise FileNotFoundError("Training partition missing")
    monkeypatch.setattr(ex, "source_reference", missing)
    result = snapshot(context)
    script = "from src.dashboard_explanations import render_explanation\nimport json\n"
    script += f"render_explanation(json.loads({json.dumps(result)!r}))\n"
    app = AppTest.from_string(script).run()
    assert not app.exception
    assert "Training partition missing" in app.warning[0].value
