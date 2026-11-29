"""Financials section for the Overview tab: Performance chart and Revenue-to-profit waterfall.

Reported income-statement figures from Yahoo Finance (see company_financials); descriptive
only. Missing lines are left out, never estimated.
"""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import company_financials as cf
from src import company_profile
from src.dashboard_account import require_member
from src.dashboard_theme import PALETTE

REVENUE_COLOUR = "#565b64"
NET_COLOUR = PALETTE["bar_up"]
MARGIN_COLOUR = "#b7791f"
CONFIG = {"displaylogo": False, "displayModeBar": False, "responsive": True}


def _unit(values: list[float | None]) -> tuple[float, str]:
    top = max((abs(v) for v in values if v is not None), default=0.0)
    if top >= 1e12:
        return 1e12, "T"
    if top >= 1e9:
        return 1e9, "B"
    return 1e6, "M"


def _label(period: dict, basis: str) -> str:
    stamp = pd.Timestamp(period["date"])
    return f"{stamp.year}" if basis == "annual" else f"{stamp:%b %Y}"


def _wrap(label: str, width: int = 11) -> str:
    """Break a label onto lines of about `width` characters (plotly uses <br>)."""
    lines, current = [], ""
    for word in label.split():
        if current and len(current) + 1 + len(word) > width:
            lines.append(current)
            current = word
        else:
            current = f"{current} {word}".strip()
    return "<br>".join([*lines, current])


def _layout(figure: go.Figure, height: int = 340) -> go.Figure:
    figure.update_layout(
        template="plotly_white", paper_bgcolor=PALETTE["chart"], plot_bgcolor=PALETTE["chart"],
        font=dict(family="Arial, sans-serif", size=12, color=PALETTE["text"]), height=height,
        margin=dict(l=10, r=10, t=10, b=10), dragmode=False,
        hoverlabel=dict(bgcolor=PALETTE["panel"], bordercolor=PALETTE["border"],
                        font=dict(color=PALETTE["text"], size=12), align="left"),
    )
    return figure


def performance_figure(periods: list[dict], currency: str, basis: str) -> go.Figure:
    """Revenue and net income bars with the net margin line (right axis)."""
    if not periods:
        raise ValueError("No reported periods are available.")
    scale, suffix = _unit([v for p in periods for v in (p.get("revenue"), p.get("net"))])
    labels = [_label(p, basis) for p in periods]
    revenue = [None if p.get("revenue") is None else p["revenue"] / scale for p in periods]
    net = [None if p.get("net") is None else p["net"] / scale for p in periods]
    margin = [cf.net_margin_pct(p) for p in periods]
    unit = f"{currency} {suffix}".strip()
    figure = go.Figure()
    figure.add_bar(x=labels, y=revenue, name="Revenue", marker_color=REVENUE_COLOUR,
                   hovertemplate=f"Revenue %{{y:,.2f}} {unit}<extra>%{{x}}</extra>")
    figure.add_bar(x=labels, y=net, name="Net income",
                   marker_color=[PALETTE["bar_down"] if v is not None and v < 0 else NET_COLOUR for v in net],
                   hovertemplate=f"Net income %{{y:,.2f}} {unit}<extra>%{{x}}</extra>")
    figure.add_scatter(x=labels, y=margin, name="Net margin %", mode="lines+markers", yaxis="y2",
                       line=dict(color=MARGIN_COLOUR, width=2), marker=dict(size=7),
                       connectgaps=False, hovertemplate="Net margin %{y:.1f}%<extra>%{x}</extra>")
    _layout(figure)
    figure.update_layout(
        barmode="group", bargap=0.35, legend=dict(orientation="h", y=-0.16, x=0, font=dict(size=11)),
        margin=dict(l=10, r=10, t=10, b=50),
        yaxis=dict(title=dict(text=unit, font=dict(color=PALETTE["muted"], size=11)), gridcolor=PALETTE["border"],
                   tickformat=",.0f", zeroline=True, zerolinecolor=PALETTE["border"], rangemode="tozero"),
        yaxis2=dict(overlaying="y", side="right", ticksuffix="%", showgrid=False, tickformat=".1f",
                    title=dict(text="Net margin", font=dict(color=PALETTE["muted"], size=11))),
        xaxis=dict(type="category", showline=True, linecolor=PALETTE["border"]),
    )
    return figure


def waterfall_figure(steps: list[dict], currency: str) -> go.Figure:
    """Revenue-to-profit conversion; totals are reported subtotals, steps their differences."""
    scale, suffix = _unit([item["value"] for item in steps])
    unit = f"{currency} {suffix}".strip()
    values = [item["value"] / scale for item in steps]
    measures = ["absolute" if i == 0 else "total" if item["kind"] == "total" else "relative"
                for i, item in enumerate(steps)]
    figure = go.Figure(go.Waterfall(
        x=[_wrap(item["label"]) for item in steps], y=values, measure=measures,
        text=[f"{v:,.2f}" if m != "relative" else f"{v:+,.2f}" for v, m in zip(values, measures)],
        textposition="outside", cliponaxis=False,
        increasing=dict(marker=dict(color=PALETTE["bar_up"])),
        decreasing=dict(marker=dict(color=PALETTE["bar_down"])),
        totals=dict(marker=dict(color=REVENUE_COLOUR)),
        connector=dict(line=dict(color=PALETTE["border"], width=1, dash="dot")),
        hovertemplate=f"%{{x}}<br>%{{y:,.2f}} {unit}<extra></extra>",
    ))
    _layout(figure, height=360)
    figure.update_layout(
        showlegend=False, margin=dict(l=10, r=10, t=24, b=10),
        yaxis=dict(title=dict(text=unit, font=dict(color=PALETTE["muted"], size=11)), gridcolor=PALETTE["border"],
                   tickformat=",.0f", zeroline=True, zerolinecolor=PALETTE["border"]),
        xaxis=dict(type="category", tickfont=dict(size=10), automargin=True),
    )
    return figure


def render_financials(ticker: str) -> None:
    if not require_member("Financial charts"):
        return
    data = cf.financials(ticker)
    available = [basis for basis in ("annual", "quarterly") if data.get(basis)]
    st.subheader("Financials", anchor=False)
    if not available:
        st.info("Reported financial statements are not available for this stock from Yahoo Finance right now. "
                "Prices, forecasts and history are unaffected.")
        return
    currency = str(company_profile.profile(ticker).get("financialCurrency") or "")
    basis = st.radio("Reporting period", available, horizontal=True, key=f"financials_basis_{ticker}",
                     format_func=str.capitalize, label_visibility="collapsed")
    periods = data[basis]
    charts = st.container(key="financial-charts")      # its CSS lets the two charts stack when narrow
    left, right = charts.columns(2, gap="large", wrap=True)
    with left:
        st.markdown("**Performance**")
        st.plotly_chart(
            performance_figure(periods, currency, basis), width="stretch", theme=None, config=CONFIG,
            key=f"financial_performance_{ticker}_{basis}",
            alt=f"Reported revenue and net income by {basis} period with the net margin percentage line: "
                + "; ".join(f"{_label(p, basis)} revenue {p.get('revenue') or 'unavailable'}, net income "
                            f"{p.get('net') or 'unavailable'}" for p in periods) + ".",
        )
    with right:
        st.markdown("**Revenue to profit conversion**")
        latest = next((p for p in reversed(periods) if cf.waterfall_steps(p)), None)
        steps = cf.waterfall_steps(latest) if latest else None
        if not steps:
            st.info("Revenue and net income are not both reported for any period, so the conversion chart "
                    "cannot be drawn.")
        else:
            st.plotly_chart(
                waterfall_figure(steps, currency), width="stretch", theme=None, config=CONFIG,
                key=f"financial_waterfall_{ticker}_{basis}",
                alt="Waterfall from revenue to net income for the period ended " + latest["date"] + ": "
                    + "; ".join(f"{item['label']} {item['value']:,.0f}" for item in steps) + ".",
            )
            st.caption(f"{basis.capitalize()} period ended {escape(latest['date'])}")
    st.caption(
        "Source: Yahoo Finance reported income statements. Descriptive only and not used by the forecasting "
        "models. Steps between subtotals are differences of reported lines; a line Yahoo does not report "
        "(for example gross profit for a bank) is left out, and 'implied' marks a subtotal worked out from "
        "reported lines."
    )
