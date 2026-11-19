"""Explicitly synthetic monitoring fixtures; no network or saved-file writes."""

from datetime import date
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from config.features import FEATURE_COLUMNS, FEATURE_VERSION
from config.stocks import DASHBOARD_STOCKS
from src import dashboard, dashboard_indicators as indicators
from src.features import compute_features
from src.market_calendar import expected_sessions


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def synthetic_monitoring(ticker="AAPL", count=90, base=100.0):
    """Consecutive exchange dates, deterministic prices, test use only."""
    sessions = expected_sessions(date(2025, 1, 2), date(2025, 7, 1))[:count]
    close = base + np.arange(len(sessions), dtype=float) * 0.3 + np.sin(np.arange(len(sessions)))
    return pd.DataFrame({
        "Date": pd.to_datetime(sessions), "Ticker": ticker,
        "Open": close - 0.2, "High": close + 1, "Low": close - 1,
        "Close": close, "Volume": 10000 + np.arange(len(sessions)) * 10,
    })


@pytest.fixture(autouse=True)
def clear_indicator_cache():
    indicators.cached_monitoring_features.clear()
    yield
    indicators.cached_monitoring_features.clear()


def test_selected_period_preserves_full_history_indicator_state():
    full = synthetic_monitoring()
    calculated = compute_features(full)
    selected_input = full.tail(5)
    result = indicators.select_indicator_period(calculated, selected_input, "AAPL")
    pd.testing.assert_frame_equal(result, calculated.tail(5))
    assert result["rsi14"].notna().all()
    assert result["SMA20"].notna().all()
    # Starting from only the selected five sessions would lose valid history.
    restarted = compute_features(selected_input)
    assert restarted["rsi14"].isna().all()
    assert restarted["SMA20"].isna().all()


def test_period_is_same_saved_dates_and_ticker_only():
    full = synthetic_monitoring()
    calculated = compute_features(full)
    selected = full.iloc[[65, 67, 70]]
    result = indicators.select_indicator_period(calculated, selected, "AAPL")
    pd.testing.assert_series_equal(result["Date"], selected["Date"])
    with pytest.raises(ValueError, match="selected stock"):
        indicators.select_indicator_period(calculated, selected.assign(Ticker="MSFT"), "AAPL")
    with pytest.raises(ValueError, match="active monitoring history"):
        indicators.select_indicator_period(calculated, selected.assign(Date=pd.Timestamp("2026-01-02")), "AAPL")
    empty = indicators.select_indicator_period(calculated, selected.iloc[0:0], "AAPL")
    assert empty.empty


def test_cache_recomputes_for_monitoring_revision_formula_version_and_input(monkeypatch):
    full = synthetic_monitoring()
    calls = []

    def calculate(frame, ticker=None):
        calls.append(float(frame["Close"].iloc[-1]))
        return frame.assign(marker=len(calls))

    monkeypatch.setattr(indicators, "compute_features", calculate)
    first = indicators.cached_monitoring_features(full, "AAPL", "test-v1", FEATURE_VERSION)
    repeated = indicators.cached_monitoring_features(full, "AAPL", "test-v1", FEATURE_VERSION)
    assert len(calls) == 1
    pd.testing.assert_frame_equal(first, repeated)
    indicators.cached_monitoring_features(full, "AAPL", "test-v2", FEATURE_VERSION)
    indicators.cached_monitoring_features(full, "AAPL", "test-v2", "synthetic-formula-v2")
    changed = full.copy()
    changed.loc[changed.index[-1], "Close"] += 0.01
    indicators.cached_monitoring_features(changed, "AAPL", "test-v2", "synthetic-formula-v2")
    assert len(calls) == 4


def test_feature_view_never_mutates_prices_or_original_precision():
    full = synthetic_monitoring()
    original = full.copy(deep=True)
    calculated = indicators.cached_monitoring_features(full, "AAPL", "synthetic-v1")
    before = calculated.copy(deep=True)
    preview = indicators.feature_preview(calculated)
    pd.testing.assert_frame_equal(full, original)
    pd.testing.assert_frame_equal(calculated, before)
    assert list(preview.columns[:2]) == ["Trading date", "Ticker"]
    assert len(preview.columns) == 2 + len(FEATURE_COLUMNS)
    latest = calculated.iloc[-1]
    assert preview.iloc[0]["One-day return (%)"] == f"{latest.return_1d * 100:,.4f}"
    assert preview.iloc[0]["Bollinger position (ratio)"] == f"{latest.bb_position:,.4f}"
    assert not any("Label" in column or "NextClose" in column or "Target" in column for column in preview)


def test_chart_axes_references_and_overlays_are_descriptive():
    calculated = compute_features(synthetic_monitoring()).tail(20)
    figure = indicators.indicator_figure(calculated, "AAPL")
    assert [trace.name for trace in figure.data] == [
        "Adjusted close", "SMA5", "SMA20", "RSI-14", "MACD (EMA12 − EMA26)",
    ]
    for trace in figure.data:
        np.testing.assert_array_equal(pd.to_datetime(trace.x), calculated["Date"])
        assert trace.connectgaps is False
        assert "AAPL" in trace.hovertemplate
    assert {(shape.y0, shape.y1) for shape in figure.layout.shapes} == {(30, 30), (70, 70), (0, 0)}
    assert tuple(figure.layout.yaxis2.range) == (0, 100)
    assert "USD" in figure.layout.yaxis.title.text
    hidden = indicators.indicator_figure(calculated, "AAPL", show_sma5=False, show_sma20=False)
    assert [trace.name for trace in hidden.data] == ["Adjusted close", "RSI-14", "MACD (EMA12 − EMA26)"]
    assert all("Buy" not in trace.name and "Sell" not in trace.name for trace in hidden.data)


def test_insufficient_history_is_unavailable_instead_of_zero():
    calculated = compute_features(synthetic_monitoring(count=5))
    figure = indicators.indicator_figure(calculated, "AAPL")
    assert pd.Series(next(trace for trace in figure.data if trace.name == "RSI-14").y).isna().all()
    assert pd.Series(next(trace for trace in figure.data if trace.name.startswith("MACD")).y).isna().all()
    preview = indicators.feature_preview(calculated)
    assert preview["RSI-14 (points)"].eq("Unavailable").all()
    with pytest.raises(ValueError, match="No calculated"):
        indicators.indicator_figure(calculated.iloc[0:0], "AAPL")


@pytest.fixture
def monitoring_backend(monkeypatch):
    frames = {
        ticker: synthetic_monitoring(ticker, base=100 + index * 50)
        for index, ticker in enumerate(DASHBOARD_STOCKS)
    }
    revisions = {ticker: "synthetic-indicator-v1" for ticker in frames}
    calls = {"refresh": []}

    def load(ticker):
        frame = frames[ticker].copy()
        return frame, {
            "purpose": "monitoring", "ticker": ticker, "version_id": revisions[ticker],
            "retrieved_at_utc": "2025-06-01T22:00:00+00:00",
            "quality_report": {"status": "usable", "missing_expected_sessions": [], "warnings": []},
            "warnings": [],
        }

    def refresh(ticker):
        calls["refresh"].append(ticker)
        return {"status": "unchanged", "message": "Synthetic test: no new session."}

    monkeypatch.setattr(dashboard.storage, "load_monitoring", load)
    monkeypatch.setattr(dashboard.storage, "monitoring_revision", lambda ticker: revisions[ticker])
    monkeypatch.setattr(dashboard.collection, "refresh_monitoring", refresh)
    monkeypatch.setattr(dashboard.market_calendar, "latest_completed_session", lambda: frames["AAPL"]["Date"].max().date())
    dashboard.load_saved_monitoring.clear()
    yield {"frames": frames, "revisions": revisions, "calls": calls}
    dashboard.load_saved_monitoring.clear()


def run_technical_app():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    assert not app.exception, [item.message for item in app.exception]
    # Streamlit's current AppTest represents tabs as blocks, not select widgets.
    # Its documented programmatic tab state exercises the supported rerun API.
    app.session_state["market_tabs"] = "Technical indicators"
    app.run()
    assert not app.exception, [item.message for item in app.exception]
    return app


def technical_spec(app):
    specs = [json.loads(element.proto.spec) for element in app.get("plotly_chart")]
    return next(spec for spec in specs if "Technical indicators" in spec["layout"].get("title", {}).get("text", ""))


def test_default_overview_does_not_compute_hidden_indicators(monitoring_backend, monkeypatch):
    def unexpected_calculation(*args, **kwargs):
        raise AssertionError("Hidden indicators must not be calculated by ordinary Overview interactions")

    monkeypatch.setattr(indicators, "compute_features", unexpected_calculation)
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 1
    assert len(app.dataframe) == 1
    assert "Technical indicators" in [tab.label for tab in app.tabs]
    assert monitoring_backend["calls"]["refresh"] == []


def test_technical_tab_all_stocks_and_period_share_monitoring_dates(monitoring_backend):
    app = run_technical_app()
    for ticker in DASHBOARD_STOCKS:
        app.selectbox(key="selected_stock").set_value(ticker).run()
        assert not app.exception, [item.message for item in app.exception]
        period = next(widget for widget in app.radio if widget.label == "Chart period")
        period.set_value("1M").run()
        assert not app.exception
        spec = technical_spec(app)
        assert ticker in spec["layout"]["title"]["text"]
        plotted_dates = pd.to_datetime(spec["data"][0]["x"])
        history_dates = pd.to_datetime(app.dataframe[0].value["Date"]).sort_values()
        np.testing.assert_array_equal(plotted_dates, history_dates)
    assert monitoring_backend["calls"]["refresh"] == []


def test_technical_custom_incomplete_and_complete_ranges(monitoring_backend):
    app = run_technical_app()
    next(widget for widget in app.radio if widget.label == "Chart period").set_value("Custom").run()
    frame = monitoring_backend["frames"]["AAPL"]
    start, end = (value.date() for value in frame["Date"].iloc[[-8, -1]])
    app.date_input[0].set_value((start,)).run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 0
    assert any("complete date range" in item.value for item in app.info)
    app.date_input[0].set_value((start, end)).run()
    assert not app.exception
    spec = technical_spec(app)
    np.testing.assert_array_equal(pd.to_datetime(spec["data"][0]["x"]), frame.tail(8)["Date"])
    # RSI/MACD use all 90 past sessions, although only eight are displayed.
    expected = compute_features(frame).tail(8)
    assert expected["rsi14"].notna().all()
    app.checkbox(key="indicator_table_AAPL").check().run()
    assert not app.exception
    assert len(app.table) == 1
    assert app.table[0].value["RSI-14 (points)"].ne("Unavailable").all()


def test_active_indicator_view_changes_after_revision_update(monitoring_backend):
    app = run_technical_app()
    before = technical_spec(app)
    frame = monitoring_backend["frames"]["AAPL"].copy()
    frame.loc[frame.index[-1], ["Open", "High", "Low", "Close"]] += 5.0
    monitoring_backend["frames"]["AAPL"] = frame
    monitoring_backend["revisions"]["AAPL"] = "synthetic-indicator-v2"
    app.run()
    assert not app.exception
    after = technical_spec(app)
    assert before["data"][0]["y"] != after["data"][0]["y"]
    assert any("synthetic-indicator-v2" in item.value for item in app.caption)
    assert monitoring_backend["calls"]["refresh"] == []
