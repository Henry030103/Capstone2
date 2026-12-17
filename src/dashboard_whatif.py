"""'Biggest drop in 5 years' card (Overview tab) and the 'What if I had bought?' tab.

Both only describe what already happened to the saved, adjusted daily closing prices.
They never predict, and every result carries the same plain limits.
"""

from __future__ import annotations

from datetime import timedelta
from html import escape

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from src import markets, whatif
from src.dashboard_theme import PALETTE

LIMITS = ("Based on saved daily closing prices, adjusted for splits and dividends. "
          "Ignores fees and taxes. Past results do not predict the future.")


def _signed(fraction: float) -> str:
    return f"{fraction * 100:+.0f}%" if abs(fraction) >= 0.005 else "0%"


def _tone(fraction: float) -> str:
    return "md-up" if fraction > 0.0005 else "md-down" if fraction < -0.0005 else ""


def _metric(label: str, value: str, sub: str, tone: str = "", sub_tone: str = "") -> str:
    return ('<div class="wi-metric">'
            f'<p class="wi-label">{escape(label)}</p>'
            f'<p class="wi-value {tone}">{escape(value)}</p>'
            f'<p class="wi-sub {sub_tone}">{escape(sub)}</p></div>')


def pain_html(result: dict, market: markets.Market) -> str:
    """The three tiles and the 'per 1,000 invested' line of the pain test (every string escaped)."""
    recovery = result["recovery_days"]
    # Counted from the lowest point, not from the peak, so the title says so; no line underneath.
    recover_title, recover_value = (("Recovery from low to high", "Not yet") if recovery is None
                                    else ("Previous recovery from low to high", whatif.duration_text(recovery)))
    typical = result["typical_pct"]
    tiles = (
        _metric("Worst fall", _signed(result["worst_pct"]), whatif.period_text(result["peak_date"], result["trough_date"]),
                "md-down", "") +
        _metric(recover_title, recover_value, "") +
        _metric("In a typical year", "Not enough years" if typical is None else _signed(typical),
                "" if typical is None else "biggest dip within a year")
    )
    line = (f"For every {market.money(1000, 0)} invested, the worst fall would have shown "
            f"{market.money(result['invested_low'], 0)} at the lowest point.")
    return f'<div class="wi-grid">{tiles}</div><p class="wi-line">{escape(line)}</p>'


def render_pain_test(frame: pd.DataFrame, market: markets.Market) -> None:
    st.subheader("Biggest drop in 5 years")
    result = whatif.pain_test(frame)
    if result is None:
        st.caption("This card needs about a year of saved prices, and this stock has less.")
        return
    years = result["years"]
    span = f"the last {whatif.PAIN_YEARS} years" if years >= whatif.PAIN_YEARS - 0.1 else f"the {years:.1f} years saved"
    st.caption(f"The worst stretch this stock went through in {span}.")
    st.html(pain_html(result, market))
    st.caption(f"Covers {years:.1f} years of saved prices. Past results do not predict the future.")


def metrics_html(result: dict, market: markets.Market) -> str:
    money = lambda value: market.money(value, 0)          # noqa: E731 - whole currency units read better here
    amount = money(result["amount"])
    worth = _metric("Worth today", money(result["final_value"]), f"{_signed(result['change_pct'])} since you bought",
                    sub_tone=_tone(result["change_pct"]))
    if result["ever_below"]:
        low = _metric("Worst point on the way", money(result["low_value"]),
                      f"{_signed(result['low_pct'])} in {result['low_date'].strftime('%b %Y')}", sub_tone="md-down")
    else:
        low = _metric("Worst point on the way", "No dip", f"never fell below the {amount} you put in")
    if not result["ever_below"]:
        wait = _metric("Longest wait to break even", "None", "never below what you put in")
    elif result["longest_ongoing"]:
        wait = _metric("Longest wait to break even", "Not yet",
                       f"still below {amount} after {whatif.duration_text(result['longest_days'])}")
    else:
        wait = _metric("Longest wait to break even", whatif.duration_text(result["longest_days"]),
                       f"to get back to {amount}")
    return f'<div class="wi-grid">{worth}{low}{wait}</div>'


def whatif_figure(result: dict, market: markets.Market, ticker: str) -> go.Figure:
    dates, values, amount = result["dates"], result["values"], result["amount"]
    figure = go.Figure()
    figure.add_hline(y=amount, line_dash="dash", line_width=1, line_color=PALETTE["muted"],
                     annotation_text=f"{market.money(amount, 0)} (what you put in)", annotation_position="top left",
                     annotation_font=dict(color=PALETTE["muted"], size=11))
    figure.add_trace(go.Scatter(x=dates, y=values, mode="lines", line=dict(color="#1f5fbf", width=2),
                                hovertemplate=f"%{{x|%d %b %Y}}<br>Worth {market.currency_symbol}%{{y:,.0f}}<extra></extra>"))
    if result["ever_below"]:
        figure.add_trace(go.Scatter(x=[result["low_date"]], y=[result["low_value"]], mode="markers+text",
                                    marker=dict(color=PALETTE["negative"], size=9),
                                    text=[f"lowest: {market.money(result['low_value'], 0)}"], textposition="bottom right",
                                    textfont=dict(color=PALETTE["negative"], size=11), hoverinfo="skip"))
    figure.add_trace(go.Scatter(x=[dates.iloc[-1]], y=[result["final_value"]], mode="markers+text",
                                marker=dict(color="#1f5fbf", size=9),
                                text=[f"today: {market.money(result['final_value'], 0)}"], textposition="bottom center",
                                textfont=dict(color=PALETTE["text"], size=11), hoverinfo="skip"))
    figure.update_layout(
        template="plotly_white", paper_bgcolor=PALETTE["chart"], plot_bgcolor=PALETTE["chart"], height=320,
        font=dict(family="Arial, sans-serif", size=12, color=PALETTE["text"]), showlegend=False, hovermode="x",
        margin=dict(l=12, r=16, t=30, b=35), dragmode=False,
        uirevision=f"whatif:{ticker}",
    )
    figure.update_xaxes(showgrid=False, showline=True, linecolor=PALETTE["border"], tickfont=dict(color=PALETTE["muted"]),
                        tickformat="%b %Y", nticks=6, fixedrange=True)
    figure.update_yaxes(side="right", gridcolor=PALETTE["border"], gridwidth=0.5, zeroline=False,
                        tickprefix=market.currency_symbol, tickformat=",.0f", tickfont=dict(color=PALETTE["muted"]),
                        nticks=5, fixedrange=True)
    return figure


def render_whatif(frame: pd.DataFrame, ticker: str, name: str, market: markets.Market) -> None:
    st.subheader("What if I had bought?")
    st.caption("See what a past purchase would be worth today, including the rough patches.")
    first, last = pd.Timestamp(frame["Date"].min()).date(), pd.Timestamp(frame["Date"].max()).date()
    default_day = max(first, last - timedelta(days=365))
    left, right = st.columns(2)
    day = left.date_input("Bought on", value=default_day, min_value=first, max_value=last,
                          format="DD/MM/YYYY", key=f"whatif_date_{ticker}")
    amount = right.number_input(f"Amount ({market.currency})", min_value=100.0, max_value=10_000_000.0,
                                value=5000.0 if market.code == "MY" else 1000.0, step=100.0, format="%.0f",
                                key=f"whatif_amount_{ticker}")
    st.caption(f"Stock: {name} ({ticker if not markets.is_bursa(ticker) else ticker.removeprefix(markets.BURSA_PREFIX)})")
    try:
        result = whatif.simulate(frame, day, float(amount))
    except ValueError as error:
        st.warning(str(error))
        return
    st.html(metrics_html(result, market))
    st.plotly_chart(
        whatif_figure(result, market, ticker), width="stretch", theme=None, key=f"whatif_chart_{ticker}",
        alt=(f"Value of {market.money(result['amount'], 0)} put into {name} on {result['start_date']:%d %b %Y}: "
             f"{market.money(result['final_value'], 0)} on the last saved day."),
        config={"displaylogo": False, "displayModeBar": False, "responsive": True},
    )
    st.caption(f"Bought at the closing price on {result['start_date']:%d %b %Y}"
               + ("" if result["start_date"].date() == day else " (the next trading day)") + f". {LIMITS}")
