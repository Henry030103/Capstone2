"""Intraday UI checks with explicitly synthetic API responses; no downloads."""

from copy import deepcopy
from datetime import date
from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from config.stocks import RESEARCH_STOCKS
from src import dashboard, intraday, prediction
from src.dashboard_intraday import intraday_figure, selected_intraday_rows


APP_PATH = Path(__file__).resolve().parents[1] / "app.py"


def bars(ticker="AAPL"):
    times = pd.to_datetime(["2026-01-02T14:30:00Z", "2026-01-02T14:35:00Z", "2026-01-05T14:30:00Z", "2026-01-05T14:40:00Z"])
    base = 100 + list(RESEARCH_STOCKS).index(ticker) * 20
    return pd.DataFrame({
        "Ticker": ticker, "Timestamp": times, "BarEnd": times + pd.Timedelta(minutes=5),
        "SessionDate": ["2026-01-02", "2026-01-02", "2026-01-05", "2026-01-05"],
        "Open": [base,base+1,base+2,base+3], "High": [base+2,base+3,base+4,base+5],
        "Low": [base-1,base,base+1,base+2], "Close": [base+1,base+2,base+3,base+4],
        "Volume": [1000,1100,1200,1300], "IsComplete": [True,True,True,False],
    })


def response(ticker="AAPL", *, requested=False):
    return {"ticker":ticker,"frame":bars(ticker),"metadata":{
        "ticker":ticker,"provider":"SYNTHETIC intraday test provider","interval":"5m",
        "retrieved_at_utc":"2026-01-05T14:43:00+00:00", "feed_delay":"Delay not verified",
        "price_basis":"provider_unadjusted", "quality":{
            "gaps":[{"session_date":"2026-01-05","missing_elapsed_bar_count":1}],
            "excluded_rows":1,"exclusion_reasons":{"outside_regular_session":1},"duplicate_revisions":1,
        }},
        "session":{"is_open":False,"session_date":"2026-01-05"},
        "freshness":{"status":"historical","message":"Completed historical session, not stale during normal closure."},
        "status":"updated" if requested else "cached", "message":"Synthetic result retained",
        "requested":requested,"next_eligible_refresh_at_utc":"2026-01-06T14:30:00+00:00"}


@pytest.fixture
def intraday_backend(monkeypatch):
    state = {"calls":[],"prediction_calls":[],"response_override":None}

    def daily_load(ticker):
        frame = pd.DataFrame({"Ticker":[ticker]*3,"Date":pd.to_datetime(["2025-12-31","2026-01-02","2026-01-05"]),
                              "Open":[100,101,102],"High":[103,104,105],"Low":[99,100,101],"Close":[101,102,103],"Volume":[1000,1100,1200]})
        return frame,{"purpose":"monitoring","ticker":ticker,"quality_report":{"status":"usable"},"warnings":[]}

    def infer(frame,ticker,*args):
        state["prediction_calls"].append(ticker)
        return {"status":"unavailable","reason":"Synthetic daily prediction fixture"}

    def get(ticker,**kwargs):
        state["calls"].append(("get",ticker,None))
        return deepcopy(state["response_override"]) if state["response_override"] is not None else response(ticker)

    def refresh(ticker,automatic=False,**kwargs):
        state["calls"].append(("refresh",ticker,automatic))
        return deepcopy(state["response_override"]) if state["response_override"] is not None else response(ticker,requested=True)

    def forbidden(*args,**kwargs):
        pytest.fail("Intraday UI tests must not refresh daily data")

    monkeypatch.setattr(dashboard.storage,"load_monitoring",daily_load)
    monkeypatch.setattr(dashboard.storage,"monitoring_revision",lambda ticker:"synthetic-daily-v1")
    monkeypatch.setattr(dashboard.market_calendar,"latest_completed_session",lambda:date(2026,1,5))
    monkeypatch.setattr(dashboard.collection,"refresh_monitoring",forbidden)
    monkeypatch.setattr(prediction,"predict_monitoring",infer)
    monkeypatch.setattr(prediction,"load_active_metadata",lambda: {
        "model_type":"Synthetic test model","model_version":"synthetic-v1","supported_tickers":list(RESEARCH_STOCKS),
        "training_coverage":{},"test_coverage":{},"final_test_metrics":{"overall":{"macro_f1":.51,"balanced_accuracy":.52}}})
    monkeypatch.setattr(intraday,"get_intraday",get)
    monkeypatch.setattr(intraday,"refresh_intraday",refresh)
    dashboard.load_saved_monitoring.clear()
    yield state
    dashboard.load_saved_monitoring.clear()


def run_app():
    app = AppTest.from_file(str(APP_PATH),default_timeout=60).run()
    assert not app.exception,[item.message for item in app.exception]
    return app


def open_intraday(app):
    app.session_state["market_tabs"] = "Intraday"
    app.run()
    assert not app.exception,[item.message for item in app.exception]
    return app


def page_text(app):
    return " ".join(item.value for item in list(app.markdown)+list(app.caption))


def test_inactive_intraday_view_performs_no_load_or_request(intraday_backend):
    app = run_app()
    assert "Intraday" in {tab.label for tab in app.tabs}
    assert intraday_backend["calls"] == []
    assert [item.value for item in app.get_by_key("prediction-panel").subheader] == ["Next Trading Day Direction"]


def test_active_view_defaults_off_reads_only_cache_and_preserves_prediction(intraday_backend):
    app = open_intraday(run_app())
    assert intraday_backend["calls"] == [("get","AAPL",None)]
    assert app.toggle(key="intraday_auto_AAPL").value is False
    assert any('class="md-hero"' in str(e.proto.body) for e in app.get("html"))
    text = page_text(app)
    assert "Intraday updates do not update the daily prediction model’s inputs." in text
    assert "Regular session closed" in text and "Completed historical session" in text
    assert "Delay not verified" in text and "5m" in text
    assert "Next eligible refresh" in text and "Last successful retrieval" in text
    assert "Provider request this cycle: no" in text
    assert "1 elapsed five-minute interval" in text and "no missing prices or candles were filled" in text
    assert "Validation excluded 1" in text and "Duplicate timestamp revisions resolved: 1" in text
    assert any(item.label == "Model information" for item in app.expander)
    assert not app.exception


def test_manual_refresh_only_requests_selected_ticker(intraday_backend):
    app = open_intraday(run_app())
    app.button(key="intraday_refresh_AAPL").click().run()
    assert not app.exception
    assert intraday_backend["calls"][-1] == ("refresh","AAPL",False)
    assert "Provider request this cycle: yes" in page_text(app)


def test_auto_toggle_pause_and_inactive_tab_stop_future_requests(intraday_backend):
    app = open_intraday(run_app())
    app.toggle(key="intraday_auto_AAPL").set_value(True).run()
    assert not app.exception
    assert intraday_backend["calls"][-1] == ("refresh","AAPL",True)
    app.run()
    assert intraday_backend["calls"][-1] == ("refresh","AAPL",True)
    app.button(key="intraday_pause_AAPL").click().run()
    assert not app.exception
    assert app.toggle(key="intraday_auto_AAPL").value is False
    assert intraday_backend["calls"][-1] == ("get","AAPL",None)
    count = len(intraday_backend["calls"])
    app.session_state["market_tabs"] = "History"
    app.run()
    app.run()
    assert not app.exception
    assert len(intraday_backend["calls"]) == count
    assert "intraday_refresh_AAPL" not in [getattr(item,"key",None) for item in app.button]


def test_stock_switch_shows_matching_data_and_default_auto_off(intraday_backend):
    app = open_intraday(run_app())
    for ticker in RESEARCH_STOCKS:
        app.selectbox(key="selected_stock").set_value(ticker).run()
        assert not app.exception
        assert intraday_backend["calls"][-1] == ("get",ticker,None)
        assert app.toggle(key=f"intraday_auto_{ticker}").value is False
        from src import universe
        assert f"Intraday · {universe.company_name(ticker)} ({ticker})" in [item.value for item in app.subheader]
        assert f"${bars(ticker).iloc[-1]['Close']:,.4f}" in page_text(app)


def test_old_stock_response_is_withheld(intraday_backend):
    intraday_backend["response_override"] = response("MSFT")
    app = open_intraday(run_app())
    assert not app.exception
    assert any("earlier stock selection was withheld" in item.value for item in app.error)
    assert f"${bars('MSFT').iloc[-1]['Close']:,.4f}" not in page_text(app)


def test_failed_refresh_retains_cached_values_with_visible_error(intraday_backend):
    failed = response("AAPL")
    failed.update(status="failed",message="Synthetic request timeout; cached values retained",requested=True)
    intraday_backend["response_override"] = failed
    app = open_intraday(run_app())
    assert not app.exception
    assert any("Synthetic request timeout" in item.value for item in app.warning)
    assert "last valid cached intraday" in page_text(app)
    assert f"${bars().iloc[-1]['Close']:,.4f}" in page_text(app)


def test_unavailable_is_explicit_and_has_no_price(intraday_backend):
    missing = response("AAPL")
    missing.update(frame=pd.DataFrame(),status="unavailable",message="No real provider data has been saved")
    intraday_backend["response_override"] = missing
    app = open_intraday(run_app())
    assert not app.exception
    assert any("No real provider data" in item.value for item in app.info)
    assert "LATEST AVAILABLE INTRADAY BAR CLOSE" not in page_text(app)


def test_range_selection_uses_actual_recent_sessions_and_rejects_wrong_ticker():
    latest = selected_intraday_rows(bars(),"AAPL","Latest session")
    assert len(latest) == 2 and set(latest["SessionDate"]) == {"2026-01-05"}
    assert len(selected_intraday_rows(bars(),"AAPL","Last five available sessions")) == 4
    with pytest.raises(ValueError,match="selected stock"):
        selected_intraday_rows(bars("MSFT"),"AAPL","Latest session")
    naive = bars()
    naive["Timestamp"] = naive["Timestamp"].dt.tz_localize(None)
    with pytest.raises(ValueError,match="timezone"):
        selected_intraday_rows(naive,"AAPL","Latest session")


def test_chart_price_volume_align_timezone_and_missing_intervals_not_filled():
    frame = bars()
    before = frame.copy(deep=True)
    figure = intraday_figure(frame,"AAPL","Line","America/New_York")
    price,volume = figure.data[:2]
    assert len(volume.x) == len(frame)
    assert len([x for x in price.x if x is None]) == 2
    assert [pd.Timestamp(x) for x in price.x if x is not None] == [pd.Timestamp(x) for x in volume.x]
    assert "09:30 EST" in price.text[0]
    assert "Unadjusted O" in price.text[0]
    assert len(figure.data) == 3 and figure.data[-1].name == "Provisional"
    candle = intraday_figure(frame,"AAPL","Candlestick","Asia/Kuala_Lumpur")
    assert candle.data[0].type == "candlestick"
    assert list(candle.data[0].close) == list(frame["Close"])
    pd.testing.assert_frame_equal(frame,before)


@pytest.mark.parametrize("view", ["Line", "Candlestick"])
def test_volume_default_and_reset_include_zero_and_small_bars(view):
    frame = bars()
    frame["Volume"] = [0, 25, 1200, 2_500_000]
    figure = intraday_figure(frame, "AAPL", view, "America/New_York")
    volume = next(trace for trace in figure.data if trace.type == "bar")
    assert list(volume.y) == [0, 25, 1200, 2_500_000]
    assert len(volume.x) == len(frame)
    axis = figure.layout.yaxis2
    assert axis.type == "linear" and axis.rangemode == "tozero"
    assert axis.autorange is True and axis.range is None
    assert axis.fixedrange is False  # User zoom remains available.


def test_chart_resets_old_session_zoom_but_preserves_same_view_poll_zoom():
    frame = bars()
    five_sessions = intraday_figure(frame, "AAPL", "Line", "UTC")
    latest = selected_intraday_rows(frame, "AAPL", "Latest session")
    initial = intraday_figure(latest, "AAPL", "Line", "UTC")
    added = latest.iloc[[-1]].copy()
    added["Timestamp"] += pd.Timedelta(minutes=5)
    added["BarEnd"] += pd.Timedelta(minutes=5)
    added["Volume"] = 3_000_000
    polled = intraday_figure(pd.concat([latest, added], ignore_index=True), "AAPL", "Line", "UTC")
    assert initial.layout.uirevision != five_sessions.layout.uirevision
    assert initial.layout.uirevision == polled.layout.uirevision
    assert initial.layout.uirevision.startswith("intraday-volume-zero-v2:")


def test_compatible_previous_session_reference_and_readable_provider_label(intraday_backend):
    result = response("AAPL")
    result["metadata"].update(provider="yahoo_yfinance",provider_label="Yahoo Finance via yfinance")
    result["previous_close"] = {"available":True,"change":4.0,"percent":4.0,
                               "session_date":"2026-01-02","reference_close":100.0}
    intraday_backend["response_override"] = result
    app = open_intraday(run_app())
    text = page_text(app)
    assert "Provider: Yahoo Finance via yfinance" in text
    assert "previous regular session's final five-minute bar close (2026-01-02)" in text
    assert "+4.0000 USD (+4.00%)" in text
    assert "same intraday provider and price basis" in text
    assert "not the official exchange closing-auction price" in text
    assert any('class="md-hero"' in str(e.proto.body) for e in app.get("html"))


def test_unverified_previous_close_is_explicitly_unavailable(intraday_backend):
    result = response("AAPL")
    result["previous_close"] = {"available":False,"reason":"Prior final bar is missing or incompatible."}
    intraday_backend["response_override"] = result
    app = open_intraday(run_app())
    text = page_text(app)
    assert "Previous-session change unavailable" in text
    assert "Prior final bar is missing or incompatible" in text
    assert "No adjusted daily close is substituted" in text


def test_scoped_fragment_tick_does_not_recompute_daily_prediction(intraday_backend):
    # A public keyed-fragment callback targets the same stored fragment used by
    # timed reruns. It proves isolation without waiting or contacting a feed.
    app = AppTest.from_string('''
import streamlit as st
from src.dashboard import main
main()
st.button("Synthetic scoped tick",key="synthetic_fragment_tick",
          on_click=lambda: st.rerun("intraday-monitor-AAPL"))
''',default_timeout=60)
    app.session_state["market_tabs"] = "Intraday"
    app.run()
    assert not app.exception,[item.message for item in app.exception]
    app.toggle(key="intraday_auto_AAPL").set_value(True).run()
    assert not app.exception,[item.message for item in app.exception]
    prediction_count = len(intraday_backend["prediction_calls"])
    refresh_count = len([call for call in intraday_backend["calls"] if call[0] == "refresh"])
    app.button(key="synthetic_fragment_tick").click().run()
    assert not app.exception,[item.message for item in app.exception]
    assert len(intraday_backend["prediction_calls"]) == prediction_count
    assert len([call for call in intraday_backend["calls"] if call[0] == "refresh"]) == refresh_count + 1
    assert intraday_backend["calls"][-1] == ("refresh","AAPL",True)
