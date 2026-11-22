"""Offline dashboard checks using explicitly synthetic, in-memory fixtures.

These tests never download market data or write to research/monitoring folders.
"""

import base64
from datetime import date
import json
from pathlib import Path
import re

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from config.stocks import DASHBOARD_STOCKS
from src import dashboard


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def synthetic_history(ticker="AAPL", dates=None, base=100.123456789):
    """Distinct synthetic values reveal stock mixups and display rounding."""
    dates = dates or ["2024-01-02", "2025-01-02", "2026-01-02"]
    count = len(dates)
    return pd.DataFrame({
        "Date": pd.to_datetime(dates), "Ticker": [ticker] * count,
        "Open": [base + index for index in range(count)],
        "High": [base + index + 2 for index in range(count)],
        "Low": [base + index - 2 for index in range(count)],
        "Close": [base + index + 0.5 for index in range(count)],
        "Volume": [1000 + index for index in range(count)],
    })


def synthetic_metadata(ticker, frame, revision):
    return {
        "purpose": "monitoring", "ticker": ticker, "version_id": revision,
        "provider": "SYNTHETIC TEST FIXTURE - not a real provider",
        "retrieved_at_utc": "2026-01-05T22:00:00+00:00",
        "latest_expected_session": "2026-01-05",
        "latest_available_session": frame["Date"].max().date().isoformat(),
        "first_date": frame["Date"].min().date().isoformat(),
        "last_date": frame["Date"].max().date().isoformat(),
        "row_count": len(frame), "warnings": [],
        "quality_report": {
            "status": "usable", "missing_expected_sessions": [],
            "unexpected_dates": [], "warnings": [],
        },
    }


@pytest.fixture
def synthetic_backend(monkeypatch):
    frames = {
        ticker: synthetic_history(ticker=ticker, base=100 + index * 20 + 0.123456789)
        for index, ticker in enumerate(DASHBOARD_STOCKS)
    }
    # Unequal coverage catches stale date state after changing the selection.
    frames["MSFT"] = synthetic_history("MSFT", ["2025-06-02", "2025-07-01"], base=250.123456789)
    revisions = {ticker: "synthetic-v1" for ticker in frames}
    calls = {"load": [], "refresh": []}

    def load(ticker):
        calls["load"].append(ticker)
        if ticker not in frames:
            raise FileNotFoundError("Synthetic missing-dataset test")
        return frames[ticker].copy(), synthetic_metadata(ticker, frames[ticker], revisions[ticker])

    def revision(ticker):
        return revisions.get(ticker, "missing") if ticker in frames else "missing"

    def refresh(ticker):
        calls["refresh"].append(ticker)
        return {"status": "unchanged", "ticker": ticker, "message": "No newer observations were added."}

    monkeypatch.setattr(dashboard.storage, "load_monitoring", load)
    monkeypatch.setattr(dashboard.storage, "monitoring_revision", revision)
    monkeypatch.setattr(dashboard.collection, "refresh_monitoring", refresh)
    monkeypatch.setattr(dashboard.market_calendar, "latest_completed_session", lambda: date(2026, 1, 5))
    dashboard.load_saved_monitoring.clear()
    yield {"frames": frames, "revisions": revisions, "calls": calls}
    dashboard.load_saved_monitoring.clear()


def run_app():
    app = AppTest.from_file(str(APP_PATH), default_timeout=30).run()
    assert not app.exception, [exception.message for exception in app.exception]
    return app


def radio_by_label(app, label):
    return next(widget for widget in app.radio if widget.label == label)


def select_period(app, period):
    radio_by_label(app, "Chart period").set_value(period).run()
    assert not app.exception, [exception.message for exception in app.exception]
    return app


def _trace_values(trace, column):
    values = trace[column]
    # Plotly may serialize numeric numpy arrays in its typed-array format.
    if isinstance(values, dict) and "bdata" in values:
        return np.frombuffer(base64.b64decode(values["bdata"]), dtype=values["dtype"])
    return np.asarray(values)


def assert_chart_and_table_agree(app, expected):
    assert len(app.get("plotly_chart")) == 1
    figure = json.loads(app.get("plotly_chart")[0].proto.spec)
    price = next(trace for trace in figure["data"] if trace["type"] in {"scatter", "candlestick"})
    volume = next(trace for trace in figure["data"] if trace["type"] == "bar")
    expected = expected.sort_values("Date").reset_index(drop=True)
    np.testing.assert_array_equal(
        pd.to_datetime(_trace_values(price, "x")).to_numpy(), expected["Date"].to_numpy()
    )
    np.testing.assert_array_equal(
        pd.to_datetime(_trace_values(volume, "x")).to_numpy(), expected["Date"].to_numpy()
    )
    np.testing.assert_array_equal(_trace_values(price, "close" if price["type"] == "candlestick" else "y"), expected["Close"])
    np.testing.assert_array_equal(_trace_values(volume, "y"), expected["Volume"])
    preview = app.dataframe[0].value.sort_values("Date").reset_index(drop=True)
    pd.testing.assert_frame_equal(preview, expected.tail(100).reset_index(drop=True), check_dtype=False)


def test_all_stock_selections_use_matching_monitoring_only(synthetic_backend):
    app = run_app()
    for ticker, company in DASHBOARD_STOCKS.items():
        app.selectbox(key="selected_stock").set_value(ticker).run()
        assert not app.exception
        from src import universe
        assert any(header.value == f"{universe.company_name(ticker)} · {ticker}" for header in app.header)
        select_period(app, "All")
        assert set(app.dataframe[0].value["Ticker"]) == {ticker}
        assert_chart_and_table_agree(app, synthetic_backend["frames"][ticker])
    assert synthetic_backend["calls"]["refresh"] == []


@pytest.mark.parametrize("period, first", [
    ("1M", "2026-01-02"), ("3M", "2026-01-02"),
    ("6M", "2026-01-02"), ("YTD", "2026-01-02"),
    ("1Y", "2025-01-02"), ("All", "2024-01-02"),
])
def test_quick_periods_filter_price_volume_and_table_together(synthetic_backend, period, first):
    app = select_period(run_app(), period)
    frame = synthetic_backend["frames"]["AAPL"]
    expected = frame.loc[frame["Date"].ge(pd.Timestamp(first))]
    assert_chart_and_table_agree(app, expected)
    assert synthetic_backend["calls"]["refresh"] == []


def test_full_history_and_custom_date_filtering_do_not_download(synthetic_backend):
    app = select_period(run_app(), "All")
    assert_chart_and_table_agree(app, synthetic_backend["frames"]["AAPL"])
    select_period(app, "Custom")
    assert app.date_input[0].value == (date(2024, 1, 2), date(2026, 1, 2))
    app.date_input[0].set_value((date(2025, 1, 2), date(2025, 1, 2))).run()
    assert not app.exception
    expected = synthetic_backend["frames"]["AAPL"].iloc[[1]]
    assert_chart_and_table_agree(app, expected)
    select_period(app, "1M")
    assert_chart_and_table_agree(app, synthetic_backend["frames"]["AAPL"].iloc[[2]])
    assert synthetic_backend["calls"]["refresh"] == []


def test_partial_custom_selection_withholds_chart_but_keeps_latest_summary(synthetic_backend):
    app = select_period(run_app(), "Custom")
    before = [(metric.label, metric.value, metric.delta) for metric in app.metric]
    assert len(before) == 4
    app.date_input[0].set_value((date(2026, 1, 2),)).run()
    assert not app.exception
    assert any("both a start date" in notice.value for notice in app.info)
    assert len(app.get("plotly_chart")) == 0
    assert [(metric.label, metric.value, metric.delta) for metric in app.metric] == before


def test_summary_describes_latest_saved_session_not_filtered_history(synthetic_backend):
    app = run_app()
    before = [(metric.label, metric.value, metric.delta) for metric in app.metric]
    assert len(before) == 4
    select_period(app, "Custom")
    app.date_input[0].set_value((date(2024, 1, 2), date(2024, 1, 2))).run()
    assert not app.exception
    assert app.dataframe[0].value.iloc[0]["Date"].date() == date(2024, 1, 2)
    assert [(metric.label, metric.value, metric.delta) for metric in app.metric] == before


def test_missing_previous_expected_session_shows_unavailable_change(synthetic_backend):
    app = run_app()
    # The annual fixture's preceding row is not the preceding exchange session.
    assert any(metric.value == "Unavailable" for metric in app.metric)
    text = " ".join(element.value for element in list(app.caption) + list(app.markdown))
    assert "previous" in text.lower()
    assert "missing" in text.lower() or "unavailable" in text.lower()


@pytest.mark.parametrize("previous_close, latest_close", [(101.0, 102.0), (102.0, 101.0)])
def test_summary_cards_show_real_consecutive_session_values_with_signs(synthetic_backend, previous_close, latest_close):
    frame = synthetic_history("AAPL", ["2025-12-31", "2026-01-02", "2026-01-05"])
    frame.loc[1, "Close"] = previous_close
    frame.loc[2, "Close"] = latest_close
    synthetic_backend["frames"]["AAPL"] = frame
    app = run_app()
    cards = {metric.label: metric for metric in app.metric}
    assert set(cards) == {"Adjusted close (USD)", "Session change", "Reported volume", "Latest trading date"}

    def displayed_number(value):
        return float(re.sub(r"[^0-9.+-]", "", value.replace("−", "-")))

    assert displayed_number(cards["Adjusted close (USD)"].value) == pytest.approx(latest_close, abs=0.005)
    expected_change = latest_close - previous_close
    assert displayed_number(cards["Session change"].value) == pytest.approx(expected_change, abs=0.005)
    assert displayed_number(cards["Session change"].delta) == pytest.approx(expected_change / previous_close * 100, abs=0.005)
    movement_text = cards["Session change"].value + cards["Session change"].delta
    assert ("+" if expected_change > 0 else "-") in movement_text.replace("−", "-")
    assert pd.Timestamp(cards["Latest trading date"].value).date() == date(2026, 1, 5)


def test_line_and_adjusted_candlestick_views_use_same_period(synthetic_backend):
    app = select_period(run_app(), "All")
    before = app.dataframe[0].value.copy()
    radio_by_label(app, "Chart view").set_value("Candlestick").run()
    assert not app.exception
    assert_chart_and_table_agree(app, synthetic_backend["frames"]["AAPL"])
    figure = json.loads(app.get("plotly_chart")[0].proto.spec)
    candle = next(trace for trace in figure["data"] if trace["type"] == "candlestick")
    expected = synthetic_backend["frames"]["AAPL"]
    for field in ("Open", "High", "Low", "Close"):
        np.testing.assert_array_equal(_trace_values(candle, field.lower()), expected[field])
    pd.testing.assert_frame_equal(before, app.dataframe[0].value)
    assert synthetic_backend["calls"]["refresh"] == []


def test_chart_keeps_interaction_without_an_export_control(synthetic_backend):
    app = run_app()
    chart = app.get("plotly_chart")[0].proto
    configuration = json.loads(chart.config)
    figure = json.loads(chart.spec)
    assert "toImage" in configuration.get("modeBarButtonsToRemove", [])
    assert configuration.get("staticPlot", False) is False
    assert figure["layout"]["dragmode"] in {"zoom", "pan"}


def test_stock_switch_resets_date_bounds_for_different_coverage(synthetic_backend):
    app = select_period(run_app(), "Custom")
    app.date_input[0].set_value((date(2024, 1, 2), date(2024, 1, 2))).run()
    app.selectbox(key="selected_stock").set_value("MSFT").run()
    assert not app.exception
    select_period(app, "Custom")
    assert app.date_input[0].value == (date(2025, 6, 2), date(2025, 7, 1))
    assert set(app.dataframe[0].value["Ticker"]) == {"MSFT"}


def test_selected_refresh_updates_cache_and_only_selected_stock(synthetic_backend, monkeypatch):
    def update_selected(ticker):
        synthetic_backend["calls"]["refresh"].append(ticker)
        synthetic_backend["frames"][ticker] = synthetic_history(
            ticker, ["2024-01-02", "2025-01-02", "2026-01-02", "2026-01-05"], base=345.123456789,
        )
        synthetic_backend["revisions"][ticker] = "synthetic-v2"
        return {"status": "updated", "ticker": ticker, "message": "Synthetic test refresh completed."}

    monkeypatch.setattr(dashboard.collection, "refresh_monitoring", update_selected)
    app = run_app()
    app.button[0].click().run()
    assert not app.exception
    assert synthetic_backend["calls"]["refresh"] == ["AAPL"]
    assert app.dataframe[0].value["Date"].max().date() == date(2026, 1, 5)
    assert app.dataframe[0].value["Close"].max() > 345
    assert synthetic_backend["revisions"]["MSFT"] == "synthetic-v1"


def test_revision_token_invalidates_only_changed_ticker(synthetic_backend):
    first, _ = dashboard.load_saved_monitoring("AAPL", "synthetic-v1")
    dashboard.load_saved_monitoring("AAPL", "synthetic-v1")
    dashboard.load_saved_monitoring("MSFT", "synthetic-v1")
    assert synthetic_backend["calls"]["load"] == ["AAPL", "MSFT"]
    synthetic_backend["frames"]["AAPL"].loc[0, "Close"] = 999.123456789
    changed, _ = dashboard.load_saved_monitoring("AAPL", "synthetic-v2")
    dashboard.load_saved_monitoring("MSFT", "synthetic-v1")
    assert changed.loc[0, "Close"] == 999.123456789
    assert first.loc[0, "Close"] != changed.loc[0, "Close"]
    assert synthetic_backend["calls"]["load"] == ["AAPL", "MSFT", "AAPL"]


@pytest.mark.parametrize("status, kind, heading, message", [
    ("updated", "success", "Updated", "Synthetic refresh completed."),
    ("unchanged", "info", "No newer session available", "No newer observations were added."),
    ("failed", "error", "Refresh failed", "Provider unavailable; saved data retained."),
    ("cooldown", "warning", "", "Please wait 42 seconds before refreshing AAPL again."),
    ("busy", "warning", "", "An update for AAPL is already in progress."),
])
def test_refresh_outcomes_are_explicit_and_saved_data_remains(synthetic_backend, monkeypatch, status, kind, heading, message):
    monkeypatch.setattr(
        dashboard.collection, "refresh_monitoring",
        lambda ticker: {"status": status, "ticker": ticker, "message": message},
    )
    app = run_app()
    previous = app.dataframe[0].value.copy()
    app.button[0].click().run()
    assert not app.exception
    notices = " ".join(notice.value for notice in getattr(app, kind))
    assert message in notices
    if heading:
        assert heading in notices
    pd.testing.assert_frame_equal(previous, app.dataframe[0].value)


def test_missing_monitoring_offers_refresh_without_research_fallback(synthetic_backend):
    synthetic_backend["frames"].pop("AAPL")
    app = run_app()
    assert any("No saved monitoring dataset" in notice.value for notice in app.warning)
    # Only the refresh action is offered (plus the watchlist toggle and the floating assistant launcher).
    assert [button.key for button in app.button] == ["refresh_AAPL", "watch_remove_AAPL", "assistant-launch"]
    assert len(app.get("plotly_chart")) == 0
    assert len(app.dataframe) == 0


def test_empty_monitoring_is_reported_without_fabricated_cards(synthetic_backend):
    synthetic_backend["frames"]["AAPL"] = synthetic_backend["frames"]["AAPL"].iloc[0:0]
    app = run_app()
    assert any("could not be used" in notice.value for notice in app.error)
    assert len(app.metric) == 0
    assert len(app.get("plotly_chart")) == 0


def test_wrong_stock_is_withheld_not_silently_displayed(synthetic_backend):
    synthetic_backend["frames"]["AAPL"]["Ticker"] = "MSFT"
    app = run_app()
    assert any("selected stock" in notice.value for notice in app.error)
    assert len(app.get("plotly_chart")) == 0


def test_malformed_monitoring_metadata_is_reported_without_crashing(synthetic_backend, monkeypatch):
    def malformed_loader(ticker):
        raise TypeError("Synthetic malformed metadata path")

    monkeypatch.setattr(dashboard.storage, "load_monitoring", malformed_loader)
    app = run_app()
    assert any("could not be used" in notice.value for notice in app.error)
    assert len(app.get("plotly_chart")) == 0
    assert synthetic_backend["calls"]["refresh"] == []


def test_calendar_failure_displays_saved_data_with_explicit_freshness_warning(synthetic_backend, monkeypatch):
    def failed_calendar():
        raise RuntimeError("Synthetic calendar failure")
    monkeypatch.setattr(dashboard.market_calendar, "latest_completed_session", failed_calendar)
    app = run_app()
    assert any("freshness cannot be verified" in notice.value for notice in app.warning)
    assert len(app.get("plotly_chart")) == 1


@pytest.mark.parametrize("selection", [
    None, (), (date(2025, 1, 2),), (None, date(2026, 1, 2)),
    (date(2026, 1, 2), date(2025, 1, 2)),
    (date(2023, 1, 2), date(2026, 1, 2)),
    ("not a date", "2026-01-02"), ("NaT", "2026-01-02"),
])
def test_invalid_and_incomplete_ranges_return_clear_message(selection):
    selected, message = dashboard.filter_date_range(synthetic_history(), selection)
    assert selected.empty
    assert message


def test_no_sessions_in_range_is_handled_without_fake_values():
    selected, message = dashboard.filter_date_range(
        synthetic_history(), (date(2025, 1, 4), date(2025, 1, 5)),
    )
    assert selected.empty
    assert "no saved trading sessions" in message


def test_plotly_charts_use_exact_selected_prices_and_volumes():
    frame = dashboard.prepare_monitoring_frame(synthetic_history(), "AAPL")
    price = dashboard.price_figure(frame, "AAPL")
    volume = dashboard.volume_figure(frame, "AAPL")
    np.testing.assert_array_equal(price.data[0].y, frame["Close"].to_numpy())
    np.testing.assert_array_equal(volume.data[0].y, frame["Volume"].to_numpy())
    assert price.layout.yaxis.title.text == "Adjusted close (USD)"
    assert "provider-reported shares" in volume.layout.yaxis.title.text


def test_saved_data_validation_requires_unique_selected_stock_dates():
    with pytest.raises(ValueError, match="selected stock"):
        dashboard.prepare_monitoring_frame(synthetic_history("MSFT"), "AAPL")
    frame = synthetic_history()
    with pytest.raises(ValueError, match="duplicate"):
        dashboard.prepare_monitoring_frame(pd.concat([frame, frame.iloc[[0]]]), "AAPL")
    frame.loc[0, "Close"] = np.inf
    with pytest.raises(ValueError, match="numerical"):
        dashboard.prepare_monitoring_frame(frame, "AAPL")


def test_retrieval_timestamp_is_explicitly_utc_and_rejects_ambiguity():
    assert dashboard.retrieval_time_utc("2026-01-05T17:00:00-05:00") == "2026-01-05 22:00:00 UTC"
    assert "no timezone" in dashboard.retrieval_time_utc("2026-01-05T17:00:00")


def test_configured_stock_without_data_is_downloaded_once_on_first_view(synthetic_backend, monkeypatch):
    """Stage 11 cold start: a fresh install or hosted copy has no saved data for AAPL either."""
    from src import on_demand
    saved = synthetic_backend["frames"].pop("AAPL")
    calls = []

    def first_download(ticker, session, **kwargs):
        calls.append(ticker)
        synthetic_backend["frames"][ticker] = saved
        return {"status": "updated", "ticker": ticker, "message": "ok"}

    monkeypatch.setattr(on_demand, "first_download", first_download)
    app = run_app()
    assert calls == ["AAPL"]
    assert not any("No saved monitoring dataset" in notice.value for notice in app.warning)
    assert len(app.get("plotly_chart")) == 1
    app.run()                                    # later page updates do not download again
    assert calls == ["AAPL"]


def test_failed_first_view_download_of_configured_stock_keeps_the_refresh_offer(synthetic_backend):
    synthetic_backend["frames"].pop("AAPL")      # the shared test guard refuses the download
    app = run_app()
    assert any("Downloads are disabled in tests" in notice.value for notice in app.warning)
    assert any("No saved monitoring dataset" in notice.value for notice in app.warning)
    assert any(button.key == "refresh_AAPL" for button in app.button)
