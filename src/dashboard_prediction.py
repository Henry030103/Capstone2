"""Compact daily prediction and saved research evidence for Market desk."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.applied_model import APPLIED_LABEL, EVALUATED_LABEL, EVIDENCE, EXTREME_EVIDENCE, evidence_sentence
from src import prediction


def _coverage_text(coverage: dict) -> str:
    if not isinstance(coverage, dict):
        return "See saved evaluation report"
    start = coverage.get("feature_start", coverage.get("retained_feature_start", coverage.get("first_date")))
    end = coverage.get("feature_end", coverage.get("retained_feature_end", coverage.get("last_date")))
    return f"{start} to {end}" if start and end else str(coverage)


def render_model_information(metadata: dict) -> None:
    with st.expander("Model information"):
        st.write(f"**{metadata['model_type']}** · {metadata['model_version']}")
        st.caption("Horizon: next exchange trading session · Completed adjusted daily inputs")
        st.write(f"Supported stocks: {', '.join(metadata['supported_tickers'])}")
        st.write(f"Training feature dates: {_coverage_text(metadata.get('training_coverage', {}))}")
        st.write(f"Final test feature dates: {_coverage_text(metadata.get('test_coverage', {}))}")
        metrics = metadata.get("final_test_metrics", {})
        overall = metrics.get("overall", metrics)
        f1 = overall.get("macro_f1")
        balanced = overall.get("balanced_accuracy")
        if f1 is not None and balanced is not None:
            st.write(f"Saved final test Macro F1: **{f1:.3f}** · Balanced accuracy: **{balanced:.3f}**")
        if overall:
            st.json(metrics, expanded=False)
        st.write(
            f"**{APPLIED_LABEL} (other listed US stocks):** tested on {EVIDENCE['holdout_stocks']} randomly chosen "
            f"US stocks the model never saw, {EVIDENCE['test_period']}: accuracy **{EVIDENCE['accuracy']:.1%}**, "
            f"Macro F1 **{EVIDENCE['macro_f1']:.3f}** (previous-direction baseline "
            f"{EVIDENCE['baseline_previous_direction_accuracy']:.1%}). Higher probabilities were not more accurate."
        )
        st.caption(
            "These are saved research results, separate from the probability above. "
            "The final test is never recomputed by the dashboard. The locked final test covers the five evaluated "
            "stocks; the applied-model test is a separate generalisation experiment. Neither establishes "
            "performance for every stock or future market conditions. "
            "Daily direction predictions omit movement size, news and intraday changes; model probabilities "
            "are uncalibrated estimates and are not historical accuracy or guarantees."
        )


def _unusual_warning(result: dict) -> None:
    """Plain-language warning when inputs are far outside what the model learned from."""
    extreme = (result.get("input_range") or {}).get("extreme") or []
    if not extreme:
        return
    names = ", ".join(item["name"] for item in extreme[:3])
    details = ", ".join(f"{item['name']} {item['sd']:.0f} standard deviations" for item in extreme[:3])
    st.warning(
        f"⚠️ **Unusual stock for this model:** this stock's {names} is far outside the range the model learned "
        f"from, so this forecast is even less dependable. Ignore the {result['probability']:.1%} model score "
        "in Forecast details — it is exaggerated.  \n"
        f"*Details: {details} from the training data; such cases were "
        f"{EXTREME_EVIDENCE['accuracy_extreme']:.1%} correct in testing.*"
    )


def _save_to_history(result: dict) -> None:
    """Record a current forecast once; a history problem never hides the forecast."""
    from src import history
    try:
        saved = history.record_prediction(result, history.RECORDED)
        note = ("Saved to Signal history" if saved["status"] == "saved"
                else "Already recorded in Signal history")
        st.caption(f"{note} · the outcome is added after the target session closes.")
    except history.HistoryError as error:
        st.caption(f"Not added to Signal history: {error}")
    except Exception as error:  # noqa: BLE001 - history must never break the panel
        st.caption(f"Signal history unavailable: {type(error).__name__}")


def render_prediction(
    full_frame: pd.DataFrame, ticker: str, revision: str, monitoring_metadata: dict,
    *, unavailable_reason: str | None = None,
) -> None:
    with st.container(border=True, key="prediction-panel"):
        st.subheader("Next Trading Day Direction", anchor=False,
                     help="A secondary signal: whether the price may close higher or lower on the next trading day. "
                          "Daily direction is hard to predict (about 52 correct out of 100 in testing), so rely more "
                          "on the risk outlook above. Decision-support information only, not investment advice.")
        result = {"status": "unavailable", "reason": unavailable_reason} if unavailable_reason else prediction.predict_monitoring(
            full_frame, ticker, revision, monitoring_metadata.get("quality_report"),
        )
        if result["status"] == "unavailable":
            st.info(f"**Prediction unavailable** · {result['reason']}")
        else:
            if result["status"] == "historical":
                st.warning(
                    f"**Historical / outdated prediction** · Input {result['input_date']} → target "
                    f"{result['target_date']}. The target session has already completed. Refresh market data "
                    "to check for a current forecast."
                )
            evaluated = result.get("scope", "evaluated") == "evaluated"
            direction = {"Bullish": "Bullish (up)", "Bearish": "Bearish (down)"}.get(result["direction"], result["direction"])
            correct = 50 if evaluated else round(EVIDENCE["accuracy"] * 100)
            columns = st.columns([1, 1, 2], gap="medium", wrap=True)
            with columns[0]:
                st.caption("PREDICTED DIRECTION")
                st.markdown(f"### {direction}")
            with columns[1]:
                st.caption("RELIABILITY")
                st.markdown("### Low")
                st.caption(f"Correct about {correct} of 100 times in testing")
            with columns[2]:
                st.caption("EXCHANGE TRADING DATES")
                st.write(f"Input trading date: **{result['input_date']}** · Target trading date: **{result['target_date']}**")
            _unusual_warning(result)
            with st.expander("Forecast details"):
                if result["status"] != "historical":
                    st.caption(f"{result['freshness']} · Latest completed session {result['latest_completed_session']}")
                st.caption(
                    f"Model score: {result['probability']:.1%} {result['direction']} (Bearish "
                    f"{result['probabilities']['Bearish']:.1%} · Bullish {result['probabilities']['Bullish']:.1%}). "
                    "This is an internal score, not a confidence or accuracy level — higher scores were not more often "
                    "right in testing."
                )
                st.caption(
                    "The model estimates direction for the next trading session from completed daily data. It predicts "
                    "direction, not movement size, and is decision-support information, not advice."
                )
                st.caption(
                    (f"{EVALUATED_LABEL} stock · locked final test: about 50 of 100 correct (Macro F1 0.499)."
                     if evaluated else
                     f"{APPLIED_LABEL} · trained on 5 large US tech stocks; correct about {correct} of 100 times when "
                     f"tested on {EVIDENCE['holdout_stocks']} other US stocks ({EVIDENCE['test_period']}); "
                     "not validated for this specific stock.")
                )
                st.caption(
                    f"Generated: {pd.Timestamp(result['generated_at_local']):%Y-%m-%d %H:%M:%S %z} "
                    f"({result['generation_timezone']}) · Model {result['model_version']}"
                )
                if result["status"] == "available":
                    if evaluated:
                        _save_to_history(result)
                    else:
                        st.caption("Signal history records the five evaluated stocks only; this forecast is shown live.")
        from src.dashboard_explanations import render_explanation
        render_explanation(result)

        try:
            metadata = prediction.load_active_metadata()
            render_model_information(metadata)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError) as error:
            st.caption(f"Saved model information unavailable: {error}")
