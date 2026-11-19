"""Risk outlook panel: the headline, tested-reliable signal on every stock page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.risk_model import EVIDENCE, HORIZON_SESSIONS, LEVEL_CUTOFFS, RECENT_SESSIONS, reliability_for
from src import risk, universe


def reliability_text(evaluated_stock: bool) -> str:
    if evaluated_stock:
        return (f"Correct {round(EVIDENCE['evaluated_five_level_accuracy'] * 100)} of 100 times on the five "
                "evaluated stocks (random guess: 33)")
    return (f"Correct {round(EVIDENCE['level_accuracy'] * 100)} of 100 times on {EVIDENCE['holdout_stocks']} "
            "untested US stocks (random guess: 33)")


def help_text(outlook: dict | None = None) -> str:
    low, high = LEVEL_CUTOFFS
    as_of = f" up to {outlook['as_of']}" if outlook else ""
    return (
        "**What this shows:** how much the share price is likely to move on a typical day over the next "
        f"{HORIZON_SESSIONS} trading days, whether up or down. It does not predict direction.\n\n"
        f"**Risk levels:** Low — under {low:g}% a day · Medium — {low:g}% to {high:g}% · High — over {high:g}%.\n\n"
        f"**Method:** based on the last {RECENT_SESSIONS} completed trading days{as_of}. Tested on "
        f"{EVIDENCE['holdout_stocks']} US stocks the model never saw ({EVIDENCE['test_period']}): risk level correct "
        f"{round(EVIDENCE['level_accuracy'] * 100)}% of the time; expected and actual move sizes correlated "
        f"{EVIDENCE['correlation']:.2f}.\n\n"
        "Decision-support information only, not investment advice."
    )


def render_risk_outlook(frame: pd.DataFrame, ticker: str) -> dict | None:
    with st.container(border=True, key="risk-panel"):
        try:
            outlook = risk.risk_outlook(frame)
        except risk.RiskUnavailable as error:
            st.subheader(f"Risk Outlook — Next {HORIZON_SESSIONS} Trading Days", anchor=False, help=help_text())
            st.info(f"**Risk outlook unavailable** · {error}")
            return None
        st.subheader(f"Risk Outlook — Next {HORIZON_SESSIONS} Trading Days", anchor=False, help=help_text(outlook))
        evaluated = universe.is_evaluated(ticker)
        columns = st.columns([1, 1, 2], gap="medium", wrap=True)
        with columns[0]:
            st.caption("RISK LEVEL")
            st.markdown(f"### {outlook['level']}")
        with columns[1]:
            st.caption("TYPICAL DAILY PRICE MOVE")
            st.markdown(f"### {outlook['expected_daily_move_pct']:.1f}%")
            if outlook["usual_daily_move_pct"] is not None:
                st.caption(f"Up or down · usually {outlook['usual_daily_move_pct']:.1f}% for this stock "
                           f"({outlook['compared_with_usual']})")
            else:
                st.caption("Up or down")
        with columns[2]:
            st.caption("RELIABILITY")
            st.markdown(f"### {reliability_for(evaluated)}")
            st.caption(reliability_text(evaluated))
        return outlook
