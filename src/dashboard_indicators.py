"""Monitoring-only technical views; no labels, models, or research outputs.

Indicators use the complete stored history before selecting the chart period.
API references: https://plotly.com/python/subplots/ and
https://plotly.com/python/horizontal-vertical-shapes/ (Plotly 7.1).
"""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from config.features import FEATURE_COLUMNS, FEATURE_VERSION, MIN_HISTORY_SESSIONS
from src import markets
from src.dashboard_charts import _lock_axis, _name, _style_figure
from src.dashboard_gauges import technical_gauge, technical_summary
from src.dashboard_theme import PALETTE
from src.market_data import compute_features


@st.cache_data(ttl=300, max_entries=24, show_spinner=False)
def cached_monitoring_features(
    full_frame: pd.DataFrame, ticker: str, revision: str, feature_version: str = FEATURE_VERSION,
) -> pd.DataFrame:
    """Cache by actual input, ticker, atomic monitoring revision, and formula version.

    Neither revision nor feature_version is an ignored cache parameter. A refresh
    changes the pointer revision, so an earlier generation's indicators cannot be
    shown against the new data. No downloads or on-disk writes occur here.
    """
    if full_frame.empty:
        raise ValueError("No saved monitoring history is available for indicators.")
    if "Ticker" not in full_frame or not full_frame["Ticker"].eq(ticker).all():
        raise ValueError("Indicator history does not belong to the selected stock.")
    return compute_features(full_frame, ticker)


def select_indicator_period(
    full_features: pd.DataFrame, selected_frame: pd.DataFrame, ticker: str,
) -> pd.DataFrame:
    """Select the same saved observations as Overview without restarting state."""
    for frame in (full_features, selected_frame):
        if not {"Date", "Ticker"}.issubset(frame.columns):
            raise ValueError("Indicator data lacks trading dates or tickers.")
        if not frame["Ticker"].eq(ticker).all():
            raise ValueError("Indicator data does not belong to the selected stock.")
    wanted = pd.to_datetime(selected_frame["Date"], errors="raise").dt.normalize()
    available = pd.to_datetime(full_features["Date"], errors="raise").dt.normalize()
    if wanted.isna().any() or not wanted.isin(available).all():
        raise ValueError("The selected dates do not match the active monitoring history.")
    return full_features.loc[available.isin(wanted)].sort_values("Date").copy()


def indicator_figure(
    frame: pd.DataFrame, ticker: str, *, show_sma5: bool = True, show_sma20: bool = True,
) -> go.Figure:
    """Adjusted close and supporting SMAs, RSI, and MACD on shared date axes."""
    required = {"Date", "Ticker", "Close", "SMA5", "SMA20", "rsi14", "macd"}
    if frame.empty or not required.issubset(frame.columns):
        raise ValueError("No calculated indicator observations are available for this period.")
    if not frame["Ticker"].eq(ticker).all():
        raise ValueError("The indicator chart does not belong to the selected stock.")
    history = frame.sort_values("Date").copy()
    market = markets.market_for(ticker)
    figure = make_subplots(
        rows=3, cols=1, shared_xaxes=True, vertical_spacing=0.07,
        row_heights=[0.55, 0.24, 0.21],
    )

    def add_line(column: str, title: str, color: str, row: int, unit: str) -> None:
        figure.add_trace(go.Scatter(
            x=history["Date"], y=history[column], mode="lines", name=title,
            line=dict(color=color, width=2 if column == "Close" else 1.5),
            connectgaps=False,
            hovertemplate=(
                f"<b>{escape(_name(ticker))}</b> · %{{x|%Y-%m-%d}}"
                f"<br>{escape(title)}: %{{y:,.4f}} {unit}<extra></extra>"
            ),
        ), row=row, col=1)

    add_line("Close", "Adjusted close", PALETTE["accent"], 1, market.currency)
    if show_sma5:
        add_line("SMA5", "SMA5", "#b7791f", 1, market.currency)
    if show_sma20:
        add_line("SMA20", "SMA20", "#0f766e", 1, market.currency)
    add_line("rsi14", "RSI-14", "#0f766e", 2, "points")
    add_line("macd", "MACD (EMA12 − EMA26)", PALETTE["accent"], 3, market.currency)
    for reference in (30, 70):
        figure.add_hline(
            y=reference, row=2, col=1, line_dash="dot", line_width=1,
            line_color=PALETTE["muted"], annotation_text=f"{reference} reference",
            annotation_font=dict(color=PALETTE["muted"], size=10),
        )
    figure.add_hline(y=0, row=3, col=1, line_width=1, line_color=PALETTE["muted"])
    _style_figure(figure, history, ticker, height=740)
    figure.update_layout(
        title=dict(text=f"{escape(_name(ticker))} · Technical indicators", font=dict(size=14)),
        showlegend=True,
        legend=dict(orientation="h", y=-0.11, x=0, font=dict(size=11)),
        margin=dict(l=12, r=20, t=48, b=100),
    )
    figure.update_yaxes(title_text=f"Adjusted {market.currency}", tickprefix=market.currency_symbol,
                        tickformat=",.2f", row=1, col=1)
    figure.update_yaxes(title_text="RSI-14", range=[0, 100], minallowed=0, maxallowed=100,
                        tickvals=[0, 30, 50, 70, 100], row=2, col=1)
    figure.update_yaxes(title_text=f"MACD ({market.currency})", tickformat=",.2f", nticks=4, row=3, col=1)
    # Each panel stops zooming out at the view that fits its own data.
    price_columns = ["Close"] + (["SMA5"] if show_sma5 else []) + (["SMA20"] if show_sma20 else [])
    for columns, row in ((price_columns, 1), (["macd"], 3)):
        values = history[columns].stack().dropna()
        if not values.empty:
            _lock_axis(figure, float(values.min()), float(values.max()), row=row, col=1)
    figure.update_xaxes(title_text="Exchange trading date", row=3, col=1)
    return figure


def feature_preview(frame: pd.DataFrame) -> pd.DataFrame:
    """A display-only copy; raw ratios and saved precision remain untouched."""
    currency = markets.market_for(str(frame["Ticker"].iloc[0]) if len(frame) else "").currency
    names = {
        "return_1d": "One-day return (%)", "price_range": "Price range (%)",
        "volume_change": "Volume change (%)", "sma5_distance": "SMA5 distance (%)",
        "sma20_distance": "SMA20 distance (%)", "momentum_5d": "Five-day momentum (%)",
        "volatility_10d": "Ten-day volatility (%)", "rsi14": "RSI-14 (points)",
        "macd": f"MACD ({currency})", "bb_position": "Bollinger position (ratio)",
    }
    preview = frame.loc[:, ["Date", "Ticker", *FEATURE_COLUMNS]].tail(20).iloc[::-1].copy()
    preview["Date"] = pd.to_datetime(preview["Date"]).dt.strftime("%Y-%m-%d")
    for column in FEATURE_COLUMNS:
        values = preview[column]
        if column not in {"rsi14", "macd", "bb_position"}:
            values = values * 100
        preview[column] = values.map(lambda value: "Unavailable" if pd.isna(value) else f"{value:,.4f}")
    return preview.rename(columns={"Date": "Trading date", **names})


def _render_technical_summary(calculated: pd.DataFrame) -> None:
    """Gauge and reading list for the latest saved session (independent of the chart period)."""
    summary = technical_summary(calculated)
    if summary is None:
        return
    with st.container(border=True, key="technical-summary-panel"):
        st.subheader("Indicator summary", anchor=False,
                     help="A plain tally of five indicator readings on the latest saved session. It describes "
                          "where the indicators sit now; it is not a model prediction and not a recommendation.")
        gauge_column, list_column = st.columns([1, 1.4], gap="large", vertical_alignment="center", wrap=True)
        with gauge_column:
            st.html(technical_gauge(summary))
        with list_column:
            rows = "".join(
                f'<div class="md-reading"><span>{escape(item["name"])}<small>{escape(item["detail"])}</small></span>'
                f'<b class="{item["state"]}">{escape(item["state"])}</b></div>'
                for item in summary["readings"]
            )
            st.html(f'<div>{rows}</div>')
        st.caption(
            f"Latest saved session {summary['as_of']} · Each reading counts as bullish, bearish or neutral and the "
            "gauge shows their balance. This is separate from the Next Trading Day Direction model above, so the two "
            "can disagree. Historical indicators only, not a forecast or a Buy/Sell instruction."
        )


def render_indicators(
    full_frame: pd.DataFrame, selected_frame: pd.DataFrame, ticker: str, revision: str,
) -> None:
    """Render only the active technical tab; model eligibility is not a signal."""
    st.subheader("Technical indicators")
    st.caption(
        "Monitoring data only · Uses the same period as Overview. Change Chart period there; "
        "indicators always use the full stored past history before the visible dates are selected."
    )
    if selected_frame.empty:
        st.info("Choose a complete date range containing saved trading sessions in Overview.")
        return
    try:
        calculated = cached_monitoring_features(full_frame, ticker, revision, FEATURE_VERSION)
        selected = select_indicator_period(calculated, selected_frame, ticker)
    except (ValueError, KeyError, TypeError, OSError, RuntimeError) as error:
        st.error(f"Technical indicators could not be calculated safely: {error}")
        return
    if selected.empty:
        st.info("No calculated indicator observations fall within this date range.")
        return
    _render_technical_summary(calculated)
    first, last = selected["Date"].min(), selected["Date"].max()
    st.caption(f"{pd.Timestamp(first):%Y-%m-%d} – {pd.Timestamp(last):%Y-%m-%d} · {len(selected):,} completed daily sessions")
    controls = st.columns(2, gap="small", wrap=True)
    with controls[0]:
        show_sma5 = st.checkbox("Show SMA5", value=True, key=f"indicator_sma5_{ticker}",
                                help="Average adjusted close over five consecutive completed sessions.")
    with controls[1]:
        show_sma20 = st.checkbox("Show SMA20", value=True, key=f"indicator_sma20_{ticker}",
                                 help="Average adjusted close over twenty consecutive completed sessions.")
    if not selected[["rsi14", "macd"]].notna().any().any():
        st.info("There is not enough consecutive valid history in this period for RSI-14 or MACD. Unavailable values are left blank.")
    elif selected[["rsi14", "macd", "SMA20"]].isna().any().any():
        st.info("Some indicator values are unavailable during initial warm-up or after a missing session. Lines start when sufficient valid history is available.")
    if not bool(selected["FeatureEligible"].all()):
        st.caption(
            f"Research preparation requires all ten defined features and at least {MIN_HISTORY_SESSIONS} "
            "consecutive valid sessions. Earlier available indicator calculations are shown for inspection only."
        )
    if bool(calculated["GapBefore"].any()):
        st.caption("A missing expected session restarts indicator history. No stock prices are filled or invented.")
    with st.container(border=True, key="technical-chart-panel"):
        st.plotly_chart(
            indicator_figure(selected, ticker, show_sma5=show_sma5, show_sma20=show_sma20),
            width="stretch", theme=None, key=f"indicators_{ticker}",
            alt=f"{ticker} adjusted close with optional moving averages, RSI-14, and MACD for the selected dates.",
            config={"displaylogo": False, "displayModeBar": True, "scrollZoom": True,
                    "responsive": True, "modeBarButtonsToRemove": ["toImage", "select2d", "lasso2d"]},
        )
    st.caption(
        "SMA lines smooth recent adjusted closing prices. RSI-14 summarises recent gains and losses; "
        "30 and 70 are descriptive reference levels. MACD is EMA12 minus EMA26; zero means the averages "
        "are equal. These are historical indicators, not model predictions or Buy/Sell instructions."
    )
    with st.expander("Inspect the ten feature values"):
        st.caption(
            "Newest 20 sessions in the selected period. Percentages are display conversions of stored "
            "decimal ratios; Bollinger position is not clipped to 0–1. SMA overlays are supporting calculations, "
            "not additional model inputs. Unavailable values are never replaced with zero."
        )
        if st.checkbox("Show feature-value table", key=f"indicator_table_{ticker}"):
            st.table(feature_preview(selected))
    st.caption(f"Feature definitions: {FEATURE_VERSION} · Monitoring version: {revision}")
