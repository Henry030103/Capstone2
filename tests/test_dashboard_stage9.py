"""Stage 9 interface: market/exchange/stock selector, badges, first-view download, watchlist (synthetic data)."""

from datetime import date

import pytest
from streamlit.testing.v1 import AppTest

from src import dashboard, dashboard_watchlist, on_demand, universe
from test_dashboard import APP_PATH, synthetic_history, synthetic_metadata


@pytest.fixture
def backend(monkeypatch):
    frames = {t: synthetic_history(ticker=t, base=100 + i * 10 + 0.123456789)
              for i, t in enumerate(["AAPL", "MSFT", "AMZN", "GOOGL", "NVDA"])}
    frames["TSLA"] = long_history("TSLA")          # 80 sessions so the applied model can forecast
    calls = {"first": [], "refresh": []}

    def load(ticker):
        if ticker not in frames:
            raise FileNotFoundError("missing")
        return frames[ticker].copy(), synthetic_metadata(ticker, frames[ticker], "synthetic-v1")

    def first_download(ticker, session, **kwargs):
        calls["first"].append(ticker)
        frames[ticker] = synthetic_history(ticker=ticker, base=50.123456789)
        return {"status": "updated", "ticker": ticker, "message": "ok"}

    monkeypatch.setattr(dashboard.storage, "load_monitoring", load)
    monkeypatch.setattr(dashboard.storage, "monitoring_revision",
                        lambda t: "synthetic-v1" if t in frames else "missing")
    monkeypatch.setattr(dashboard.collection, "refresh_monitoring",
                        lambda t: calls["refresh"].append(t) or {"status": "unchanged", "ticker": t, "message": "x"})
    monkeypatch.setattr(dashboard.market_calendar, "latest_completed_session", lambda *a: date(2026, 1, 5))
    monkeypatch.setattr(on_demand, "has_data", lambda t, *a: t in frames)
    monkeypatch.setattr(on_demand, "first_download", first_download)
    monkeypatch.setattr(on_demand, "touch", lambda *a, **k: None)
    dashboard.load_saved_monitoring.clear()
    yield {"frames": frames, "calls": calls}
    dashboard.load_saved_monitoring.clear()


def long_history(ticker: str, count: int = 80):
    import numpy as np
    import pandas as pd
    from src.market_calendar import expected_sessions
    days = expected_sessions(date(2025, 8, 1), date(2026, 1, 5))[-count:]
    close = 200 + np.arange(len(days)) * .3 + np.sin(np.arange(len(days)))
    return pd.DataFrame({"Date": pd.to_datetime(days), "Ticker": ticker, "Open": close - .1, "High": close + 2,
                         "Low": close - 2, "Close": close, "Volume": 1000.0 + np.arange(len(days))})


def run(app=None):
    app = (app if app is not None else AppTest.from_file(str(APP_PATH), default_timeout=60)).run()
    assert not app.exception, [e.message for e in app.exception]
    return app


def stock_box(app):
    return app.selectbox(key="selected_stock")


def test_sidebar_market_exchange_and_full_stock_list(backend):
    app = run()
    assert app.selectbox(key="market").options == ["United States · USD", "Malaysia (Bursa) · MYR"]
    assert app.selectbox(key="exchange_filter").options == ["All US exchanges", *universe.EXCHANGES]
    box = stock_box(app)
    assert len(box.options) >= 5000 and box.value == "AAPL"
    assert box.options[0].startswith("AAPL — Apple Inc. · Nasdaq · ⭐ Evaluated")
    assert any(option.startswith("TSLA — Tesla") and "Applied model" in option for option in box.options)
    assert "⭐ Evaluated" in " ".join(e.value for e in app.markdown) + " ".join(
        str(e.proto.body) for e in app.get("html"))


def test_exchange_filter_narrows_list_and_resets_selection(backend):
    app = run()
    app.selectbox(key="exchange_filter").set_value("NYSE")
    run(app)
    box = stock_box(app)
    assert all("· NYSE ·" in option for option in box.options)
    assert box.value == universe.stock_options("NYSE")[0]                      # AAPL is not on NYSE


def test_applied_stock_shows_forecast_with_evidence_and_no_history_record(backend):
    app = run()
    stock_box(app).set_value("TSLA")
    run(app)
    html = " ".join(str(e.proto.body) for e in app.get("html"))
    assert "Applied model" in html
    assert "Tesla, Inc.</h1>" in html and ">TSLA · " in html
    text = " ".join(e.value for e in list(app.markdown) + list(app.caption))
    assert "PREDICTED DIRECTION" in text and ("Bullish" in text or "Bearish" in text)
    assert "tested on 50 other US stocks" in text
    assert "WHY THIS FORECAST" in text and "Top drivers" in text    # direction card; the risk card keeps its own RELIABILITY
    assert "pushes up" in text and ("↑" in text or "↓" in text)
    assert "correct about 52 of 100 times" in text      # the test result stays in Forecast details
    assert "internal score, not a confidence" in text
    assert "Signal history records the five evaluated stocks only" in text
    assert backend["calls"]["first"] == []                                     # already saved: no download


def test_first_view_downloads_a_new_stock_once(backend):
    app = run()
    stock_box(app).set_value("JPM")
    run(app)
    assert backend["calls"]["first"] == ["JPM"]
    assert ">JPM · " in " ".join(str(e.proto.body) for e in app.get("html"))
    run(app)
    assert backend["calls"]["first"] == ["JPM"]                                # not downloaded again


def test_first_view_failure_and_limit_messages(backend, monkeypatch):
    monkeypatch.setattr(on_demand, "first_download", lambda *a, **k: {"status": "failed", "message": "provider error"})
    app = run()
    stock_box(app).set_value("JPM")
    run(app)
    assert any("could not be downloaded" in e.value for e in app.error)
    assert app.button(key="retry_download_JPM") is not None

    def limited(*a, **k):
        raise on_demand.OnDemandError("session_limit", "You have opened 15 new stocks in the last hour.")
    monkeypatch.setattr(on_demand, "first_download", limited)
    stock_box(app).set_value("NFLX")
    run(app)
    assert any("15 new stocks" in w.value for w in app.warning)


def test_watchlist_toggle_and_overview(backend):
    app = run()
    stock_box(app).set_value("TSLA")
    run(app)
    app.button(key="watch_add_TSLA").click()
    run(app)
    watch = app.query_params["watch"]
    assert (watch[0] if isinstance(watch, list) else watch) == "AAPL,MSFT,AMZN,GOOGL,NVDA,TSLA"
    app.button(key="nav_watchlist").click()
    run(app)
    table = app.dataframe[0].value
    assert list(table["Stock"]) == ["AAPL", "MSFT", "AMZN", "GOOGL", "NVDA", "TSLA"]
    tsla = table.loc[table["Stock"] == "TSLA", "Direction tomorrow"].iloc[0]
    assert not tsla.startswith("⭐") and ("Bullish" in tsla or "Bearish" in tsla) and "reliab" not in tsla
    assert table.loc[table["Stock"] == "AAPL", "Direction tomorrow"].iloc[0].startswith("⭐")
    risk_value = table.loc[table["Stock"] == "TSLA", "Risk (next 20 days)"].iloc[0]
    assert risk_value.split(" ")[0] in {"Low", "Medium", "High"} and "% a day" in risk_value


def test_watchlist_from_url_ignores_unknown_symbols_and_reports_not_downloaded(backend):
    app = AppTest.from_file(str(APP_PATH), default_timeout=60)
    app.query_params["watch"] = "TSLA,ZZZZQ,JPM"
    run(app)
    app.button(key="nav_watchlist").click()
    run(app)
    table = app.dataframe[0].value
    assert list(table["Stock"]) == ["TSLA", "JPM"]
    assert table.loc[table["Stock"] == "JPM", "Status"].iloc[0].startswith("Not downloaded yet")


def test_open_selected_row_switches_to_stock_view(monkeypatch):
    class Selection:
        rows = [1]
    state = {"watchlist_table": type("Event", (), {"selection": Selection()})(), "_watchlist_rows": ["AAPL", "TSLA"]}
    monkeypatch.setattr(dashboard_watchlist.st, "session_state", state)
    dashboard_watchlist._open_selected()
    assert state["selected_stock"] == "TSLA" and state["main_view"] == "Stock"
    assert state["exchange_filter"] == "All US exchanges"


def test_market_status_text():
    from datetime import datetime, timezone
    assert dashboard.market_status(datetime(2026, 11, 18, 15, 0, tzinfo=timezone.utc)).startswith("Open · closes 4:00 pm")
    assert dashboard.market_status(datetime(2026, 11, 18, 12, 0, tzinfo=timezone.utc)).startswith("Closed · opens 9:30 am")
    assert dashboard.market_status(datetime(2026, 11, 22, 15, 0, tzinfo=timezone.utc)).startswith("Closed · next session")


def test_out_of_range_warning_uses_plain_language():
    app = AppTest.from_string("""
from src.dashboard_prediction import _unusual_warning
_unusual_warning({"scope": "applied", "probability": 0.925,
             "input_range": {"extreme": [{"feature": "macd", "name": "MACD (USD)", "sd": 74.5}]}})
""").run()
    warning = " ".join(w.value for w in app.warning)
    assert "Unusual stock for this model" in warning
    assert "even less dependable" in warning and "Ignore the 92.5% model score in Forecast details" in warning
    assert "MACD (USD) 74 standard deviations" in warning
