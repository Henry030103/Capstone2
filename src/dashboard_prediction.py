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


def _scope_note(result: dict) -> None:
    if result.get("scope") == "applied":
        st.caption(f"**{APPLIED_LABEL}** · {evidence_sentence()}")
    else:
        st.caption(f"**{EVALUATED_LABEL} stock** · included in the locked final test (Macro F1 0.499, close to chance).")
    extreme = (result.get("input_range") or {}).get("extreme") or []
    if extreme:
        names = ", ".join(item["name"] for item in extreme[:3])
        details = ", ".join(f"{item['name']} {item['sd']:.0f} standard deviations" for item in extreme[:3])
        indicator = "indicator is" if len(extreme) == 1 else "indicators are"
        st.warning(
            f"⚠️ **Unusual stock for this model:** this stock's {names} {indicator} far outside the range the "
            f"model learned from. The {result['probability']:.1%} figure is exaggerated — treat this forecast like "
            "any other ~52% estimate.  \n"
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
        st.caption(f"{note} · its outcome is added after the target session closes.")
    except history.HistoryError as error:
        st.caption(f"Not added to Signal history: {error}")
    except Exception as error:  # noqa: BLE001 - history must never break the panel
        st.caption(f"Signal history unavailable: {type(error).__name__}")


def render_prediction(
    full_frame: pd.DataFrame, ticker: str, revision: str, monitoring_metadata: dict,
    *, unavailable_reason: str | None = None,
) -> None:
    with st.container(border=True, key="prediction-panel"):
        st.subheader("Next-trading-day prediction")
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
            else:
                st.caption(f"{result['freshness']} · Latest completed session {result['latest_completed_session']}")
            columns = st.columns([1, 1, 2], gap="medium", wrap=True)
            with columns[0]:
                st.caption("PREDICTED DIRECTION")
                st.markdown(f"### {result['direction']}")
            with columns[1]:
                st.caption("MODEL-ESTIMATED PROBABILITY")
                st.markdown(f"### {result['probability']:.1%}")
            with columns[2]:
                st.caption("EXCHANGE TRADING DATES")
                st.write(f"Input trading date: **{result['input_date']}** · Target trading date: **{result['target_date']}**")
                st.caption(
                    f"Bearish {result['probabilities']['Bearish']:.1%} · "
                    f"Bullish {result['probabilities']['Bullish']:.1%}"
                )
            st.caption(
                "This is the model’s estimated direction for the next trading session, based on completed daily data. "
                "It predicts direction, not movement size. Model probability is not historical accuracy or a guarantee."
            )
            st.caption(
                f"Generated: {pd.Timestamp(result['generated_at_local']):%Y-%m-%d %H:%M:%S %z} "
                f"({result['generation_timezone']}) · Model {result['model_version']}"
            )
            _scope_note(result)
            if result["status"] == "available":
                if result.get("scope", "evaluated") == "evaluated":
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
