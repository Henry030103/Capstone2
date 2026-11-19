"""Signal history tab: stored forecasts, later outcomes and separate summaries."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.stocks import RESEARCH_STOCKS
from src import history


KIND_LABELS = {"Recorded forecasts": history.RECORDED, "Retrospective (post-research)": history.RETROSPECTIVE}
STATUS_LABELS = {"pending": "Pending", "correct": "Correct", "incorrect": "Incorrect",
                 "unresolvable": "Unresolvable"}
DISPLAY_TIMEZONE = "Asia/Kuala_Lumpur"


def _percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.1%}"


def _render_summary(summary: dict, kind: str) -> None:
    model, baseline = summary["model"], summary["baseline"]
    st.write(
        f"**{summary['total']:,}** {'forecast' if summary['total'] == 1 else 'forecasts'} · "
        f"**{summary['pending']:,}** pending · "
        f"**{summary['scored']:,}** scored · {summary['unresolvable']:,} unresolvable"
    )
    if model:
        st.write(
            f"Model correct: **{summary['correct']:,} of {summary['scored']:,}** ({_percent(model['accuracy'])}) · "
            f"Macro F1 {model['macro_f1']:.3f} · Balanced accuracy {model['balanced_accuracy']:.3f}"
        )
        st.write(
            f"Previous-direction baseline on the same rows: {_percent(baseline['accuracy'])} · "
            f"Macro F1 {baseline['macro_f1']:.3f} · Balanced accuracy {baseline['balanced_accuracy']:.3f}"
        )
    if kind == history.RECORDED:
        st.caption(
            "Recorded forecasts were saved before their target session opened. A small live sample is not "
            "evidence of accuracy; the locked research evaluation under Model information remains the main result."
        )
    else:
        st.caption(
            "Retrospective forecasts were calculated afterwards from saved history, only for input dates after the "
            "locked research period. They use today's adjusted prices, not the data as it existed on each day, and "
            "were never shown to anyone in advance. They do not replace the locked final test."
        )


def _display_table(frame: pd.DataFrame) -> pd.DataFrame:
    probability = frame["probability_bullish"].where(frame["label"] == 1, frame["probability_bearish"])
    actual = frame["actual_label"].map({0: "Bearish", 1: "Bullish", 0.0: "Bearish", 1.0: "Bullish"})
    recorded = pd.to_datetime(frame["recorded_at_utc"], utc=True).dt.tz_convert(DISPLAY_TIMEZONE)
    return pd.DataFrame({
        "Stock": frame["ticker"], "Input date": frame["input_date"], "Target date": frame["target_date"],
        "Predicted": frame["direction"], "Probability": probability * 100,
        "Actual": actual.fillna("—"), "Status": frame["status"].map(STATUS_LABELS),
        "Saved (Asia/Kuala_Lumpur)": recorded.dt.strftime("%Y-%m-%d %H:%M"), "Model": frame["model_version"],
    })


def render_signal_history(ticker: str, frame: pd.DataFrame, revision: str) -> None:
    st.subheader("Signal history")
    st.caption("Each forecast is stored once and never edited. Outcomes are added only after the target "
               "session closes and its completed daily data is saved.")
    if ticker in RESEARCH_STOCKS and not frame.empty:
        try:
            history.resolve_pending(ticker, frame, revision)
        except Exception as error:  # noqa: BLE001 - reading history must still work
            st.caption(f"Outcomes could not be updated now: {error}")
    columns = st.columns([1, 2, 2], gap="medium", wrap=True)
    with columns[0]:
        options = ["All evaluated stocks", *RESEARCH_STOCKS]
        stock = st.selectbox("Stock", options, index=options.index(ticker) if ticker in options else 0,
                             key="signal_history_stock")
    with columns[1]:
        kind_label = st.radio("Forecast type", list(KIND_LABELS), horizontal=True, key="signal_history_kind")
    with columns[2]:
        statuses = st.multiselect("Status", list(STATUS_LABELS), default=list(STATUS_LABELS),
                                  format_func=STATUS_LABELS.get, key="signal_history_status")
    kind = KIND_LABELS[kind_label]
    if ticker not in RESEARCH_STOCKS:
        from src.dashboard_charts import _name
        st.info(f"{_name(ticker)} uses the applied model. Its forecasts are shown live on the stock page; Signal "
                "history records the five evaluated stocks only, to keep the locked evidence clean.")
    try:
        rows = history.load_history(ticker=None if stock == options[0] else stock, kind=kind)
    except history.HistoryError as error:
        st.warning(f"Signal history is unavailable: {error}")
        return
    if rows.empty:
        if kind == history.RECORDED:
            st.info("No recorded forecasts yet. A forecast is saved when a current prediction is viewed before its "
                    "target session opens, or by running `python -m src.history record`.")
        else:
            st.info("No retrospective forecasts yet. Run `python -m src.history backfill` to calculate them.")
        return
    _render_summary(history.summarize(rows), kind)
    shown = rows[rows["status"].isin(statuses)]
    if shown.empty:
        st.info("No forecasts match the selected statuses.")
        return
    st.dataframe(
        _display_table(shown), hide_index=True, width="stretch",
        column_config={"Probability": st.column_config.NumberColumn(format="%.1f%%")},
    )
    st.caption(f"{len(shown):,} of {len(rows):,} shown · Probabilities are model estimates for the "
               "predicted direction, not historical accuracy.")
