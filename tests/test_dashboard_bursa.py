"""Stage 9 Part B interface: Malaysia market, Bursa stock list and a Bursa stock page (synthetic data)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from src import dashboard, dashboard_watchlist, markets, on_demand, universe
from test_dashboard import APP_PATH, synthetic_history, synthetic_metadata

BURSA_LAST = date(2026, 1, 6)


def bursa_history(ticker="MY.1155", count=90):
    days = markets.expected_sessions(markets.MY, date(2025, 8, 1), BURSA_LAST)[-count:]
    close = 9.5 + np.arange(len(days)) * .005 + .05 * np.sin(np.arange(len(days)))
    return pd.DataFrame({"Date": pd.to_datetime(days), "Ticker": ticker, "Open": close - .01, "High": close + .05,
                         "Low": close - .05, "Close": close, "Volume": 1e6 + np.arange(len(days))})


@pytest.fixture
def backend(monkeypatch):
    frames = {t: synthetic_history(ticker=t, base=100 + i * 10 + 0.123456789)
              for i, t in enumerate(["AAPL", "MSFT", "AMZN", "GOOGL", "NVDA"])}
    frames["MY.1155"] = bursa_history()
    calls = {"first": []}

    def load(ticker):
        if ticker not in frames:
            raise FileNotFoundError("missing")
        return frames[ticker].copy(), synthetic_metadata(ticker, frames[ticker], "synthetic-v1")

    def first_download(ticker, session, **kwargs):
        calls["first"].append(ticker)
        frames[ticker] = bursa_history(ticker)
        return {"status": "updated", "ticker": ticker, "message": "ok"}

    original = markets.latest_completed_session
    monkeypatch.setattr(markets, "latest_completed_session",
                        lambda market, now=None: BURSA_LAST if market is markets.MY else original(market, now))
    monkeypatch.setattr(dashboard.storage, "load_monitoring", load)
    monkeypatch.setattr(dashboard.storage, "monitoring_revision",
                        lambda t: "synthetic-v1" if t in frames else "missing")
    monkeypatch.setattr(dashboard.market_calendar, "latest_completed_session", lambda *a: date(2026, 1, 5))
    monkeypatch.setattr(on_demand, "has_data", lambda t, *a: t in frames)
    monkeypatch.setattr(on_demand, "first_download", first_download)
    monkeypatch.setattr(on_demand, "touch", lambda *a, **k: None)
    dashboard.load_saved_monitoring.clear()
    yield {"frames": frames, "calls": calls}
    dashboard.load_saved_monitoring.clear()


def run(app=None):
    app = (app if app is not None else AppTest.from_file(str(APP_PATH), default_timeout=60)).run()
    assert not app.exception, [e.message for e in app.exception]
    return app


def texts(app) -> str:
    return " ".join([e.value for e in list(app.markdown) + list(app.caption) + list(app.info) + list(app.warning)]
                    + [str(e.proto.body) for e in app.get("html")])


def open_malaysia(app):
    app.selectbox(key="market").set_value("MY")
    return run(app)


# --------------------------------------------------------------------------- directory

def test_bursa_directory_snapshot_is_complete_and_ranked():
    frame, info = universe.bursa_directory()
    assert len(frame) >= universe.BURSA_MINIMUM_ROWS and info["copy"] == "committed snapshot"
    assert frame.sort_values("rank")["ticker"].iloc[0] == "MY.1155"
    assert not frame["code"].str.endswith(("EA", "PA", "PC")).any()          # no ETFs or preference shares
    assert "MY.5235SS" in set(frame["ticker"])                                # stapled securities kept
    assert len(universe.stock_options("Top 100 (largest)")) == 100
    assert universe.option_label("MY.1155") == ("MAYBANK · 1155 — Malayan Banking Berhad · Bursa Malaysia · "
                                                "Applied model")
    assert universe.company_name("MY.1155") == "Malayan Banking Berhad" and universe.is_listed("MY.0166")


def test_build_bursa_filters_instruments_and_ranks_by_market_value():
    quotes = [{"symbol": f"{2000 + i:04d}.KL", "shortName": f"S{i}", "longName": f"Stock {i} Berhad",
               "marketCap": 1e9 - i, "quoteType": "EQUITY"} for i in range(820)]
    quotes += [{"symbol": "1155.KL", "shortName": "MAYBANK", "longName": "Malayan Banking Berhad", "marketCap": 9e12},
               {"symbol": "1295.KL", "shortName": "PBBANK", "marketCap": 8e12},
               {"symbol": "5347.KL", "shortName": "TENAGA", "marketCap": 7e12},
               {"symbol": "0820EA.KL", "shortName": "ETF", "marketCap": 1e13},
               {"symbol": "8664PA.KL", "shortName": "PREF"}, {"symbol": "8877R1.KL"}]
    frame = universe.build_bursa(quotes)
    assert list(frame["ticker"].head(3)) == ["MY.1155", "MY.1295", "MY.5347"]
    assert not frame["code"].isin(["0820EA", "8664PA", "8877R1"]).any()
    assert frame.loc[frame["ticker"] == "MY.1295", "name"].iloc[0] == "PBBANK"      # short name when no long name
    with pytest.raises(universe.UniverseError):
        universe.build_bursa(quotes[:50])


# --------------------------------------------------------------------------- interface

def test_malaysia_market_lists_top_100_then_all_bursa_stocks(backend):
    app = open_malaysia(run())
    assert app.selectbox(key="bursa_filter").options == ["Top 100 (largest)", "All Bursa stocks"]
    box = app.selectbox(key="selected_stock")
    assert len(box.options) == 100 and box.value == "MY.1155"
    assert box.options[0].startswith("MAYBANK · 1155 — Malayan Banking Berhad")
    assert "Bursa Malaysia ·" in texts(app)
    app.selectbox(key="bursa_filter").set_value("All Bursa stocks")
    run(app)
    assert len(app.selectbox(key="selected_stock").options) >= universe.BURSA_MINIMUM_ROWS


def test_bursa_stock_page_uses_ringgit_malaysia_and_its_own_evidence(backend):
    app = open_malaysia(run())
    assert any(h.value == "Malayan Banking Berhad · MAYBANK · 1155" for h in app.header)
    text = texts(app)
    assert "MARKET DESK / MALAYSIA · BURSA MALAYSIA" in text
    close = next(m for m in app.metric if m.label == "Adjusted close (MYR)")
    assert close.value.startswith("RM")
    assert "Bursa Malaysia · MYR" in text
    assert "RISK LEVEL" in text and "PREDICTED DIRECTION" in text
    assert "Bursa" in text and "tested on 50 other US stocks" not in text
    assert "Signal history records the five evaluated stocks only" in text
    assert backend["calls"]["first"] == []


def test_switching_markets_restores_the_last_stock_in_each(backend):
    app = run()
    app.selectbox(key="selected_stock").set_value("MSFT")
    run(app)
    open_malaysia(app)
    assert app.selectbox(key="selected_stock").value == "MY.1155"
    app.selectbox(key="market").set_value("US")
    run(app)
    assert app.selectbox(key="selected_stock").value == "MSFT"


def test_first_view_downloads_a_bursa_stock(backend):
    app = open_malaysia(run())
    app.selectbox(key="selected_stock").set_value("MY.1295")
    run(app)
    assert backend["calls"]["first"] == ["MY.1295"]
    assert any(h.value.endswith("PBBANK · 1295") for h in app.header)


def test_watchlist_mixes_markets_with_their_own_currency(backend):
    app = AppTest.from_file(str(APP_PATH), default_timeout=60)
    app.query_params["watch"] = "AAPL,MY.1155,MY.1295"
    run(app)
    app.segmented_control(key="main_view").set_value("Watchlist")
    run(app)
    table = app.dataframe[0].value
    assert list(table["Stock"]) == ["AAPL", "MAYBANK (1155)", "PBBANK (1295)"]
    assert table.loc[table["Stock"] == "AAPL", "Last close"].iloc[0].startswith("$")
    assert table.loc[table["Stock"] == "MAYBANK (1155)", "Last close"].iloc[0].startswith("RM")
    assert table.loc[table["Stock"] == "PBBANK (1295)", "Status"].iloc[0].startswith("Not downloaded")


def test_opening_a_bursa_watchlist_row_switches_market(monkeypatch):
    state = {"watchlist_table": {"selection": {"rows": [1]}}, "_watchlist_rows": ["AAPL", "MY.1155"]}
    monkeypatch.setattr(dashboard_watchlist.st, "session_state", state)
    dashboard_watchlist._open_selected()
    assert state["selected_stock"] == "MY.1155" and state["market"] == "MY"
    assert state["bursa_filter"] == "All Bursa stocks" and state["main_view"] == "Stock"
