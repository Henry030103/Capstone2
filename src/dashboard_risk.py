"""Risk outlook panel: the headline, tested-reliable signal on every stock page."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.risk_model import EVIDENCE, HORIZON_SESSIONS, LEVEL_CUTOFFS, RECENT_SESSIONS, reliability_for
from src import markets, risk, universe
from src.dashboard_gauges import risk_gauge
from src.dashboard_theme import big_value


def _bursa_evidence(ticker: str) -> dict | None:
    from config.bursa_evaluation import risk_evidence
    return risk_evidence(universe.bursa_rank(ticker))


def reliability_label(ticker: str) -> str:
    if markets.is_bursa(ticker):
        evidence = _bursa_evidence(ticker)
        return evidence["reliability"] if evidence else "Not yet tested"
    return reliability_for(universe.is_evaluated(ticker))


def reliability_caption(ticker: str) -> str:
    if markets.is_bursa(ticker):
        evidence = _bursa_evidence(ticker)
        if not evidence:
            return "Not yet tested on Bursa Malaysia stocks"
        return (f"Correct {round(evidence['level_accuracy'] * 100)} of 100 times on {evidence['stocks']} "
                f"{evidence['group_label']} (random guess: 33)")
    return reliability_text(universe.is_evaluated(ticker))


def reliability_text(evaluated_stock: bool) -> str:
    if evaluated_stock:
        return (f"Correct {round(EVIDENCE['evaluated_five_level_accuracy'] * 100)} of 100 times on the five "
                "evaluated stocks (random guess: 33)")
    return (f"Correct {round(EVIDENCE['level_accuracy'] * 100)} of 100 times on {EVIDENCE['holdout_stocks']} "
            "untested US stocks (random guess: 33)")


def help_text(outlook: dict | None = None, ticker: str = "") -> str:
    low, high = LEVEL_CUTOFFS
    as_of = f" up to {outlook['as_of']}" if outlook else ""
    tested = (f"Tested on {EVIDENCE['holdout_stocks']} US stocks the model never saw ({EVIDENCE['test_period']}): "
              f"risk level correct {round(EVIDENCE['level_accuracy'] * 100)}% of the time; expected and actual move "
              f"sizes correlated {EVIDENCE['correlation']:.2f}.")
    if markets.is_bursa(ticker):
        evidence = _bursa_evidence(ticker)
        tested = (f"Built on US stocks and applied unchanged to Bursa Malaysia. Tested on {evidence['stocks']} "
                  f"{evidence['group_label']} ({evidence['test_period']}): risk level correct "
                  f"{round(evidence['level_accuracy'] * 100)}% of the time; expected and actual move sizes correlated "
                  f"{evidence['correlation']:.2f}." if evidence else
                  "Built on US stocks; not yet tested on Bursa Malaysia stocks.")
    return (
        "**What this shows:** how much the share price is likely to move on a typical day over the next "
        f"{HORIZON_SESSIONS} trading days, whether up or down. It does not predict direction.\n\n"
        f"**Risk levels:** Low — under {low:g}% a day · Medium — {low:g}% to {high:g}% · High — over {high:g}%.\n\n"
        f"**Method:** based on the last {RECENT_SESSIONS} completed trading days{as_of}. {tested}\n\n"
        "Decision-support information only, not investment advice."
    )


def render_risk_outlook(frame: pd.DataFrame, ticker: str) -> dict | None:
    with st.container(border=True, key="risk-panel"):
        try:
            outlook = risk.risk_outlook(frame)
        except risk.RiskUnavailable as error:
            st.subheader(f"Risk Outlook — Next {HORIZON_SESSIONS} Trading Days", anchor=False,
                         help=help_text(ticker=ticker))
            st.info(f"**Risk outlook unavailable** · {error}")
            return None
        st.subheader(f"Risk Outlook — Next {HORIZON_SESSIONS} Trading Days", anchor=False,
                     help=help_text(outlook, ticker))
        columns = st.columns([1, 1, 2], gap="medium", wrap=True)
        with columns[0]:
            st.html(risk_gauge(outlook["level"], outlook["expected_daily_move_pct"], LEVEL_CUTOFFS))
            st.caption("RISK LEVEL")
            big_value(outlook['level'])
        with columns[1]:
            st.caption("TYPICAL DAILY PRICE MOVE")
            big_value(f"{outlook['expected_daily_move_pct']:.1f}%")
            if outlook["usual_daily_move_pct"] is not None:
                st.caption(f"Up or down · usually {outlook['usual_daily_move_pct']:.1f}% for this stock "
                           f"({outlook['compared_with_usual']})")
            else:
                st.caption("Up or down")
        with columns[2]:
            st.caption("RELIABILITY")
            big_value(reliability_label(ticker))
            st.caption(reliability_caption(ticker))
        return outlook
