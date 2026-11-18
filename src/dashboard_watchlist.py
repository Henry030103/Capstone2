"""Personal watchlist and Watchlist overview page.

The watchlist is stored in the page's web address (``?watch=AAPL,TSLA``), so it
is private to each user, survives refreshes and can be bookmarked, and nothing
is stored on the server. Without the parameter, the five evaluated stocks are
shown. Opening the overview counts as viewing each listed stock, which keeps
on-demand watchlist stocks from being tidied away.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS
from src import on_demand, risk, universe


WATCH_PARAM = "watch"
MAX_ITEMS = 30


def get_watchlist() -> list[str]:
    raw = st.query_params.get(WATCH_PARAM)
    if raw is None:
        return list(RESEARCH_STOCKS)
    items = dict.fromkeys(part.strip().upper() for part in str(raw).split(",") if part.strip())
    return [ticker for ticker in items if universe.is_listed(ticker)][:MAX_ITEMS]


def set_watchlist(items: list[str]) -> None:
    st.query_params[WATCH_PARAM] = ",".join(dict.fromkeys(items))[:2000]


def _add(ticker: str) -> None:
    items = get_watchlist()
    if ticker not in items:
        if len(items) >= MAX_ITEMS:
            st.session_state["_watchlist_message"] = f"The watchlist holds at most {MAX_ITEMS} stocks."
            return
        set_watchlist([*items, ticker])


def _remove(ticker: str) -> None:
    set_watchlist([t for t in get_watchlist() if t != ticker])


def watchlist_toggle(ticker: str) -> None:
    """Star button on a stock page."""
    if ticker in get_watchlist():
        st.button("★ In watchlist", key=f"watch_remove_{ticker}", width="stretch", on_click=_remove, args=(ticker,),
                  help="Remove this stock from your watchlist")
    else:
        st.button("☆ Add to watchlist", key=f"watch_add_{ticker}", width="stretch", on_click=_add, args=(ticker,),
                  help="Save this stock in your watchlist (kept in this page's web address)")


def _open_selected() -> None:
    selection = st.session_state.get("watchlist_table")
    rows = getattr(getattr(selection, "selection", None), "rows", None) or (
        selection.get("selection", {}).get("rows", []) if isinstance(selection, dict) else [])
    tickers = st.session_state.get("_watchlist_rows", [])
    if rows and rows[0] < len(tickers):
        st.session_state["selected_stock"] = tickers[rows[0]]
        st.session_state["exchange_filter"] = "All US exchanges"
        st.session_state["main_view"] = "Stock"


def _row(ticker: str, expected) -> dict:
    from src import dashboard, prediction
    from src.dashboard_metrics import latest_session_summary
    info = universe.lookup(ticker) or {"symbol": ticker, "name": ticker, "exchange": ""}
    row = {"Stock": info["symbol"], "Company": info["name"], "Exchange": info["exchange"],
           "Last close (USD)": None, "Change %": None, "Data up to": "—", "Status": "Not downloaded yet",
           "Risk (next 20 days)": "—", "Direction tomorrow": "Open to see"}
    if not on_demand.has_data(ticker):
        row["Status"] = "Not downloaded yet · open to download"
        return row
    try:
        revision = dashboard._revision(ticker)
        frame, metadata = dashboard.load_saved_monitoring(ticker, revision)
        summary = latest_session_summary(frame)
        row.update({"Last close (USD)": summary["latest_close"], "Change %": summary["change_pct"],
                    "Data up to": summary["latest_date"].isoformat(),
                    "Status": "Up to date" if expected and summary["latest_date"] >= expected else "Needs refresh"})
        try:
            outlook = risk.risk_outlook(frame)
            row["Risk (next 20 days)"] = f"{outlook['level']} · ±{outlook['expected_daily_move_pct']:.1f}%/day"
        except risk.RiskUnavailable:
            row["Risk (next 20 days)"] = "Unavailable"
        result = prediction.predict_monitoring(frame, ticker, revision, metadata.get("quality_report"))
        prefix = "⭐ " if universe.is_evaluated(ticker) else ""
        if result.get("status") == "unavailable":
            row["Direction tomorrow"] = f"{prefix}Unavailable"
        else:
            flag = " ⚠ out of range" if (result.get("input_range") or {}).get("extreme") else ""
            row["Direction tomorrow"] = f"{prefix}{result['direction']} (low reliability){flag}"
        if ticker not in DASHBOARD_STOCKS:
            on_demand.touch(ticker)
    except Exception as error:  # noqa: BLE001 - one bad stock must not break the overview
        row["Status"] = f"Unreadable ({type(error).__name__})"
    return row


def render_watchlist_overview() -> None:
    from src import market_calendar
    st.caption("MARKET DESK / WATCHLIST")
    st.header("Watchlist")
    st.caption("Your saved stocks at a glance. Click a row to open that stock. The list is kept in this page's web "
               "address — bookmark the page to keep it. Risk (how much the price is likely to swing each day) has "
               "good tested reliability; the direction signal is low reliability (about 52 in 100). ⭐ marks the five "
               "evaluated stocks; ⚠ means the stock is unusual for the direction model.")
    message = st.session_state.pop("_watchlist_message", None)
    if message:
        st.warning(message)
    items = get_watchlist()
    try:
        expected = market_calendar.latest_completed_session()
    except Exception:  # noqa: BLE001
        expected = None
    if not items:
        st.info("Your watchlist is empty. Open a stock and choose ☆ Add to watchlist, or add one below.")
    else:
        table = pd.DataFrame([_row(ticker, expected) for ticker in items])
        st.session_state["_watchlist_rows"] = items
        st.dataframe(
            table, key="watchlist_table", on_select=_open_selected, selection_mode="single-row", hide_index=True,
            width="stretch",
            column_config={
                "Last close (USD)": st.column_config.NumberColumn(format="$%.2f"),
                "Change %": st.column_config.NumberColumn(format="%+.2f%%"),
            },
        )
        st.caption(f"{len(items)} of {MAX_ITEMS} stocks · Prices are adjusted daily closes from saved data; nothing "
                   "is downloaded on this page. Stocks marked 'Not downloaded yet' download when opened.")
    with st.expander("Edit watchlist"):
        add_col, button_col = st.columns([4, 1], vertical_alignment="bottom")
        with add_col:
            choice = st.selectbox("Add a stock", universe.stock_options(), index=None, key="watchlist_add_choice",
                                  format_func=universe.option_label, placeholder="Search or choose a stock…")
        with button_col:
            if st.button("Add", key="watchlist_add_button", disabled=choice is None, width="stretch"):
                _add(choice)
                st.rerun()
        if items:
            keep = st.multiselect("Stocks in your watchlist (remove with ×)", items, default=items,
                                  format_func=universe.display_symbol, key="watchlist_keep")
            if keep != items and st.button("Save changes", key="watchlist_save"):
                set_watchlist(keep)
                st.rerun()
        if st.button("Reset to the five evaluated stocks", key="watchlist_reset"):
            set_watchlist(list(RESEARCH_STOCKS))
            st.rerun()
