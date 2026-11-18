"""Stage 6: training-background SHAP for the existing daily classifier.

This module never fits a research model, downloads prices or evaluates labels.
"""
from __future__ import annotations

import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit
from sklearn.linear_model import LogisticRegression

METHOD_VERSION = "stage6-independent-linear-v1"
BACKGROUND_SIZE = 256
SEED = 42
ATOL = 1e-9
RTOL = 1e-7

LABELS = {
    "return_1d": "One-day return",
    "price_range": "Daily price range / close",
    "volume_change": "Daily volume change",
    "sma5_distance": "Distance from 5-day average",
    "sma20_distance": "Distance from 20-day average",
    "momentum_5d": "Five-day momentum",
    "volatility_10d": "Ten-return volatility",
    "rsi14": "Wilder RSI (14)",
    "macd": "MACD (USD)",
}


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def software_versions():
    return {"python": platform.python_version(), **{
        name: version(name) for name in
        ("shap", "numpy", "pandas", "scipy", "scikit-learn", "streamlit", "plotly")
    }}


def source_reference():
    """Recheck source hashes outside the Streamlit caches."""
    from config.datasets import PROJECT_ROOT
    from src import prediction

    ref = prediction.active_model_reference()
    pipeline, metadata, revision = prediction.load_active_model()
    if revision != ref["revision"]:
        raise ValueError("The model changed during explanation setup; reload the page.")
    if metadata["model_type"] != "LogisticRegression":
        raise ValueError("This explanation method supports the saved Logistic Regression only.")
    model_dir = Path(ref["directory"])
    checks_path = model_dir / "input_checksums.json"
    manifest = json.loads((model_dir / "artifact_manifest.json").read_text(encoding="utf-8"))
    if sha256(checks_path) != manifest["files"]["input_checksums.json"]["sha256"]:
        raise ValueError("The saved training-input checksum record changed.")
    checks = json.loads(checks_path.read_text(encoding="utf-8"))
    root = (PROJECT_ROOT / "data" / "research_derived").resolve()
    stage3 = (root / metadata["stage3_id"]).resolve()
    if not stage3.is_relative_to(root) or stage3 == root:
        raise ValueError("Invalid Stage 3 source directory.")
    train = stage3 / "partitions" / "train.parquet"
    expected = checks["files"]["partitions/train.parquet"]
    actual = sha256(train)
    if actual != expected["sha256"]:
        raise ValueError("Original training partition checksum mismatch; explanation withheld.")
    return {
        "method": METHOD_VERSION, "model_revision": revision,
        "model_version": metadata["model_version"],
        "training_path": str(train), "training_sha256": actual,
        "training_rows": expected["rows"], "stage3_id": metadata["stage3_id"],
        "research_snapshot": metadata["research_snapshot"],
        "input_checksums_sha256": sha256(checks_path),
        "background_size": BACKGROUND_SIZE, "seed": SEED,
        "software_versions": software_versions(),
    }


def select_background(training, columns, size=BACKGROUND_SIZE, seed=SEED):
    if training.empty or training.columns.has_duplicates:
        raise ValueError("The training partition is empty or ambiguous.")
    if training["RowId"].isna().any() or training["RowId"].duplicated().any():
        raise ValueError("Training row identifiers must be present and unique.")
    # Stable hash ranking avoids dependence on input order or random-library versions.
    ranked = sorted(range(len(training)), key=lambda i: (
        hashlib.sha256(f"{seed}:{training.iloc[i]['RowId']}".encode()).hexdigest(),
        str(training.iloc[i]["RowId"]),
    ))[:min(size, len(training))]
    selected = training.iloc[ranked]
    frame = selected.loc[:, columns].reset_index(drop=True)
    if not np.isfinite(frame[columns[:-1]].to_numpy(dtype=float)).all():
        raise ValueError("The selected training features contain unavailable values.")
    return frame, selected["RowId"].astype(str).tolist()


def linear_context(pipeline, metadata, background):
    import shap

    preprocessing = pipeline.named_steps["preprocessing"]
    classifier = pipeline.named_steps["classifier"]
    if not isinstance(classifier, LogisticRegression):
        raise ValueError("A fitted Logistic Regression classifier is required.")
    classes = np.asarray(classifier.classes_).tolist()
    if len(classes) != 2 or set(classes) != {0, 1}:
        raise ValueError("Expected Bearish=0 and Bullish=1 classes.")
    names = list(preprocessing.get_feature_names_out())
    encoder = preprocessing.named_transformers_["ticker"]
    expected = [f"numeric__{name}" for name in metadata["selected_features"]]
    expected += [f"ticker__{name}" for name in encoder.get_feature_names_out(["Ticker"])]
    if names != expected:
        raise ValueError("Transformed feature order does not match the saved schema.")
    transformed = np.asarray(preprocessing.transform(background), dtype=float)
    if transformed.shape[1] != len(names) or not np.isfinite(transformed).all():
        raise ValueError("Invalid transformed background.")
    # Explicit max_samples prevents a second, implicit background subsample.
    masker = shap.maskers.Independent(transformed, max_samples=len(transformed))
    explainer = shap.LinearExplainer(classifier, masker)
    return {"pipeline": pipeline, "metadata": metadata, "names": names,
            "explainer": explainer, "sign": 1 if classes[1] == 1 else -1,
            "background_mean": transformed.mean(axis=0)}


def build_context(reference):
    from src import prediction

    if source_reference() != reference:
        raise ValueError("Explanation sources changed; reload the page.")
    pipeline, metadata, revision = prediction.load_active_model()
    training = pd.read_parquet(reference["training_path"])
    if len(training) != reference["training_rows"]:
        raise ValueError("Unexpected training-partition row count.")
    background, row_ids = select_background(training, metadata["input_columns"])
    context = linear_context(pipeline, metadata, background)
    provenance = {
        **reference, "actual_background_rows": len(background),
        "sampling": "lowest SHA-256(seed:RowId) ranks from original train.parquet",
        "background_row_ids": row_ids,
        "background_records": background.to_dict(orient="records"),
        "transformed_feature_names": context["names"],
        "transformed_background_mean": context["background_mean"].tolist(),
        "output": "Bullish log-odds", "atol": ATOL, "rtol": RTOL,
        "assumption": "interventional SHAP with independent feature masking",
    }
    provenance["background_fingerprint"] = hashlib.sha256(canonical(provenance).encode()).hexdigest()
    context["provenance"] = provenance
    return context


def explain_row(context, row):
    metadata = context["metadata"]
    if len(row) != 1 or list(row.columns) != metadata["input_columns"]:
        raise ValueError("Explanation requires exactly one row in the saved input order.")
    if not isinstance(row.iloc[0]["Ticker"], str) or not row.iloc[0]["Ticker"].strip():
        raise ValueError("The explanation row has no stock identity.")
    if not np.isfinite(row[metadata["selected_features"]].to_numpy(dtype=float)).all():
        raise ValueError("Nonfinite explanation inputs.")
    pipeline = context["pipeline"]
    transformed = np.asarray(pipeline.named_steps["preprocessing"].transform(row), dtype=float)
    explanation = context["explainer"](transformed)
    values = np.asarray(explanation.values, dtype=float)
    if values.shape != transformed.shape:
        raise ValueError("Unexpected SHAP output shape.")
    values = context["sign"] * values[0]
    base = context["sign"] * float(np.asarray(explanation.base_values).reshape(-1)[0])
    score = context["sign"] * float(np.asarray(pipeline.decision_function(row)).reshape(-1)[0])
    classes = np.asarray(pipeline.classes_)
    probability = float(pipeline.predict_proba(row)[0, np.flatnonzero(classes == 1)[0]])
    reconstructed = float(base + values.sum())
    if not np.isfinite(np.r_[values, base, score, probability]).all():
        raise ValueError("Nonfinite explanation result.")
    if not np.isclose(reconstructed, score, atol=ATOL, rtol=RTOL):
        raise ValueError("SHAP contributions do not reconstruct the model score.")
    if not np.isclose(expit(reconstructed), probability, atol=ATOL, rtol=RTOL):
        raise ValueError("SHAP reconstruction does not match Bullish probability.")
    features = []
    for name, value in zip(context["names"], values):
        if name.startswith("numeric__"):
            original = name.removeprefix("numeric__")
            features.append({"feature": original, "name": LABELS.get(original, original),
                             "value": float(row.iloc[0][original]), "contribution": float(value)})
    ticker_value = float(sum(v for n, v in zip(context["names"], values) if n.startswith("ticker__")))
    identity = ("Stock identity (all ticker columns)" if row.iloc[0]["Ticker"] in metadata["supported_tickers"]
                else "Stock identity (not one of the 5 training stocks)")
    features.append({"feature": "Ticker", "name": identity,
                     "value": str(row.iloc[0]["Ticker"]), "contribution": ticker_value})
    if not np.isclose(sum(f["contribution"] for f in features), values.sum(), atol=ATOL, rtol=RTOL):
        raise ValueError("Feature grouping lost a contribution.")
    return {"base_value": base, "score": score, "reconstructed_score": reconstructed,
            "absolute_error": abs(reconstructed - score), "bullish_probability": probability,
            "features": features,
            "transformed_contributions": dict(zip(context["names"], values.tolist()))}


def explain_prediction(context, result):
    if result.get("status") not in ("available", "historical"):
        raise ValueError("No usable daily prediction is available to explain.")
    provenance = context["provenance"]
    if (result.get("model_revision") != provenance["model_revision"] or
            result.get("model_version") != provenance["model_version"]):
        raise ValueError("The displayed prediction uses a different model revision.")
    inputs = result.get("explanation_input", {})
    columns = context["metadata"]["input_columns"]
    if set(inputs) != set(columns) or inputs.get("Ticker") != result.get("ticker"):
        raise ValueError("The prediction's exact input row is missing or mismatched.")
    row = pd.DataFrame([inputs], columns=columns)
    output = explain_row(context, row)
    if not np.isclose(output["bullish_probability"], result["probabilities"]["Bullish"], atol=ATOL, rtol=RTOL):
        raise ValueError("Explanation probability differs from the displayed prediction.")
    return {**output, "ticker": result["ticker"], "input_date": result["input_date"],
            "target_date": result["target_date"], "model_version": result["model_version"],
            "background_fingerprint": provenance["background_fingerprint"]}


def top_features(features, count=6):
    ordered = sorted(features, key=lambda f: (-abs(f["contribution"]), f["feature"]))
    shown = [dict(f) for f in ordered[:count]]
    if len(ordered) > count:
        shown.append({"feature": "Other", "name": "Other features", "value": "See full table",
                      "contribution": float(sum(f["contribution"] for f in ordered[count:]))})
    return shown
