"""Saved-data dashboard; ordinary page interactions never download market data.

Immutable monitoring generations are cached by their atomic pointer revision.
Synthetic frames are used only in tests, never as a runtime fallback.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import streamlit as st

from config.datasets import REFRESH_COOLDOWN_SECONDS
from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS
from src import accounts, collection, company_profile, market_calendar, markets, on_demand, storage, universe
from src.dashboard_account import choose_stock, is_member, prepare_account, require_member, show_pending_notice
from src.dashboard_home import dashboard_backdrop_styles, render_home, show_home, sparkline_uri
from src.dashboard_auth import render_auth_page, render_top_bar, requested_page
from src.dashboard_desk import render_my_desk, render_notes_panel
from src.dashboard_company import render_company_overview
from src.dashboard_facts import render_key_facts
from src.dashboard_financials import render_financials
from src.dashboard_charts import market_figure, price_figure, volume_figure
from src.dashboard_indicators import render_indicators
from src.dashboard_intraday import render_intraday
from src.dashboard_assistant import render_assistant_widget
from src.dashboard_history import render_signal_history
from src.dashboard_prediction import render_prediction
from src.dashboard_risk import render_risk_outlook
from src.dashboard_whatif import render_pain_test, render_whatif
from src.dashboard_metrics import PERIODS, latest_session_summary, quick_date_range
from src.dashboard_periods import format_pct, period_changes
from src.dashboard_theme import apply_dashboard_style, hero_html, identity_html, status_row, tiles_html
from src.dashboard_watchlist import render_watchlist_overview, watchlist_toggle


PROJECT_TITLE = (
    "An Intelligent Decision-Support Framework for Stock Market Monitoring "
    "and Trading Signal Recommendation"
)
CLEAN_COLUMNS = ["Date", "Ticker", "Open", "High", "Low", "Close", "Volume"]


def prepare_monitoring_frame(frame: pd.DataFrame, ticker: str) -> pd.DataFrame:
    """Check saved input without silently borrowing or cleaning another stock."""
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("The saved monitoring dataset is empty.")
    if not set(CLEAN_COLUMNS).issubset(frame.columns):
        raise ValueError("The saved monitoring dataset lacks the required OHLCV columns.")
    if frame["Ticker"].isna().any() or set(frame["Ticker"].astype(str)) != {ticker}:
        raise ValueError("The saved dataset does not belong exclusively to the selected stock.")
    result = frame.loc[:, CLEAN_COLUMNS].copy()
    result["Date"] = pd.to_datetime(result["Date"], errors="raise")
    if result["Date"].isna().any():
        raise ValueError("The saved monitoring dataset contains missing dates.")
    if result["Date"].dt.tz is not None:
        result["Date"] = result["Date"].dt.tz_convert(markets.market_for(ticker).timezone).dt.tz_localize(None)
    result["Date"] = result["Date"].dt.normalize()
    if result.duplicated(["Ticker", "Date"]).any():
        raise ValueError("The saved monitoring dataset contains duplicate trading dates.")
    for column in CLEAN_COLUMNS[2:]:
        result[column] = pd.to_numeric(result[column], errors="raise")
        if not np.isfinite(result[column].to_numpy(dtype=float)).all():
            raise ValueError("The saved monitoring dataset contains invalid numerical values.")
    return result.sort_values(["Ticker", "Date"]).reset_index(drop=True)


@st.cache_data(ttl=300, max_entries=24, show_spinner=False)
def load_saved_monitoring(ticker: str, revision: str) -> tuple[pd.DataFrame, dict]:
    """The pointer revision intentionally participates in the cache key."""
    frame, metadata = storage.load_monitoring(ticker)
    if metadata.get("purpose") != "monitoring" or metadata.get("ticker") != ticker:
        raise ValueError("The saved metadata is not monitoring data for the selected stock.")
    return prepare_monitoring_frame(frame, ticker), metadata


def default_date_range(frame: pd.DataFrame, full_history: bool = False) -> tuple[date, date]:
    """Return a bounded initial range; the latest-year view covers 365 days."""
    first = frame["Date"].min().date()
    last = frame["Date"].max().date()
    return (first if full_history else max(first, last - timedelta(days=365)), last)


def filter_date_range(frame: pd.DataFrame, selected_range: Any) -> tuple[pd.DataFrame, str | None]:
    """Handle incomplete, reversed, out-of-coverage, and empty selections."""
    empty = frame.iloc[0:0].copy()
    if not isinstance(selected_range, (tuple, list)) or len(selected_range) != 2:
        return empty, "Choose both a start date and an end date."
    try:
        if any(value is None for value in selected_range):
            return empty, "Choose both a start date and an end date."
        parsed = [pd.Timestamp(value) for value in selected_range]
        if any(pd.isna(value) for value in parsed):
            return empty, "Choose valid start and end dates."
        start, end = (value.date() for value in parsed)
    except (TypeError, ValueError, OverflowError):
        return empty, "Choose valid start and end dates."
    if start > end:
        return empty, "The start date must be on or before the end date."
    first, last = default_date_range(frame, full_history=True)
    if start < first or end > last:
        return empty, "Choose dates within this stock's available coverage."
    selected = frame.loc[frame["Date"].between(pd.Timestamp(start), pd.Timestamp(end))].copy()
    if selected.empty:
        return selected, "There are no saved trading sessions in that date range. Try a wider range."
    return selected, None


def retrieval_time_utc(value: Any) -> str:
    """Never silently attach a timezone to an ambiguous retrieval timestamp."""
    if not value:
        return "Not recorded"
    try:
        instant = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if instant.tzinfo is None:
            return "Unavailable (saved timestamp has no timezone)"
        return instant.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    except (TypeError, ValueError, OverflowError):
        return "Unavailable (invalid saved timestamp)"


def _revision(ticker: str) -> str:
    try:
        return storage.monitoring_revision(ticker)
    except FileNotFoundError:
        return "missing"


def _show_refresh_result(result: dict) -> None:
    status = result.get("status", "failed")
    message = str(result.get("message", "The refresh did not return an outcome."))
    if status == "updated":
        st.success(f"**Updated** — {message}")
    elif status in {"unchanged", "reused"}:
        st.info(f"**No newer session available** — {message}")
    elif status == "cooldown":
        st.warning(f"**Cooldown active** — {message}")
    elif status == "busy":
        st.warning(f"**Update in progress** — {message}")
    else:
        st.error(f"**Refresh failed** — {message}")


def _render_quality(metadata: dict) -> None:
    report = metadata.get("quality_report", {})
    if not isinstance(report, dict):
        st.warning("The saved quality report is unavailable. Refresh before relying on this data.")
        return
    quality_status = str(report.get("status", "not recorded")).replace("_", " ")
    st.caption(f"Data-quality assessment: {quality_status}.")
    missing = report.get("missing_expected_sessions", [])
    unexpected = report.get("unexpected_dates", [])
    if missing:
        st.warning(f"Quality review: {len(missing):,} expected trading session(s) are missing from the saved data.")
    if unexpected:
        st.warning(f"Quality review: {len(unexpected):,} unexpected date(s) were excluded during cleaning.")
    warnings = list(metadata.get("warnings", [])) + list(report.get("warnings", []))
    warnings = list(dict.fromkeys(str(item) for item in warnings))
    if warnings and not missing and not unexpected:
        st.warning("This dataset has review warnings. See the quality details below.")
    with st.expander("Data quality and collection details"):
        for warning in warnings[:12]:
            st.write(f"- {warning}")
        if len(warnings) > 12:
            st.caption(f"Showing 12 of {len(warnings)} warnings. The full report follows.")
        st.json(report)
        st.caption(f"Monitoring version: {metadata.get('version_id', 'not recorded')}")


def _compact_volume(value: float) -> str:
    for divisor, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= divisor:
            return f"{value / divisor:,.2f}{suffix}"
    return f"{value:,.0f}"


def _summary_parts(frame: pd.DataFrame, market: markets.Market = markets.US) -> dict:
    """HTML for the price header and the period tiles, plus any reason the change is unavailable."""
    summary = latest_session_summary(frame)
    change, percent = summary["change_usd"], summary["change_pct"]
    if change is None or percent is None:
        change_text = change_pct = None
        tone = "flat"
    else:
        change_text = f"{'+' if change > 0 else '-' if change < 0 else ''}{market.money(abs(change))}"
        change_pct = format_pct(percent) if change != 0 else "0.00%"
        tone = "up" if change > 0 else "down" if change < 0 else "flat"
    tiles = []
    for tile in period_changes(frame, percent):
        value = tile["pct"]
        tiles.append((tile["label"], format_pct(value),
                      "na" if value is None else "up" if value > 0 else "down" if value < 0 else "flat"))
    previous = summary["previous_session"]
    as_of = f"At close on {summary['latest_date'].isoformat()} · {market.exchange_label} · adjusted prices"
    return {
        "hero": hero_html(f"{summary['latest_close']:,.2f}", market.currency, change_text, change_pct, tone, as_of),
        "tiles": tiles_html(tiles, [("Volume", _compact_volume(summary["latest_volume"]) + " shares"),
                                    ("Previous session", previous.isoformat() if previous else "unverified")]),
        "reason": summary["change_reason"],
    }


def _period_controls(frame: pd.DataFrame, ticker: str, revision: str):
    city = markets.market_for(ticker).city
    period_column, view_column = st.columns([5, 2], gap="medium", wrap=True)
    with period_column:
        saved_period = st.session_state.get("_pref_period")
        preset = st.radio("Chart period", PERIODS, index=PERIODS.index(saved_period if saved_period in PERIODS else "1Y"),
                          horizontal=True, key=f"period_{ticker}")
    with view_column:
        saved_view = st.session_state.get("_pref_view")
        view = st.radio("Chart view", ("Line", "Candlestick"), index=1 if saved_view == "Candlestick" else 0,
                        horizontal=True, key=f"chart_view_{ticker}")
    first, last = default_date_range(frame, full_history=True)
    memory_key = f"last_valid_range_{ticker}"
    if preset == "Custom":
        initial = st.session_state.get(memory_key, quick_date_range(frame, "1Y"))
        initial = (max(first, min(last, initial[0])), max(first, min(last, initial[1])))
        selected_range = st.date_input(
            "Trading-date range", value=initial, min_value=first, max_value=last,
            key=f"custom_range_{ticker}_{revision}", format="YYYY-MM-DD",
            help=f"Choose both endpoints. Dates are inclusive and refer to {city} trading dates.",
        )
    else:
        selected_range = quick_date_range(frame, preset)
    selected, message = filter_date_range(frame, selected_range)
    if not message:
        st.session_state[memory_key] = tuple(selected_range)
    return selected, message, view


def _render_price_chart(frame: pd.DataFrame, ticker: str, revision: str, market: markets.Market, row: dict):
    """Price/volume chart panel placed directly under the price header (TradingView-style)."""
    with st.container(border=True, key="chart-panel"):
        selected, selection_message, view = _period_controls(frame, ticker, revision)
        if selection_message:
            st.info(selection_message)
        else:
            selected_first, selected_last = selected["Date"].min().date(), selected["Date"].max().date()
            st.caption(f"{selected_first.isoformat()} – {selected_last.isoformat()} · {len(selected):,} daily "
                       f"sessions · Adjusted prices in {market.currency}")
            st.plotly_chart(
                market_figure(selected, ticker, view), width="stretch", theme=None, key=f"market_{ticker}",
                alt=f"{row['symbol']} adjusted daily price and aligned reported-volume charts for the selected period.",
                config={"displaylogo": False, "displayModeBar": True, "scrollZoom": True,
                        "responsive": True, "modeBarButtonsToRemove": ["toImage", "select2d", "lasso2d"]},
            )
            st.caption(
                f"Adjusted OHLC in {market.currency} · Green: close ≥ open; red: close < open. Exact values are "
                "in History. Price and volume share dates and zoom."
                if view == "Candlestick" else
                "Adjusted closing price above; reported share volume below. Drag to zoom and double-click (double-tap on a phone) "
                "to reset. On a computer, choose Pan in the chart toolbar to move the view."
            )
    return selected, selection_message, view


def _render_history(selected: pd.DataFrame, selection_message: str | None,
                    market: markets.Market = markets.US) -> None:
    st.subheader("Historical data")
    if selection_message:
        st.info(selection_message)
        return
    st.caption(
        f"Same period as Overview · {len(selected):,} daily rows selected. Previewing the newest 100 rows. "
        f"Prices are adjusted {market.currency}; volume is provider-reported shares."
    )
    with st.container(key="history-preview"):
        st.dataframe(
            selected.tail(100).sort_values("Date", ascending=False), hide_index=True,
            width="stretch", height=430, key="ohlcv_preview",
            alt="Cleaned historical OHLCV rows for the selected stock and chart period.",
            column_config={
                "Date": st.column_config.DateColumn("Trading date", format="YYYY-MM-DD"),
                "Ticker": st.column_config.TextColumn("Ticker"),
                **{name: st.column_config.NumberColumn(f"{name} ({market.currency}, adjusted)", format="%.4f")
                   for name in ("Open", "High", "Low", "Close")},
                "Volume": st.column_config.NumberColumn("Volume (shares)", format="localized"),
            },
        )
    st.caption("Formatting affects the display only. Original saved precision is preserved.")


def _render_about() -> None:
    st.subheader("About StockInsight")
    st.markdown("**StockInsight** · *Intelligent Stock Monitoring & Decision Support*")
    st.write(
        "A stock market decision-support system combining historical and intraday monitoring, "
        "machine-learning predictions, and explainable AI."
    )
    st.markdown(f"Final-year project: **{PROJECT_TITLE}**")
    st.write(
        "StockInsight provides validated daily monitoring for every listed US stock and every Bursa Malaysia stock, adjusted "
        "price and volume charts, "
        "technical indicators, next-session direction forecasts with SHAP explanations, separate intraday bars, "
        "data-quality reports, a recorded signal history with outcomes, a personal watchlist and a grounded AI "
        "assistant."
    )
    st.write(
        "The model was trained and evaluated (locked final test, Macro F1 0.499) on five research stocks: "
        "AAPL, MSFT, AMZN, GOOGL and NVDA. For every other listed US stock the same model is applied; a separate "
        "test on 50 other stocks in 2026 found 52.1% correct versus 47.8% for a simple baseline. Research "
        "snapshots cover 2016–2025 and remain frozen when monitoring data refreshes."
    )
    st.write(bursa_about_text())
    st.info(
        "Forecasts are estimates and are decision-support information only, not advice, and cannot guarantee market outcomes."
    )
    st.markdown(
        "**Data and privacy.** Prices come from Yahoo Finance through yfinance, which is intended for personal use, "
        "so this copy is private and does not redistribute data. The dashboard has no accounts and stores no "
        "personal information. Questions typed into the assistant are sent to Google's Gemini free tier, which may "
        "use them to improve its products, so do not type personal information. Full statement: "
        "docs/data-use-and-privacy.md."
    )
    st.caption("Stages 9–11 · All US and Bursa Malaysia stocks, applied-model forecasts, watchlist and assistant · "
               "Yahoo Finance via yfinance")


def _first_view_download(ticker: str) -> bool:
    """Download a listed stock that has never been opened. Returns True when data is ready."""
    symbol = universe.display_symbol(ticker)
    session = st.session_state.setdefault("on_demand_downloads", on_demand.SessionDownloads())
    try:
        with st.spinner(f"Downloading {symbol} daily history for the first time (usually 5–15 seconds)…"):
            result = on_demand.first_download(ticker, session)
    except on_demand.OnDemandError as error:
        st.warning(error.message)
        return False
    except Exception as error:  # noqa: BLE001 - a download problem must not break the page
        st.error(f"{symbol} could not be downloaded right now ({type(error).__name__}). Please try again later.")
        return False
    if result.get("status") in {"updated", "unchanged"}:
        load_saved_monitoring.clear()
        st.toast(f"{symbol} history downloaded and saved.")
        return True
    if result.get("status") == "cooldown":
        st.info(f"A recent download attempt for {symbol} did not succeed. {result['message']}")
    elif result.get("status") == "busy":
        st.info(f"Another download is in progress. Please try {symbol} again in a few seconds.")
    else:
        st.error(
            f"{symbol} could not be downloaded. This can happen for very new, suspended or thinly traded "
            f"listings, or when the data provider is unavailable. Details: {result.get('message', 'unknown error')}"
        )
    st.button("Try again", key=f"retry_download_{ticker}", icon=":material/refresh:")
    return False


def _render_at_a_glance(frame: pd.DataFrame, ticker: str, revision: str, metadata: dict) -> None:
    """One line under the price with the two answers most people came for. Never blocks the page."""
    from src import forecast_summary, risk
    from src.dashboard_prediction import _correct_out_of_100, direction_note
    from src.dashboard_watchlist import DIRECTION_WORDS
    items = []
    try:
        outlook = risk.risk_outlook(frame)
        items.append(("RISK · NEXT 20 DAYS", f"{outlook['level']}", f"moves about {outlook['expected_daily_move_pct']:.1f}% a day"))
    except Exception:  # noqa: BLE001 - the full panel below explains why it is unavailable
        pass
    try:
        summary = forecast_summary.direction_summary(frame, ticker, revision, metadata.get("quality_report"))
        if summary.get("status") != "unavailable":
            correct = _correct_out_of_100(ticker, universe.is_evaluated(ticker))
            items.append(("DIRECTION · NEXT TRADING DAY",
                          DIRECTION_WORDS.get(summary["direction"], summary["direction"]),
                          direction_note(correct)))
    except Exception:  # noqa: BLE001
        pass
    if items:
        from html import escape
        cells = "".join(f'<div class="md-glance-item"><span>{escape(k)}</span><b>{escape(v)}</b>{f'<em>{escape(n)}</em>' if n else ''}</div>'
                        for k, v, n in items)
        st.html(f'<div class="md-glance" role="group" aria-label="At a glance">{cells}</div>')


def render_monitoring(ticker: str) -> None:
    """Render one stock, then the floating assistant (available even on early exits)."""
    context = {"frame": pd.DataFrame(), "metadata": {}, "revision": "missing"}
    _render_monitoring_body(ticker, context)
    render_assistant_widget(ticker, context["frame"], context["metadata"], context["revision"])


def _render_monitoring_body(ticker: str, context: dict) -> None:
    """Read saved daily data; intraday requests live only in the active fragment."""
    market = markets.market_for(ticker)
    row = universe.lookup(ticker) or {"symbol": ticker, "name": ticker, "exchange": market.exchange_label}
    header, actions = st.columns([5, 2], vertical_alignment="center", gap="medium", wrap=True)
    with header:
        code = f" · {row['code']}" if market is markets.MY and row.get("code") else ""
        st.html(identity_html(
            str(row["name"]), f"{row['symbol']}{code} · {row['exchange']}",
            f"STOCKINSIGHT / {market.label.upper()} · {row['exchange'].upper()}", str(row["symbol"]),
            company_profile.logo_url(company_profile.profile(ticker), ticker),
        ))
        if universe.is_evaluated(ticker):
            status_row("⭐ Evaluated · next-session forecast", "Included in the locked final test", "fresh")
        else:
            status_row("Applied model · next-session forecast", applied_model_note(ticker), "neutral")
        # Phones start with the sidebar closed, so say where the stock picker is (hidden on wider screens).
        st.html('<p class="md-phone-hint">To choose another stock, tap <b>»</b> at the top left.</p>')
    with actions:
        refresh_clicked = st.button(
            "Refresh market data", key=f"refresh_{ticker}", type="primary", width="stretch",
            help=f"Request this stock's full daily history. A {REFRESH_COOLDOWN_SECONDS // 60}-minute cooldown applies.",
        )
        watchlist_toggle(ticker)
    if ticker not in DASHBOARD_STOCKS:
        if not on_demand.has_data(ticker) and not _first_view_download(ticker):
            return
        on_demand.touch(ticker)
    try:
        before_revision = _revision(ticker)
    except (OSError, ValueError) as error:
        before_revision = "unreadable"
        st.warning(f"The saved monitoring pointer could not be read: {error}")
    first_view_key = f"_first_view_tried_{ticker}"
    if (ticker in DASHBOARD_STOCKS and before_revision == "missing" and not refresh_clicked
            and not st.session_state.get(first_view_key)):
        # A fresh install or hosted copy has no saved data even for the configured stocks (Stage 11):
        # download them on first view too, once per visit; Refresh market data remains available.
        st.session_state[first_view_key] = True
        _first_view_download(ticker)
    if refresh_clicked:
        with st.spinner(f"Refreshing {row['symbol']}: downloading and validating daily history..."):
            try:
                result = collection.refresh_monitoring(ticker)
            except Exception as error:
                result = {"status": "failed", "message": f"Any previous valid monitoring data was kept. Details: {error}"}
        if markets.is_bursa(ticker):     # show 'MAYBANK', not the internal ticker 'MY.1155'
            result = {**result, "message": str(result.get("message", "")).replace(ticker, row["symbol"])}
        _show_refresh_result(result)
        if result.get("status") in {"updated", "unchanged"}:
            load_saved_monitoring.clear(ticker, before_revision)
    try:
        revision = _revision(ticker)
        frame, metadata = load_saved_monitoring(ticker, revision)
        context.update(frame=frame, metadata=metadata, revision=revision)
    except FileNotFoundError:
        st.warning(f"No saved monitoring dataset is available for {ticker} yet.")
        render_prediction(pd.DataFrame(), ticker, before_revision, {},
                          unavailable_reason="Valid monitoring history has not been collected yet.")
        st.write("Use Refresh market data to collect this stock. Research or another stock is never substituted.")
        with st.expander("About this project"):
            _render_about()
        return
    except (OSError, ValueError, KeyError, TypeError) as error:
        st.error(f"The saved monitoring dataset for {ticker} could not be used: {error}")
        render_prediction(pd.DataFrame(), ticker, before_revision, {},
                          unavailable_reason=f"The active monitoring input could not be validated: {error}")
        st.caption("No other stock or research dataset has been substituted. Inspect the reports or try a refresh.")
        return
    first, last = default_date_range(frame, full_history=True)
    try:
        expected = markets.latest_completed_session(market)
        expected_text = expected.isoformat()
    except Exception as error:
        expected, expected_text = None, "Unavailable"
        st.warning(
            "The exchange-calendar check failed, so current freshness cannot be verified. "
            f"Saved history is displayed. Details: {error}"
        )
    state = "fresh" if expected is not None and last == expected else "stale" if expected is not None else "neutral"
    label = ("Up to date" if state == "fresh" else "Older data · press Refresh market data" if state == "stale"
             else "Saved daily data · freshness not checked")
    status_row(label, f"Prices up to {last:%a %d %b %Y} · {market.currency}", state)
    retrieval_text = (f"Last successful retrieval: {retrieval_time_utc(metadata.get('retrieved_at_utc'))}  ·  "
                      f"Latest expected completed session: {expected_text}")
    if expected is not None and last < expected:
        st.warning(
            f"These prices end on {last:%a %d %b}, but the market has closed since then (latest close "
            f"{expected:%a %d %b}). Press **Refresh market data** to fetch the newer prices."
        )
    elif expected is not None and last > expected:
        st.error("Saved data extends beyond the latest completed session. Charts and summary are withheld; inspect the reports.")
        render_prediction(frame, ticker, revision, metadata,
                          unavailable_reason="The latest saved input session has not completed.")
        return
    quality = metadata.get("quality_report", {})
    if isinstance(quality, dict) and quality.get("status") == "failed":
        st.error("The saved quality report contains a blocking failure. Charts are withheld; inspect the reports.")
        render_prediction(frame, ticker, revision, metadata,
                          unavailable_reason="The active monitoring data has a blocking quality failure.")
        return
    if isinstance(quality, dict) and quality.get("missing_expected_sessions"):
        st.warning(
            f"{len(quality['missing_expected_sessions']):,} expected trading session(s) are missing. "
            "See Data quality; daily change is unavailable if the previous session is missing."
        )
    elif metadata.get("warnings") or (isinstance(quality, dict) and quality.get("warnings")):
        st.caption("Data-quality review flags are recorded. See the Data quality tab.")
    try:
        summary_parts = _summary_parts(frame, market)
        st.html(summary_parts["hero"])
        _render_at_a_glance(frame, ticker, revision, metadata)
    except ValueError as error:
        st.error(f"The latest stored session could not be used: {error}")
        render_prediction(frame, ticker, revision, metadata,
                          unavailable_reason=f"The latest stored observation is invalid: {error}")
        return
    selected, selection_message, view = _render_price_chart(frame, ticker, revision, market, row)
    st.html(summary_parts["tiles"])
    if summary_parts["reason"]:
        st.caption(f"Session change unavailable: {summary_parts['reason']}")
    render_key_facts(frame, ticker, str(row["symbol"]), market.currency, last.isoformat(), market.money)
    # Keep the forecast outside every tab: it belongs immediately after the
    # historical summary and must remain visible when another view is selected.
    render_risk_outlook(frame, ticker)
    render_prediction(frame, ticker, revision, metadata)
    render_notes_panel(ticker)
    overview, what_if, intraday_view, technical, signal_history, history, details, about = st.tabs(
        ["Overview", "What if", "Intraday", "Technical indicators", "Signal history", "History", "Data quality", "About"],
        key="market_tabs", on_change="rerun",
    )
    with overview:
        render_pain_test(frame, market)
        render_company_overview(ticker)
        render_financials(ticker)
        st.caption(f"Saved coverage: {first.isoformat()} – {last.isoformat()} · {len(frame):,} daily rows · No automatic polling or intraday quotes")
    if what_if.open:
        with what_if:
            render_whatif(frame, ticker, str(row["name"]), market)
    if intraday_view.open:
        with intraday_view:
            render_intraday(ticker, row["name"])
    if technical.open:
        with technical:
            render_indicators(frame, selected, ticker, revision)
    if signal_history.open:
        with signal_history:
            if require_member("Signal history"):
                render_signal_history(ticker, frame, revision)
    with history:
        _render_history(selected, selection_message, market)
    with details:
        st.subheader("Data quality")
        st.caption(retrieval_text)
        _render_quality(metadata)
        with st.expander("Source and retrieval metadata"):
            st.json({key: value for key, value in metadata.items() if key != "quality_report"})
        st.caption("Refresh uses full adjusted history, validation, an update lock, and a five-minute cooldown. Previous valid data and frozen research snapshots are protected.")
    with about:
        _render_about()


MARKETS = {"US": "United States · USD", "MY": "Malaysia (Bursa) · MYR"}
EXCHANGE_FILTERS = ("All US exchanges", *universe.EXCHANGES)
BURSA_FILTERS = universe.BURSA_FILTERS


def _clock(stamp: pd.Timestamp) -> str:
    """'4:00 pm' (portable: Windows strftime has no %-I)."""
    return markets.clock(stamp)


def market_status(now: datetime | None = None, market: markets.Market = markets.US) -> str:
    """'Open · closes 4:00 pm New York time' style status (lunch break included for Bursa)."""
    return markets.market_status(market, now)


def applied_model_note(ticker: str) -> str:
    """Header note for applied-model stocks: the evidence for this stock's own market."""
    if markets.is_bursa(ticker):
        from config.bursa_evaluation import direction_evidence
        evidence = direction_evidence(universe.bursa_rank(ticker))
        if evidence is None:
            return "Model trained on 5 US stocks; not yet tested on Bursa Malaysia stocks"
        return (f"Model trained on 5 US stocks; tested on {evidence['stocks']} {evidence['group_label']} "
                f"({evidence['accuracy'] * 100:.1f}% correct, baseline {evidence['baseline'] * 100:.1f}%)")
    return "Model trained on 5 stocks; tested on 50 other US stocks (52.1% correct, baseline 47.8%)"


def bursa_about_text() -> str:
    return (
        "Bursa Malaysia stocks use the same validated pipeline with Bursa's own trading calendar (holidays "
        "and a 12:30–2:30 pm lunch break), Malaysia time and prices in ringgit (RM). The direction model and "
        "risk outlook were built on US stocks and are applied unchanged; a separate test on Bursa stocks "
        "measures how well they work there, and each stock page shows that result."
    )


def _remember_market_choice() -> None:
    """Switching market restores the stock last viewed in that market."""
    chosen = st.session_state.get("market", "US")
    current = st.session_state.get("selected_stock")
    if current:
        st.session_state[f"_last_stock_{'MY' if markets.is_bursa(current) else 'US'}"] = current
    st.session_state["selected_stock"] = st.session_state.get(f"_last_stock_{chosen}")


def _stock_selector() -> str:
    """Market → filter → one combined 'search or choose' box over every stock in that market."""
    market_code = st.selectbox(
        "Market", list(MARKETS), format_func=MARKETS.get, key="market", on_change=_remember_market_choice,
        help="United States: every listed US stock. Malaysia: every stock on Bursa Malaysia.")
    market = markets.MARKETS[market_code]
    st.caption(f"{market.exchange_label} · {market_status(market=market)}")
    if market is markets.MY:
        choice = st.selectbox("Show", BURSA_FILTERS, key="bursa_filter",
                              help="Top 100: the largest Bursa companies by market value. All: every Bursa stock.")
    else:
        exchange = st.selectbox("Exchange", EXCHANGE_FILTERS, key="exchange_filter")
        choice = None if exchange == EXCHANGE_FILTERS[0] else exchange
    try:
        options = universe.stock_options(choice)
    except universe.UniverseError:
        options = [] if market is markets.MY else list(DASHBOARD_STOCKS)
    if not options:
        options = list(DASHBOARD_STOCKS)
    if st.session_state.get("selected_stock") not in options:
        st.session_state["selected_stock"] = options[0]
    example = "MAYBANK, 1155 or Malayan Banking" if market is markets.MY else "TSLA or Tesla"
    ticker = st.selectbox(
        "Stock", options, key="selected_stock", format_func=universe.option_label,
        placeholder="Search or choose a stock…",
        help=f"Type a symbol, code or company name (for example {example}), or scroll the list. ⭐ marks the five "
             "evaluated US stocks from the locked final test; every other stock uses the applied model.",
    )
    try:
        if market is markets.MY:
            _, info = universe.bursa_directory()
            source = "Bursa list"
        else:
            _, info = universe.directory()
            source = "US directory"
        st.caption(f"{len(options):,} stocks to choose from",
                   help=f"Stock list: {source}, {info.get('copy', 'saved copy')} "
                        f"({str(info.get('fetched_at_utc', ''))[:10] or 'snapshot'}).")
    except universe.UniverseError:
        st.caption("Stock directory unavailable; showing configured stocks only.")
    return ticker


HOME_STOCKS = (*RESEARCH_STOCKS, "MY.1155")          # the five evaluated stocks and Maybank


@st.cache_resource(ttl=1800, show_spinner=False)
def _start_warm_up():
    """Once per server process (and again after 30 minutes if stocks are still missing)."""
    return on_demand.start_warm_up(HOME_STOCKS)


@st.fragment(run_every=3)
def _warm_up_waiting() -> None:
    thread = _start_warm_up()
    if thread is not None and thread.is_alive():
        st.caption("Loading today's market data for the first time. This takes a few seconds.")
    else:
        st.rerun()                                          # data is ready: redraw the whole page


def _warm_up_notice() -> None:
    thread = _start_warm_up()
    if thread is not None and thread.is_alive():
        _warm_up_waiting()


def _home_tiles() -> list[dict]:
    """Market strip for the home page, from saved data only (stocks with no saved data are skipped)."""
    tiles = []
    for ticker in HOME_STOCKS:
        try:
            if not on_demand.has_data(ticker):
                continue
            frame, _ = load_saved_monitoring(ticker, _revision(ticker))
            summary = latest_session_summary(frame)
            market = markets.market_for(ticker)
            row = universe.lookup(ticker) or {}
            pct = summary.get("change_pct")
            closes = frame["Close"].tail(40).tolist()
            tiles.append({
                "ticker": ticker, "label": str(row.get("code") or ticker) if markets.is_bursa(ticker) else ticker,
                "name": str(row.get("name") or ticker),
                "price": market.money(summary["latest_close"]),
                "change_pct": None if pct is None else float(pct),
                "as_of": summary["latest_date"].strftime("%d %b %Y"),
                "spark": sparkline_uri(closes, up=(closes[-1] >= closes[0]) if closes else True),
            })
        except Exception:  # noqa: BLE001 - one bad file must not hide the home page
            continue
    return tiles


def main() -> None:
    st.set_page_config(page_title="StockInsight — Stock Market Dashboard", page_icon="📈",
                       layout="wide", initial_sidebar_state="auto")
    apply_dashboard_style()
    if not st.session_state.get("_cleanup_checked"):
        st.session_state["_cleanup_checked"] = True
        on_demand.cleanup_if_due()
    _start_warm_up()
    prepare_account()
    page = requested_page()
    if page is not None:
        if is_member():
            st.query_params.pop("page", None)          # already signed in: go straight to the dashboard
        else:
            render_auth_page(page)
            return
    if show_home(is_member()):
        render_top_bar("Home")
        show_pending_notice()
        _warm_up_notice()
        render_home(_home_tiles(), choose_stock)
        return
    views = ("Stock", "Watchlist", *(("My desk",) if accounts.is_enabled() else ()))
    view = st.session_state.get("main_view")                # set by the top bar (Stock / Watchlist / My desk)
    if view not in views:
        view = st.session_state["main_view"] = "Stock"
    with st.sidebar:
        ticker = _stock_selector()
        st.divider()
        st.markdown("**How prices update**")
        st.caption("Prices come from Yahoo Finance, adjusted for splits and dividends, in each stock's own currency. "
                   "A stock is downloaded the first time you open it; press **Refresh market data** for newer "
                   "prices. Forecasts use only days the market has finished trading.")
        with st.expander("Research scope"):
            st.write(", ".join(RESEARCH_STOCKS))
            st.caption("These five US stocks were used to train and test the model (locked final test). Every "
                       "other stock, including Bursa Malaysia stocks, receives applied-model forecasts, tested "
                       "separately on other US and Bursa stocks.")
    st.html(dashboard_backdrop_styles())
    render_top_bar(view)
    show_pending_notice()
    if view in ("Watchlist", "My desk"):
        _warm_up_notice()
        render_my_desk() if view == "My desk" else render_watchlist_overview()
        frame, metadata, revision = pd.DataFrame(), {}, "missing"
        if on_demand.has_data(ticker):
            try:
                revision = _revision(ticker)
                frame, metadata = load_saved_monitoring(ticker, revision)
            except Exception:  # noqa: BLE001 - the assistant then reports the data as unavailable
                frame, metadata, revision = pd.DataFrame(), {}, "missing"
        render_assistant_widget(ticker, frame, metadata, revision)
    else:
        render_monitoring(ticker)
