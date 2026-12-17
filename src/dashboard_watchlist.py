"""Personal watchlist and Watchlist overview page.

The watchlist is stored in the page's web address (``?watch=AAPL,MY.1155``), so it
is private to each user, survives refreshes and can be bookmarked, and nothing
is stored on the server. Without the parameter, the five evaluated stocks are
shown. Opening the overview counts as viewing each listed stock, which keeps
on-demand watchlist stocks from being tidied away.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS
from src import forecast_summary, markets, on_demand, risk, universe, watchlist_summary


WATCH_PARAM = "watch"
MAX_ITEMS = 30
DIRECTION_WORDS = {"Bullish": "↑ Bullish (up)", "Bearish": "↓ Bearish (down)"}


def get_watchlist() -> list[str]:
    raw = st.query_params.get(WATCH_PARAM)
    if raw is None:
        return list(RESEARCH_STOCKS)
    items = dict.fromkeys(part.strip().upper() for part in str(raw).split(",") if part.strip())
    return [ticker for ticker in items if universe.is_listed(ticker)][:MAX_ITEMS]


def set_watchlist(items: list[str]) -> None:
    st.query_params[WATCH_PARAM] = ",".join(dict.fromkeys(items))[:2000]
    from src import dashboard_account          # saves to the signed-in user's account when accounts are on
    dashboard_account.sync_watchlist(list(dict.fromkeys(items)))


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
        ticker = tickers[rows[0]]
        st.session_state["selected_stock"] = ticker
        if markets.is_bursa(ticker):
            st.session_state["market"] = "MY"
            st.session_state["bursa_filter"] = universe.BURSA_FILTERS[1]      # "All Bursa stocks" always contains it
        else:
            st.session_state["market"] = "US"
            st.session_state["exchange_filter"] = "All US exchanges"
        st.session_state["main_view"] = "Stock"


def _row(ticker: str, expected) -> dict:
    """``expected`` maps a market code to its latest completed session (or None)."""
    from src import dashboard
    from src.dashboard_metrics import latest_session_summary
    market = markets.market_for(ticker)
    info = universe.lookup(ticker) or {"symbol": ticker, "name": ticker, "exchange": market.exchange_label}
    symbol = f"{info['symbol']} ({info['code']})" if market is markets.MY and info.get("code") else info["symbol"]
    row = {"Stock": symbol, "Company": info["name"],
           "Last close": "—", "Change %": None, "Data up to": "—", "Status": "Not downloaded yet",
           "Risk (next 20 days)": "—", "Direction tomorrow": "Open to see"}
    latest_expected = (expected or {}).get(market.code)
    if not on_demand.has_data(ticker):
        row["Status"] = "Not downloaded yet · open to download"
        return row
    try:
        revision = dashboard._revision(ticker)
        frame, metadata = dashboard.load_saved_monitoring(ticker, revision)
        summary = latest_session_summary(frame)
        row.update({"Last close": market.money(summary["latest_close"]), "Change %": summary["change_pct"],
                    "Data up to": summary["latest_date"].isoformat(),
                    "Status": ("Up to date" if latest_expected and summary["latest_date"] >= latest_expected
                               else "Older data")})
        try:
            outlook = risk.risk_outlook(frame)
            row["Risk (next 20 days)"] = f"{outlook['level']} · {outlook['expected_daily_move_pct']:.1f}% a day"
            row["_level"], row["_move"] = outlook["level"], outlook["expected_daily_move_pct"]   # for the summary card
        except risk.RiskUnavailable:
            row["Risk (next 20 days)"] = "Unavailable"
        summary = forecast_summary.direction_summary(frame, ticker, revision, metadata.get("quality_report"))
        prefix = "⭐ " if universe.is_evaluated(ticker) else ""
        if summary.get("status") == "unavailable":
            row["Direction tomorrow"] = f"{prefix}Unavailable"
        else:
            flag = " ⚠" if summary.get("out_of_range") else ""
            row["Direction tomorrow"] = f"{prefix}{DIRECTION_WORDS.get(summary['direction'], summary['direction'])}{flag}"
        if ticker not in DASHBOARD_STOCKS:
            on_demand.touch(ticker)
    except Exception as error:  # noqa: BLE001 - one bad stock must not break the overview
        row["Status"] = f"Unreadable ({type(error).__name__})"
    return row


def _all_options() -> list[str]:
    options = list(universe.stock_options())
    try:
        options += universe.stock_options(universe.BURSA_FILTERS[1])
    except universe.UniverseError:
        pass
    return options


def render_watchlist_overview() -> None:
    st.caption("STOCKINSIGHT / WATCHLIST")
    st.header("Watchlist")
    st.caption("Your saved stocks at a glance. Click a row to open that stock.")
    with st.expander("What the columns mean"):
        st.markdown(
            "- **Risk** — how much the price usually moves in a day over the next 20 trading days.\n"
            "- **Direction tomorrow** — whether the next trading day may close up or down. An estimate for "
            "decision support, not advice.\n"
            "- ⭐ one of the five evaluated stocks · ⚠ the stock is unusual for the direction model.\n"
            "- Prices are in each stock's own currency ($ or RM). Signed out, the list lives in this page's web "
            "address, so bookmark the page to keep it.")
    message = st.session_state.pop("_watchlist_message", None)
    if message:
        st.warning(message)
    items = get_watchlist()
    expected = {}
    for market in markets.MARKETS.values():
        try:
            expected[market.code] = markets.latest_completed_session(market)
        except Exception:  # noqa: BLE001 - freshness then shows "Older data" rather than failing
            expected[market.code] = None
    if not items:
        st.info("Your watchlist is empty. Open a stock and choose ☆ Add to watchlist, or add one below.")
    else:
        rows = [_row(ticker, expected) for ticker in items]
        table = pd.DataFrame(rows)
        st.session_state["_watchlist_rows"] = items
        summary = watchlist_summary.summarise([(r["Stock"], r.get("_level"), r.get("_move")) for r in rows])
        if summary:
            st.html(watchlist_summary.summary_html(summary))
        st.dataframe(
            table, key="watchlist_table", on_select=_open_selected, selection_mode="single-row", hide_index=True,
            width="stretch",
            # The forecast columns come straight after the symbol so a phone shows them without scrolling.
            column_order=["Stock", "Direction tomorrow", "Risk (next 20 days)", "Last close", "Change %",
                          "Company", "Data up to", "Status"],
            column_config={
                "Last close": st.column_config.TextColumn(help="Adjusted daily close in the stock's own currency "
                                                               "($ for US stocks, RM for Bursa Malaysia)."),
                "Change %": st.column_config.NumberColumn(format="%+.2f%%"),
                "Status": st.column_config.TextColumn(help="Older data: newer prices exist. Open the stock and press "
                                                           "Refresh market data to fetch them."),
            },
        )
        st.caption(f"{len(items)} of {MAX_ITEMS} stocks · A stock marked 'Not downloaded yet' downloads when you "
                   "open it.")
    with st.expander("Edit watchlist"):
        add_col, button_col = st.columns([4, 1], vertical_alignment="bottom")
        with add_col:
            choice = st.selectbox("Add a stock (US or Bursa Malaysia)", _all_options(), index=None,
                                  key="watchlist_add_choice", format_func=universe.option_label,
                                  placeholder="Search or choose a stock…")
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
