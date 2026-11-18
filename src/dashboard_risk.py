"""Risk outlook panel: the headline, tested-reliable signal on every stock page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.risk_model import EVIDENCE, HORIZON_SESSIONS, LEVEL_CUTOFFS, RECENT_SESSIONS, reliability_for
from src import risk, universe


def reliability_text(evaluated_stock: bool) -> str:
    if evaluated_stock:
        return (f"On the five evaluated stocks the level was right about "
                f"{round(EVIDENCE['evaluated_five_level_accuracy'] * 100)} in 100 (guessing: 33), because their "
                "risk changes little.")
    return (f"Tested on {EVIDENCE['holdout_stocks']} other US stocks ({EVIDENCE['test_period']}): the level was right "
            f"about {round(EVIDENCE['level_accuracy'] * 100)} in 100 (guessing: 33), and expected move sizes closely "
            f"matched actual ones (correlation {EVIDENCE['correlation']:.2f}).")


def render_risk_outlook(frame: pd.DataFrame, ticker: str) -> dict | None:
    with st.container(border=True, key="risk-panel"):
        st.subheader(f"Risk outlook · next {HORIZON_SESSIONS} trading days")
        try:
            outlook = risk.risk_outlook(frame)
        except risk.RiskUnavailable as error:
            st.info(f"**Risk outlook unavailable** · {error}")
            return None
        evaluated = universe.is_evaluated(ticker)
        columns = st.columns([1, 1, 2], gap="medium", wrap=True)
        with columns[0]:
            st.caption("RISK LEVEL")
            st.markdown(f"### {outlook['level']}")
        with columns[1]:
            st.caption("EXPECTED DAILY MOVE")
            st.markdown(f"### ±{outlook['expected_daily_move_pct']:.1f}%")
            if outlook["usual_daily_move_pct"] is not None:
                st.caption(f"Usual for this stock: ±{outlook['usual_daily_move_pct']:.1f}% "
                           f"({outlook['compared_with_usual']}).")
        with columns[2]:
            st.caption("RELIABILITY")
            st.markdown(f"### {reliability_for(evaluated)}")
            st.caption(reliability_text(evaluated))
        low, high = LEVEL_CUTOFFS
        st.caption(
            "Risk means how much the price is likely to swing each day — not whether it goes up or down. "
            f"Low: under ±{low:g}% a day · Medium: ±{low:g}–{high:g}% · High: over ±{high:g}%. Based on the last "
            f"{RECENT_SESSIONS} completed sessions (to {outlook['as_of']}); decision-support information, not advice."
        )
        return outlook
