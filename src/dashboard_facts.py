"""'Key facts' card: short factual sentences worked out from this app's own saved daily prices.

No news, no outside data and no advice. Each fact is plain arithmetic on the saved adjusted
closes and volumes; a fact that the saved history cannot support is simply left out. The
card shows one fact at a time (see render_key_facts).
"""

from __future__ import annotations

import math
from html import escape

import pandas as pd
import streamlit as st

from src.dashboard_metrics import _dated_history, _number, latest_session_summary

YEAR_DAYS = 365
FULL_YEAR_COVERAGE_DAYS = 330        # below this the range is described as 'saved history', not '52-week'
MAX_GAP_DAYS = 5                     # a longer gap between consecutive rows means a missing session


def _compact(value: float) -> str:
    for divisor, suffix in ((1e9, "B"), (1e6, "M"), (1e3, "K")):
        if value >= divisor:
            return f"{value / divisor:,.2f}{suffix}"
    return f"{value:,.0f}"


def _sma_fact(closes: pd.Series, last: float) -> str | None:
    parts = []
    for window, label in ((20, "20-day"), (200, "200-day")):
        if len(closes) >= window:
            average = float(closes.iloc[-window:].mean())
            if average > 0 and math.isfinite(average):
                change = (last / average - 1) * 100
                side = "above" if change > 0 else "below" if change < 0 else "at"
                parts.append(f"{abs(change):.1f}% {side} its {label} average" if side != "at"
                             else f"at its {label} average")
    return f"The latest close is {' and '.join(parts)}." if parts else None


def key_facts(frame: pd.DataFrame, symbol: str, currency: str, money=None) -> list[str]:
    """Up to six sentences, most useful first. Empty when the history is unusable."""
    try:
        history = _dated_history(frame)
    except ValueError:
        return []
    if not {"Close", "Volume"}.issubset(history.columns) or len(history) < 2:
        return []
    closes = history["Close"].astype(float)
    last = _number(closes.iloc[-1])
    if last is None or last <= 0:
        return []
    last_date = history["Date"].iloc[-1]
    fmt = money or (lambda value: f"{value:,.2f} {currency}".strip())
    facts: list[str] = []

    # 1. the latest session (only when the previous exchange session is verified)
    try:
        summary = latest_session_summary(history)
    except ValueError:
        summary = None
    if summary and summary["change_pct"] is not None:
        pct = summary["change_pct"]
        move = "unchanged" if pct == 0 else f"{'up' if pct > 0 else 'down'} {abs(pct):.2f}%"
        facts.append(f"{symbol} closed at {fmt(last)} on {summary['latest_date'].isoformat()}, {move} from the "
                     "previous session.")

    # 2. range over the last year (or the saved history when it is shorter)
    window = history[history["Date"] > last_date - pd.Timedelta(days=YEAR_DAYS)]
    if len(window) >= 20:
        high, low = float(window["Close"].max()), float(window["Close"].min())
        span_days = (window["Date"].iloc[-1] - window["Date"].iloc[0]).days
        scope = "52-week" if span_days >= FULL_YEAR_COVERAGE_DAYS else f"{span_days // 30}-month"
        if high > low:
            below_high = (1 - last / high) * 100
            above_low = (last / low - 1) * 100
            where = (f"at its {scope} closing high of {fmt(high)}" if last >= high
                     else f"{below_high:.1f}% below its {scope} closing high of {fmt(high)}")
            facts.append(f"The latest close is {where} and {above_low:.1f}% above its {scope} closing low "
                         f"of {fmt(low)}.")

    # 3. how big recent daily moves have been
    returns = closes.pct_change().abs() * 100
    gaps = history["Date"].diff().dt.days
    if len(history) >= 21 and (gaps.iloc[-20:] <= MAX_GAP_DAYS).all():
        recent = float(returns.iloc[-20:].mean())
        text = f"Daily price moves averaged {recent:.1f}% over the last 20 sessions"
        if len(history) >= 126 and (gaps.iloc[-125:] <= MAX_GAP_DAYS).all():
            longer = float(returns.iloc[-125:].mean())
            text += f", compared with {longer:.1f}% over the previous six months"
        facts.append(text + ".")

    # 4. volume against its recent norm
    volume = history["Volume"].astype(float)
    if len(history) >= 21:
        usual = float(volume.iloc[-21:-1].mean())
        today = float(volume.iloc[-1])
        if usual > 0 and math.isfinite(usual) and today >= 0:
            facts.append(f"Reported volume was {_compact(today)} shares, {today / usual:.1f} times the average of "
                         "the previous 20 sessions.")

    # 5. streak or recent balance of up and down closes
    if len(history) >= 6 and (gaps.iloc[-5:] <= MAX_GAP_DAYS).all():
        steps = closes.diff().iloc[-5:]
        streak = 0
        sign = 1 if steps.iloc[-1] > 0 else -1 if steps.iloc[-1] < 0 else 0
        for value in reversed(steps.tolist()):
            if sign and value * sign > 0:
                streak += 1
            else:
                break
        if streak >= 3:
            facts.append(f"{streak} consecutive {'higher' if sign > 0 else 'lower'} closes.")
        else:
            facts.append(f"The stock closed higher in {int((steps > 0).sum())} of the last 5 sessions.")

    # 6. distance from moving averages
    average_fact = _sma_fact(closes, last)
    if average_fact:
        facts.append(average_fact)
    return facts


def card_html(fact: str, position: int, total: int, as_of: str) -> str:
    """The card with the current fact and one dot per fact (escaped)."""
    dots = "".join(f'<span class="md-dot{" on" if i == position else ""}"></span>' for i in range(total))
    return (
        '<div class="md-facts-card">'
        '<p class="md-facts-title">Key facts today</p>'
        f'<p class="md-facts-text">{escape(fact)}</p>'
        f'<div class="md-dots" role="img" aria-label="Fact {position + 1} of {total}">{dots}</div>'
        f'<p class="md-facts-asof">From saved daily prices · as of {escape(as_of)} · not news, not advice</p>'
        '</div>'
    )


def render_key_facts(frame: pd.DataFrame, ticker: str, symbol: str, currency: str, as_of: str, money=None) -> None:
    facts = key_facts(frame, symbol, currency, money)
    if not facts:
        return
    _facts_card(facts, ticker, as_of)


@st.fragment
def _facts_card(facts: list[str], ticker: str, as_of: str) -> None:
    key = f"key_fact_{ticker}"
    position = st.session_state.get(key, 0) % len(facts)
    st.html(card_html(facts[position], position, len(facts), as_of))
    if len(facts) > 1:
        previous, following, _ = st.container(key="key-facts-nav").columns([2, 2, 6], gap="small")
        if previous.button("‹ Previous fact", key=f"{key}_prev", help="Show the previous fact", width="stretch"):
            st.session_state[key] = (position - 1) % len(facts)
            st.rerun(scope="fragment")
        if following.button("Next fact ›", key=f"{key}_next", help="Show the next fact", width="stretch"):
            st.session_state[key] = (position + 1) % len(facts)
            st.rerun(scope="fragment")
