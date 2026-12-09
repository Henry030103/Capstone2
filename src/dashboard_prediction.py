"""Compact daily prediction and saved research evidence for StockInsight."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from config.applied_model import APPLIED_LABEL, EVALUATED_LABEL, EVIDENCE, EXTREME_EVIDENCE, evidence_sentence
from src import markets, prediction, universe
from src import forecast_summary
from src.dashboard_gauges import direction_dial
from src.dashboard_theme import big_value

RESPONSIBLE_USE_NOTICE = (
    "ⓘ Decision-support information only, not financial advice. The risk level and direction are model "
    "estimates; they do not tell you to buy or sell and cannot guarantee future prices."
)


def _bursa_direction(ticker: str) -> dict | None:
    from config.bursa_evaluation import direction_evidence
    return direction_evidence(universe.bursa_rank(ticker))


def _correct_out_of_100(ticker: str, evaluated: bool) -> int | None:
    if evaluated:
        return 50
    if markets.is_bursa(ticker):
        evidence = _bursa_direction(ticker)
        return round(evidence["accuracy"] * 100) if evidence else None
    return round(EVIDENCE["accuracy"] * 100)


def _evidence_caption(ticker: str, evaluated: bool, correct: int | None) -> str:
    if evaluated:
        return f"{EVALUATED_LABEL} stock · locked final test: about 50 of 100 correct (Macro F1 0.499)."
    if markets.is_bursa(ticker):
        evidence = _bursa_direction(ticker)
        if not evidence:
            return f"{APPLIED_LABEL} · trained on 5 large US tech stocks; not yet tested on Bursa Malaysia stocks."
        return (f"{APPLIED_LABEL} · trained on 5 large US tech stocks; tested on {evidence['stocks']} "
                f"{evidence['group_label']} ({evidence['test_period']}): {correct} of 100 correct, against "
                f"{round(evidence['baseline'] * 100)} for the simple 'same direction as yesterday' rule. "
                "Not tested on this stock individually.")
    return (f"{APPLIED_LABEL} · trained on 5 large US tech stocks; tested on {EVIDENCE['holdout_stocks']} other "
            f"US stocks ({EVIDENCE['test_period']}): {correct} of 100 correct. Not tested on this stock individually.")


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
        from config.bursa_evaluation import EVIDENCE as BURSA
        if BURSA:
            r50, t100 = BURSA["random_50"]["direction"], BURSA["top_100"]["direction"]
            st.write(
                f"**{APPLIED_LABEL} (Bursa Malaysia stocks):** tested separately on Bursa stocks, "
                f"{BURSA['direction_test_period']}: {r50['stocks']} randomly chosen stocks — accuracy "
                f"**{r50['accuracy']:.1%}**, Macro F1 **{r50['macro_f1']:.3f}** (baseline {r50['baseline']:.1%}); "
                f"the {t100['stocks']} largest stocks — accuracy **{t100['accuracy']:.1%}**, Macro F1 "
                f"**{t100['macro_f1']:.3f}** (baseline {t100['baseline']:.1%})."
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


def _pretty_date(iso: str, year: bool = False) -> str:
    try:
        return pd.Timestamp(iso).strftime("%a %d %b %Y" if year else "%a %d %b")
    except (TypeError, ValueError):
        return str(iso)


def direction_help(ticker: str) -> str:
    """The "?" next to the direction title: what it is, plus the test result set against a simple rule."""
    intro = "A secondary signal: whether the price may close higher or lower on the next trading day. "
    outro = " Day-to-day moves are hard for any method to predict. Decision-support information only, not investment advice."
    if markets.is_bursa(ticker):
        evidence = _bursa_direction(ticker)
        if not evidence:
            return intro + "Built on US stocks; not yet tested on Bursa Malaysia stocks." + outro
        tested = (f"Tested on {evidence['stocks']} {evidence['group_label']} ({evidence['test_period']}): right "
                  f"{round(evidence['accuracy'] * 100)} times in 100, against {round(evidence['baseline'] * 100)} for the "
                  "simple 'same direction as yesterday' rule.")
    else:
        tested = (f"Tested on {EVIDENCE['holdout_stocks']} US stocks the model never saw: right "
                  f"{round(EVIDENCE['accuracy'] * 100)} times in 100, against "
                  f"{round(EVIDENCE['baseline_previous_direction_accuracy'] * 100)} for the simple "
                  "'same direction as yesterday' rule.")
    return intro + tested + outro


def direction_note(correct: int | None) -> str:
    """Only a missing-evidence warning is shown under the direction; test scores are in the "?" help."""
    if correct is None:
        return "Not yet tested on stocks like this one, so treat it with extra caution."
    return ""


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
                     help=direction_help(ticker))
        result = {"status": "unavailable", "reason": unavailable_reason} if unavailable_reason else prediction.predict_monitoring(
            full_frame, ticker, revision, monitoring_metadata.get("quality_report"),
        )
        forecast_summary.remember(ticker, revision, result)          # lets the Watchlist reuse it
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
            correct = _correct_out_of_100(ticker, evaluated)
            columns = st.columns([1, 1, 2], gap="medium", wrap=True)
            with columns[0]:
                st.html(direction_dial(result["direction"]))
                st.caption("PREDICTED DIRECTION")
                big_value(direction)
                if note := direction_note(correct):
                    st.caption(note)
            with columns[1]:
                from src.dashboard_explanations import top_driver_text
                drivers = top_driver_text(result)
                st.caption("WHY THIS FORECAST")
                big_value("Top drivers")
                if drivers:
                    st.write(drivers)
                    st.caption("↑ pushes up · ↓ pushes down")
                else:
                    st.write("Drivers are shown under Why this prediction?")
            with columns[2]:
                st.caption("FOR TRADING DAY")
                big_value(_pretty_date(result["target_date"]))
                st.caption(f"Based on completed prices up to {_pretty_date(result['input_date'], year=True)}.")
            _unusual_warning(result)
            from src.dashboard_desk import render_guess_card
            render_guess_card(ticker, result)
            with st.expander("Forecast details"):
                st.caption(f"Input trading date: {result['input_date']} · Target trading date: {result['target_date']}")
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
                st.caption(_evidence_caption(ticker, evaluated, correct))
                st.caption(
                    f"Generated: {pd.Timestamp(result['generated_at_local']):%Y-%m-%d %H:%M:%S %z} "
                    f"({result['generation_timezone']}) · Model {result['model_version']}"
                )
                if result["status"] == "available":
                    if evaluated:
                        _save_to_history(result)
                    else:
                        st.caption("Signal history records the five evaluated stocks only; this forecast is shown live.")
        # Always visible next to the main result (proposal Section 3.5.2; Stage 10 defect D-10).
        st.caption(RESPONSIBLE_USE_NOTICE)
        from src.dashboard_explanations import render_explanation
        render_explanation(result)

        try:
            metadata = prediction.load_active_metadata()
            render_model_information(metadata)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError) as error:
            st.caption(f"Saved model information unavailable: {error}")
