"""Saved-data dashboard; ordinary page interactions never download market data.

Immutable monitoring generations are cached by their atomic pointer revision.
Synthetic frames are used only in tests, never as a runtime fallback.
"""

from datetime import date, datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
import streamlit as st

from config.datasets import REFRESH_COOLDOWN_SECONDS
from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS
from src import collection, market_calendar, storage
from src.dashboard_charts import market_figure, price_figure, volume_figure
from src.dashboard_indicators import render_indicators
from src.dashboard_intraday import render_intraday
from src.dashboard_assistant import render_assistant_widget
from src.dashboard_history import render_signal_history
from src.dashboard_prediction import render_prediction
from src.dashboard_metrics import PERIODS, latest_session_summary, quick_date_range
from src.dashboard_theme import apply_dashboard_style, brand, status_row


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
        result["Date"] = result["Date"].dt.tz_convert("America/New_York").dt.tz_localize(None)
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


def _render_summary(frame: pd.DataFrame) -> None:
    summary = latest_session_summary(frame)
    cards = st.columns(4, gap="small", wrap=True)
    with cards[0]:
        st.metric("Adjusted close (USD)", f"${summary['latest_close']:,.2f}", border=True, height=126)
    with cards[1]:
        change, percent = summary["change_usd"], summary["change_pct"]
        if change is None or percent is None:
            st.metric("Session change", "Unavailable", border=True, height=126,
                      help=summary["change_reason"])
        else:
            signed_amount = f"{'+' if change > 0 else '-' if change < 0 else ''}${abs(change):,.2f}"
            delta = f"{percent:+.2f}%" if change != 0 else 0
            st.metric("Session change", signed_amount, delta=delta, border=True, height=126,
                      delta_description="vs previous session",
                      help=f"Compared with the consecutive Nasdaq session {summary['previous_session']}.")
    with cards[2]:
        st.metric("Reported volume", _compact_volume(summary["latest_volume"]), border=True, height=126,
                  help=f"{summary['latest_volume']:,.0f} provider-reported shares. No separate volume adjustment.")
    with cards[3]:
        st.metric("Latest trading date", summary["latest_date"].isoformat(), border=True, height=126,
                  help="New York exchange date of the latest stored completed daily session.")
    st.caption(
        "Latest stored completed session · Cards always describe the full saved history, "
        "independently of the chart period. Volume is reported in shares."
    )
    if summary["change_reason"]:
        st.caption(f"Session change unavailable: {summary['change_reason']}")


def _period_controls(frame: pd.DataFrame, ticker: str, revision: str):
    period_column, view_column = st.columns([5, 2], gap="medium", wrap=True)
    with period_column:
        preset = st.radio("Chart period", PERIODS, index=PERIODS.index("1Y"), horizontal=True,
                          key=f"period_{ticker}")
    with view_column:
        view = st.radio("Chart view", ("Line", "Candlestick"), horizontal=True, key=f"chart_view_{ticker}")
    first, last = default_date_range(frame, full_history=True)
    memory_key = f"last_valid_range_{ticker}"
    if preset == "Custom":
        initial = st.session_state.get(memory_key, quick_date_range(frame, "1Y"))
        initial = (max(first, min(last, initial[0])), max(first, min(last, initial[1])))
        selected_range = st.date_input(
            "Trading-date range", value=initial, min_value=first, max_value=last,
            key=f"custom_range_{ticker}_{revision}", format="YYYY-MM-DD",
            help="Choose both endpoints. Dates are inclusive and refer to New York trading dates.",
        )
    else:
        selected_range = quick_date_range(frame, preset)
    selected, message = filter_date_range(frame, selected_range)
    if not message:
        st.session_state[memory_key] = tuple(selected_range)
    return selected, message, view


def _render_history(selected: pd.DataFrame, selection_message: str | None) -> None:
    st.subheader("Historical data")
    if selection_message:
        st.info(selection_message)
        return
    st.caption(
        f"Same period as Overview · {len(selected):,} daily rows selected. "
        "Previewing the newest 100 rows. Prices are adjusted USD; volume is provider-reported shares."
    )
    with st.container(key="history-preview"):
        st.dataframe(
            selected.tail(100).sort_values("Date", ascending=False), hide_index=True,
            width="stretch", height=430, key="ohlcv_preview",
            alt="Cleaned historical OHLCV rows for the selected stock and chart period.",
            column_config={
                "Date": st.column_config.DateColumn("Trading date", format="YYYY-MM-DD"),
                "Ticker": st.column_config.TextColumn("Ticker"),
                **{name: st.column_config.NumberColumn(f"{name} (USD, adjusted)", format="%.4f")
                   for name in ("Open", "High", "Low", "Close")},
                "Volume": st.column_config.NumberColumn("Volume (shares)", format="localized"),
            },
        )
    st.caption("Formatting affects the display only. Original saved precision is preserved.")


def _render_about() -> None:
    st.subheader("About the project")
    st.markdown(f"**{PROJECT_TITLE}**")
    st.write(
        "A final-year project building an understandable stock-market decision-support framework. "
        "Market desk currently provides validated daily historical monitoring, adjusted price and "
        "volume charts, technical-indicator inspection, next-session direction predictions, date filtering, "
        "separate regular-session intraday bars, data-quality reports, and controlled refresh."
    )
    st.write(
        "The five research stocks stay separate from the expandable dashboard list. "
        "Research snapshots cover 2016–2025 and remain frozen when monitoring data refreshes."
    )
    st.info(
        "Stage 5 adds periodically requested intraday bars for monitoring, separate from completed daily "
        "model inputs. Decision support cannot guarantee market outcomes. SHAP, "
        "database-backed history, and AI assistance remain future work."
    )
    st.caption("Stage 5 · Daily predictions and separate intraday monitoring · Yahoo Finance via yfinance")


def render_monitoring(ticker: str) -> None:
    """Read saved daily data; intraday requests live only in the active fragment."""
    header, refresh = st.columns([5, 2], vertical_alignment="center", gap="medium", wrap=True)
    with header:
        st.caption("MARKET DESK / DAILY STOCK MONITOR")
        st.header(f"{DASHBOARD_STOCKS[ticker]} · {ticker}")
    with refresh:
        refresh_clicked = st.button(
            "Refresh market data", key=f"refresh_{ticker}", type="primary", width="stretch",
            help=f"Request this stock's full daily history. A {REFRESH_COOLDOWN_SECONDS // 60}-minute cooldown applies.",
        )
    try:
        before_revision = _revision(ticker)
    except (OSError, ValueError) as error:
        before_revision = "unreadable"
        st.warning(f"The saved monitoring pointer could not be read: {error}")
    if refresh_clicked:
        with st.spinner(f"Refreshing {ticker}: downloading and validating daily history..."):
            try:
                result = collection.refresh_monitoring(ticker)
            except Exception as error:
                result = {"status": "failed", "message": f"Any previous valid monitoring data was kept. Details: {error}"}
        _show_refresh_result(result)
        if result.get("status") in {"updated", "unchanged"}:
            load_saved_monitoring.clear(ticker, before_revision)
    try:
        revision = _revision(ticker)
        frame, metadata = load_saved_monitoring(ticker, revision)
    except FileNotFoundError:
        st.warning(f"No saved monitoring dataset is available for {ticker} yet.")
        render_prediction(pd.DataFrame(), ticker, before_revision, {},
                          unavailable_reason="Valid monitoring history has not been collected yet.")
        st.write("Use Refresh market data to collect this stock. Research or another stock is never substituted.")
        with st.expander("About this project"):
            _render_about()
        render_assistant_widget(ticker, pd.DataFrame(), {}, before_revision)
        return
    except (OSError, ValueError, KeyError, TypeError) as error:
        st.error(f"The saved monitoring dataset for {ticker} could not be used: {error}")
        render_prediction(pd.DataFrame(), ticker, before_revision, {},
                          unavailable_reason=f"The active monitoring input could not be validated: {error}")
        st.caption("No other stock or research dataset has been substituted. Inspect the reports or try a refresh.")
        render_assistant_widget(ticker, pd.DataFrame(), {}, before_revision)
        return
    first, last = default_date_range(frame, full_history=True)
    try:
        expected = market_calendar.latest_completed_session()
        expected_text = expected.isoformat()
    except Exception as error:
        expected, expected_text = None, "Unavailable"
        st.warning(
            "The exchange-calendar check failed, so current freshness cannot be verified. "
            f"Saved history is displayed. Details: {error}"
        )
    state = "fresh" if expected is not None and last == expected else "stale" if expected is not None else "neutral"
    label = "Up to date · Completed daily data" if state == "fresh" else "Saved data needs a refresh" if state == "stale" else "Saved daily data · Freshness unverified"
    status_row(label, f"NASDAQ · USD · Latest available {last.isoformat()}", state)
    st.caption(
        f"Last successful retrieval: {retrieval_time_utc(metadata.get('retrieved_at_utc'))}  ·  "
        f"Latest expected completed session: {expected_text}"
    )
    if expected is not None and last < expected:
        st.warning(
            f"Saved history ends on {last.isoformat()}, while completed sessions are expected through "
            f"{expected.isoformat()}. Refresh to check for newer provider data. Existing data is retained."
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
        _render_summary(frame)
    except ValueError as error:
        st.error(f"The latest stored session could not be used: {error}")
        render_prediction(frame, ticker, revision, metadata,
                          unavailable_reason=f"The latest stored observation is invalid: {error}")
        return
    # Keep the forecast outside every tab: it belongs immediately after the
    # historical summary and must remain visible when another view is selected.
    render_prediction(frame, ticker, revision, metadata)
    overview, intraday_view, technical, signal_history, history, details, about = st.tabs(
        ["Overview", "Intraday", "Technical indicators", "Signal history", "History", "Data quality", "About"],
        key="market_tabs", on_change="rerun",
    )
    with overview:
        with st.container(border=True, key="chart-panel"):
            selected, selection_message, view = _period_controls(frame, ticker, revision)
            if selection_message:
                st.info(selection_message)
            else:
                selected_first, selected_last = selected["Date"].min().date(), selected["Date"].max().date()
                st.caption(f"{selected_first.isoformat()} – {selected_last.isoformat()} · {len(selected):,} daily sessions · Adjusted prices in USD")
                st.plotly_chart(
                    market_figure(selected, ticker, view), width="stretch", theme=None, key=f"market_{ticker}",
                    alt=f"{ticker} adjusted daily price and aligned reported-volume charts for the selected period.",
                    config={"displaylogo": False, "displayModeBar": True, "scrollZoom": True,
                            "responsive": True, "modeBarButtonsToRemove": ["toImage", "select2d", "lasso2d"]},
                )
                st.caption(
                    "Adjusted OHLC in USD · Green: close ≥ open; red: close < open. Exact values are in History. Price and volume share dates and zoom."
                    if view == "Candlestick" else
                    "Adjusted closing price above; reported share volume below. Drag to zoom, choose Pan in the toolbar to move the view, or double-click to reset."
                )
        st.caption(f"Saved coverage: {first.isoformat()} – {last.isoformat()} · {len(frame):,} daily rows · No automatic polling or intraday quotes")
    if intraday_view.open:
        with intraday_view:
            render_intraday(ticker, DASHBOARD_STOCKS[ticker])
    if technical.open:
        with technical:
            render_indicators(frame, selected, ticker, revision)
    if signal_history.open:
        with signal_history:
            render_signal_history(ticker, frame, revision)
    with history:
        _render_history(selected, selection_message)
    with details:
        st.subheader("Data quality")
        _render_quality(metadata)
        with st.expander("Source and retrieval metadata"):
            st.json({key: value for key, value in metadata.items() if key != "quality_report"})
        st.caption("Refresh uses full adjusted history, validation, an update lock, and a five-minute cooldown. Previous valid data and frozen research snapshots are protected.")
    with about:
        _render_about()
    # Floating assistant: bottom-right launcher and right-side panel, available on every tab.
    render_assistant_widget(ticker, frame, metadata, revision)


def main() -> None:
    st.set_page_config(page_title="Market desk · Daily stock monitoring", page_icon="📈",
                       layout="wide", initial_sidebar_state="auto")
    apply_dashboard_style()
    with st.sidebar:
        brand()
        st.caption("DAILY WATCHLIST")
        ticker = st.selectbox(
            "Stock", list(DASHBOARD_STOCKS), key="selected_stock",
            format_func=lambda value: f"{value} — {DASHBOARD_STOCKS[value]}",
            help="Type within the selector to filter configured stocks. External ticker search is not enabled.",
        )
        st.caption("Yahoo Finance via yfinance · Adjusted USD prices · Provider-reported share volume")
        st.divider()
        st.markdown("**Saved daily history**")
        st.caption("Daily inputs use completed Nasdaq sessions. Intraday shows separate, periodically requested regular-session bars with unverified feed delay.")
        with st.expander("Research scope"):
            st.write(", ".join(RESEARCH_STOCKS))
            st.caption("The fixed research universe is separate from this expandable dashboard list.")
        st.caption("Open the sidebar from the top-left button whenever it is collapsed.")
    render_monitoring(ticker)
