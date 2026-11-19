"""Inference from immutable project-generated daily models; never trains a model.

The current monitoring generation is processed with the shared Stage 3 functions.
The latest observation must pass eligibility; no earlier row is substituted.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
import streamlit as st

from config.datasets import PROJECT_ROOT
from config.features import FEATURE_COLUMNS, MIN_HISTORY_SESSIONS, feature_configuration
from config.stocks import RESEARCH_STOCKS
from src import market_calendar, markets, storage
from src.market_data import compute_features


MODEL_ROOT = PROJECT_ROOT / "models"
DISPLAY_TIMEZONE = "Asia/Kuala_Lumpur"


class PredictionUnavailable(ValueError):
    """A model or observation cannot be used safely for daily inference."""


def checked_ticker(ticker: str) -> str:
    """The five evaluated stocks and, since Stage 9, any stock in the US or Bursa Malaysia directory."""
    value = str(ticker).strip().upper()
    if value in RESEARCH_STOCKS:
        return value
    from src import universe
    if value and universe.is_listed(value):
        return value
    raise PredictionUnavailable(f"{value or 'The selected ticker'} is not a listed US or Bursa Malaysia stock, "
                                "so no prediction is made.")


def prediction_scope(ticker: str) -> str:
    """'evaluated' for the five locked-test stocks; 'applied' for every other listed stock."""
    return "evaluated" if str(ticker).strip().upper() in RESEARCH_STOCKS else "applied"


def _inside(root: Path, relative: str) -> Path:
    path = (root / relative).resolve()
    if not path.is_relative_to(root.resolve()) or path == root.resolve():
        raise PredictionUnavailable("The saved model path is outside the trusted project model directory.")
    return path


def validate_model_metadata(metadata: dict) -> None:
    selected = metadata.get("selected_features", [])
    if (not selected or len(selected) != len(set(selected))
            or any(name not in FEATURE_COLUMNS for name in selected)):
        raise PredictionUnavailable("The saved model contains an unapproved numerical feature list.")
    if metadata.get("input_columns") != [*selected, "Ticker"]:
        raise PredictionUnavailable("The model input allowlist does not match its saved feature order.")
    if metadata.get("feature_configuration") != feature_configuration():
        raise PredictionUnavailable("The model and dashboard Stage 3 feature definitions do not match.")
    if set(metadata.get("supported_tickers", [])) != set(RESEARCH_STOCKS):
        raise PredictionUnavailable("The saved model has a different supported stock universe.")
    if metadata.get("class_mapping") != {"Bearish": 0, "Bullish": 1} or metadata.get("threshold") != 0.5:
        raise PredictionUnavailable("The saved class mapping or fixed probability threshold is unsupported.")


def active_model_reference() -> dict:
    """Check the trusted active pointer without accepting user-supplied paths.

    Content hashes also participate in cache keys, so a changed model or metadata
    cannot reuse a previously cached prediction, even with a reused version label.
    """
    root = MODEL_ROOT.resolve()
    active = root / "active.json"
    pointer = storage.read_json(active)
    directory = _inside(root, pointer["path"])
    manifest_path = directory / "artifact_manifest.json"
    manifest_hash = storage.sha256_file(manifest_path)
    if manifest_hash != pointer.get("manifest_sha256"):
        raise PredictionUnavailable("The active model manifest checksum does not match its trusted pointer.")
    manifest = storage.read_json(manifest_path)
    if manifest.get("status") != "complete" or manifest.get("model_version") != pointer.get("model_version"):
        raise PredictionUnavailable("The active model artifact is incomplete or its version does not match.")
    files = manifest.get("files", {})
    for required in ("pipeline.joblib", "metadata.json", "selection_record.json", "final_evaluation.json"):
        if required not in files:
            raise PredictionUnavailable(f"The evaluated model artifact lacks {required}.")
    pipeline_path = _inside(directory, files["pipeline.joblib"]["path"])
    metadata_path = _inside(directory, files["metadata.json"]["path"])
    pipeline_hash = storage.sha256_file(pipeline_path)
    metadata_hash = storage.sha256_file(metadata_path)
    if (pipeline_hash != files["pipeline.joblib"].get("sha256")
            or metadata_hash != files["metadata.json"].get("sha256")):
        raise PredictionUnavailable("The saved pipeline or metadata checksum failed verification.")
    revision = ":".join([storage.sha256_file(active), manifest_hash, pipeline_hash, metadata_hash])
    return {"directory": str(directory), "model_version": pointer["model_version"], "revision": revision}


def model_revision() -> str:
    return active_model_reference()["revision"]


@st.cache_resource(max_entries=4, show_spinner=False)
def _load_trusted_model(directory_text: str, revision: str) -> tuple[object, dict]:
    directory = Path(directory_text).resolve()
    if not directory.is_relative_to(MODEL_ROOT.resolve()):
        raise PredictionUnavailable("Only trusted project-generated model artifacts may be loaded.")
    manifest = storage.read_json(directory / "artifact_manifest.json")
    for entry in manifest["files"].values():
        path = _inside(directory, entry["path"])
        if storage.sha256_file(path) != entry["sha256"]:
            raise PredictionUnavailable(f"Saved model artifact checksum failed: {path.name}.")
    metadata = storage.read_json(directory / manifest["files"]["metadata.json"]["path"])
    validate_model_metadata(metadata)
    # joblib is used only after the project's trusted pointer and all checksums pass.
    pipeline = joblib.load(directory / manifest["files"]["pipeline.joblib"]["path"])
    if set(np.asarray(pipeline.classes_).tolist()) != {0, 1}:
        raise PredictionUnavailable("The saved pipeline does not identify Bearish 0 and Bullish 1 classes.")
    if (hasattr(pipeline, "feature_names_in_")
            and list(pipeline.feature_names_in_) != metadata["input_columns"]):
        raise PredictionUnavailable("The loaded pipeline input columns do not match its metadata.")
    return pipeline, metadata


def load_active_model() -> tuple[object, dict, str]:
    reference = active_model_reference()
    pipeline, metadata = _load_trusted_model(reference["directory"], reference["revision"])
    return pipeline, metadata, reference["revision"]


def load_active_metadata() -> dict:
    """Read saved evaluation evidence without loading the estimator or predicting."""
    reference = active_model_reference()
    directory = Path(reference["directory"])
    manifest = storage.read_json(directory / "artifact_manifest.json")
    metadata = storage.read_json(directory / manifest["files"]["metadata.json"]["path"])
    validate_model_metadata(metadata)
    return metadata


def next_session(input_date: date, ticker: str = "") -> date:
    """The stock's own exchange calendar decides the target trading date."""
    sessions = markets.expected_sessions(markets.market_for(ticker), input_date + timedelta(days=1),
                                         input_date + timedelta(days=30))
    if not sessions:
        raise PredictionUnavailable("The exchange calendar could not identify the next trading session.")
    return sessions[0]


def prepare_latest_input(full_frame: pd.DataFrame, ticker: str, metadata: dict) -> tuple[pd.DataFrame, date]:
    """Use full recursive history, but require the latest actual row to be valid."""
    ticker = checked_ticker(ticker)
    validate_model_metadata(metadata)
    if not isinstance(full_frame, pd.DataFrame) or full_frame.empty:
        raise PredictionUnavailable("No saved monitoring history is available.")
    if "Ticker" not in full_frame or set(full_frame["Ticker"].astype(str)) != {ticker}:
        raise PredictionUnavailable("The monitoring history does not belong exclusively to the selected stock.")
    calculated = compute_features(full_frame, ticker)
    latest = calculated.iloc[-1]
    if not bool(latest["FeatureEligible"]):
        detail = str(latest["FeatureIssues"]) or "the latest row failed Stage 3 feature eligibility"
        raise PredictionUnavailable(
            f"The latest saved session {latest['Date']:%Y-%m-%d} cannot be used: {detail}. "
            f"At least {MIN_HISTORY_SESSIONS} consecutive valid sessions and ten finite features are required."
        )
    row = calculated.loc[[calculated.index[-1]], metadata["input_columns"]].copy()
    if not np.isfinite(row[metadata["selected_features"]].to_numpy(dtype=float)).all():
        raise PredictionUnavailable("The latest numerical features contain unavailable or nonfinite values.")
    return row.reset_index(drop=True), latest["Date"].date()


def input_range(pipeline: object, row: pd.DataFrame, metadata: dict) -> dict:
    """How far each numerical input is from the model's training data, in training standard deviations."""
    from config.applied_model import EXTREME_Z
    from src.explanations import LABELS
    try:
        preprocessing = pipeline.named_steps["preprocessing"]
        names = list(preprocessing.get_feature_names_out())
        transformed = np.asarray(preprocessing.transform(row), dtype=float)[0]
        distances = {feature: float(abs(transformed[names.index(f"numeric__{feature}")]))
                     for feature in metadata["selected_features"]}
    except (AttributeError, KeyError, ValueError, TypeError):
        # A range-check problem must never block a forecast; it is reported as unchecked instead.
        return {"max_sd": None, "extreme": [], "threshold_sd": EXTREME_Z, "checked": False}
    extreme = [{"feature": feature, "name": LABELS.get(feature, feature), "sd": round(value, 1)}
               for feature, value in sorted(distances.items(), key=lambda item: -item[1]) if value > EXTREME_Z]
    return {"max_sd": round(max(distances.values()), 1), "extreme": extreme, "threshold_sd": EXTREME_Z,
            "checked": True}


def infer_from_row(pipeline: object, row: pd.DataFrame) -> dict:
    """Map probability columns by classes_, including the exact 0.50 tie."""
    classes = np.asarray(pipeline.classes_)
    if len(classes) != 2 or set(classes.tolist()) != {0, 1}:
        raise PredictionUnavailable("The model probability classes do not match the saved label mapping.")
    probabilities = np.asarray(pipeline.predict_proba(row), dtype=float)
    if (probabilities.shape != (1, 2) or not np.isfinite(probabilities).all()
            or (probabilities < 0).any() or (probabilities > 1).any()
            or not np.isclose(probabilities.sum(), 1.0)):
        raise PredictionUnavailable("The model did not return valid class probabilities.")
    bullish = float(probabilities[0, int(np.flatnonzero(classes == 1)[0])])
    bearish = float(probabilities[0, int(np.flatnonzero(classes == 0)[0])])
    label = int(bullish >= 0.50)
    return {"label": label, "direction": "Bullish" if label else "Bearish",
            "probability": bullish if label else bearish,
            "probabilities": {"Bearish": bearish, "Bullish": bullish}}


@st.cache_data(ttl=300, max_entries=24, show_spinner=False)
def _cached_prediction(
    full_frame: pd.DataFrame, ticker: str, monitoring_revision: str, model_version_revision: str,
) -> dict:
    pipeline, metadata, actual_revision = load_active_model()
    if actual_revision != model_version_revision:
        raise PredictionUnavailable("The active model changed during inference. Reload the page.")
    row, input_date = prepare_latest_input(full_frame, ticker, metadata)
    result = infer_from_row(pipeline, row)
    generated = datetime.now(timezone.utc)
    return {**result, "explanation_input": row.iloc[0].to_dict(),
            "scope": prediction_scope(ticker),
            "input_range": input_range(pipeline, row, metadata),
            "model_revision": actual_revision,
            "ticker": ticker, "input_date": input_date.isoformat(),
            "target_date": next_session(input_date, ticker).isoformat(),
            "model_version": metadata["model_version"], "model_type": metadata["model_type"],
            "monitoring_revision": monitoring_revision,
            "generated_at_utc": generated.isoformat(),
            "generated_at_local": generated.astimezone(ZoneInfo(DISPLAY_TIMEZONE)).isoformat(),
            "generation_timezone": DISPLAY_TIMEZONE}


def freshness_status(input_date: date, target_date: date, now: datetime | None = None, ticker: str = "") -> dict:
    instant = datetime.now(timezone.utc) if now is None else now
    if not isinstance(instant, datetime) or instant.tzinfo is None or instant.utcoffset() is None:
        raise PredictionUnavailable("Prediction time must include a timezone.")
    completed = markets.latest_completed_session(markets.market_for(ticker), instant)
    if input_date > completed:
        raise PredictionUnavailable("The latest input session has not completed. No current-session prediction is shown.")
    expired = target_date <= completed
    return {"status": "historical" if expired else "available",
            "freshness": "Historical / outdated" if expired else "Up to date - completed daily data",
            "latest_completed_session": completed.isoformat(),
            "is_stale": input_date < completed, "is_expired": expired}


def predict_monitoring(
    full_frame: pd.DataFrame, ticker: str, monitoring_revision: str,
    quality_report: dict | None = None, now: datetime | None = None,
) -> dict:
    """Return availability, actual forecast dates and freshly checked time status.

    Cached features/probabilities retain their generation time. Freshness is
    recomputed on every call, so a session close can expire a cached forecast.
    """
    try:
        ticker = checked_ticker(ticker)
        if quality_report is not None and (
                not isinstance(quality_report, dict) or quality_report.get("status") == "failed"
                or quality_report.get("blocking_issues")):
            raise PredictionUnavailable("The active monitoring data has a blocking quality failure.")
        if not isinstance(full_frame, pd.DataFrame) or full_frame.empty or "Date" not in full_frame:
            raise PredictionUnavailable("No saved monitoring history with trading dates is available.")
        if len(full_frame) < MIN_HISTORY_SESSIONS:
            raise PredictionUnavailable(
                f"At least {MIN_HISTORY_SESSIONS} consecutive valid sessions are required; "
                f"only {len(full_frame)} saved observations are available."
            )
        # Withhold incomplete observations before any classifier call. The shared
        # feature function performs canonical date/schema validation afterwards.
        input_date = pd.to_datetime(full_frame["Date"], errors="raise").max().date()
        freshness_status(input_date, next_session(input_date, ticker), now, ticker)
        result = _cached_prediction(full_frame, ticker, monitoring_revision, model_revision())
        freshness = freshness_status(date.fromisoformat(result["input_date"]), date.fromisoformat(result["target_date"]),
                                     now, ticker)
        return {**result, **freshness}
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, AttributeError) as error:
        return {"status": "unavailable", "ticker": str(ticker), "reason": str(error)}
