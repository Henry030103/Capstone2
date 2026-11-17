"""Leakage-safe model construction, fixed decisions and saved-row evaluation.

No data collection, final test access or experiment execution occurs on import.
"""

from __future__ import annotations

import time
import warnings

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import RandomForestClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import balanced_accuracy_score, confusion_matrix, f1_score, precision_recall_fscore_support
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from threadpoolctl import threadpool_limits

from config.features import FEATURE_COLUMNS
from config.modeling import CPU_JOBS, SEED
from config.stocks import RESEARCH_STOCKS


def checked_features(features) -> list[str]:
    columns = list(features)
    if not columns or len(set(columns)) != len(columns) or not set(columns) <= set(FEATURE_COLUMNS):
        raise ValueError("Numerical inputs must be a nonempty unique subset of the ten approved Stage 3 features.")
    if columns != [name for name in FEATURE_COLUMNS if name in columns]:
        raise ValueError("Numerical inputs must retain the approved Stage 3 feature order.")
    return columns


def model_inputs(frame: pd.DataFrame, features=FEATURE_COLUMNS) -> pd.DataFrame:
    """Select an explicit allowlist, excluding every target and metadata column."""
    columns = checked_features(features) + ["Ticker"]
    if frame.columns.has_duplicates or any(name not in frame for name in columns):
        raise ValueError("The model input schema is missing or ambiguous.")
    if frame["Ticker"].isna().any() or not set(frame["Ticker"]) <= set(RESEARCH_STOCKS):
        raise ValueError("Unsupported ticker. Predictions support AAPL, MSFT, AMZN, GOOGL and NVDA only.")
    result = frame.loc[:, columns].copy()
    numeric = result[columns[:-1]].to_numpy(dtype=float)
    if np.isinf(numeric).any():
        raise ValueError("Infinite numerical model inputs are invalid.")
    return result


def build_pipeline(model_type: str, parameters: dict, features=FEATURE_COLUMNS) -> Pipeline:
    numeric = checked_features(features)
    preprocessing = ColumnTransformer([
        ("numeric", Pipeline([
            ("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
            ("scaler", StandardScaler()),
        ]), numeric),
        ("ticker", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["Ticker"]),
    ], remainder="drop", verbose_feature_names_out=True)
    if model_type == "LogisticRegression":
        classifier = LogisticRegression(l1_ratio=0.0, solver="lbfgs", max_iter=3000,
                                        random_state=SEED, **parameters)
    elif model_type == "RandomForest":
        classifier = RandomForestClassifier(random_state=SEED, n_jobs=CPU_JOBS, **parameters)
    else:
        raise ValueError(f"Unsupported model type: {model_type}")
    return Pipeline([("preprocessing", preprocessing), ("classifier", classifier)])


def fitted_class_weights(labels, setting) -> dict:
    values, counts = np.unique(np.asarray(labels, dtype=int), return_counts=True)
    if set(values) != {0, 1}:
        raise ValueError("Each training subset must contain both target classes.")
    return {str(int(c)): (float(len(labels) / (2 * n)) if setting == "balanced" else 1.0)
            for c, n in zip(values, counts)}


def fit_pipeline(pipeline: Pipeline, training: pd.DataFrame, features=FEATURE_COLUMNS) -> tuple[Pipeline, dict]:
    inputs = model_inputs(training, features)
    labels = training["Label"].to_numpy(dtype=int)
    weights = fitted_class_weights(labels, pipeline.named_steps["classifier"].class_weight)
    started = time.perf_counter()
    with threadpool_limits(limits=CPU_JOBS), warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("error", ConvergenceWarning)
        pipeline.fit(inputs, labels)
    audit = {"fit_seconds": time.perf_counter() - started, "rows": len(training),
             "effective_class_weights": weights,
             "warnings": [str(w.message) for w in caught]}
    return pipeline, audit


def bullish_probabilities(pipeline, inputs: pd.DataFrame) -> np.ndarray:
    classes = np.asarray(pipeline.classes_)
    if len(classes) != 2 or set(classes.tolist()) != {0, 1}:
        raise ValueError("Saved model must expose Bearish=0 and Bullish=1 probability classes.")
    probabilities = np.asarray(pipeline.predict_proba(inputs), dtype=float)
    if probabilities.shape != (len(inputs), 2) or not np.isfinite(probabilities).all():
        raise ValueError("The model returned invalid probabilities.")
    if ((probabilities < 0) | (probabilities > 1)).any() or not np.allclose(probabilities.sum(axis=1), 1):
        raise ValueError("The model returned probabilities outside the expected range.")
    return probabilities[:, int(np.flatnonzero(classes == 1)[0])]


def threshold_labels(probabilities) -> np.ndarray:
    values = np.asarray(probabilities, dtype=float)
    if not np.isfinite(values).all() or ((values < 0) | (values > 1)).any():
        raise ValueError("Bullish probabilities must be finite values in [0, 1].")
    return (values >= 0.50).astype(int)


def majority_class(training: pd.DataFrame) -> int:
    """Ties deterministically choose Bullish, using training labels only."""
    source = training["Label"]
    if source.empty or source.isna().any() or not source.isin([0, 1]).all():
        raise ValueError("The majority baseline requires nonempty binary training labels.")
    labels = source.to_numpy(dtype=int)
    return int(np.count_nonzero(labels == 1) >= np.count_nonzero(labels == 0))


def previous_direction(rows: pd.DataFrame) -> np.ndarray:
    """Use feature-date return_1d; an exactly flat session predicts Bullish."""
    returns = rows["return_1d"].to_numpy(dtype=float)
    if not np.isfinite(returns).all():
        raise ValueError("The previous-direction baseline requires finite feature-date returns.")
    return (returns >= 0).astype(int)


def classification_metrics(labels, predictions) -> dict:
    truth, predicted = np.asarray(labels, dtype=int), np.asarray(predictions, dtype=int)
    if not len(truth) or len(truth) != len(predicted) or not set(truth) <= {0, 1} or not set(predicted) <= {0, 1}:
        raise ValueError("Evaluation requires matching nonempty binary rows.")
    precision, recall, f1, support = precision_recall_fscore_support(truth, predicted, labels=[0, 1], zero_division=0)
    return {
        "sample_count": len(truth),
        "macro_f1": float(f1_score(truth, predicted, labels=[0, 1], average="macro", zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(truth, predicted)),
        "class_order": ["Bearish (0)", "Bullish (1)"],
        "confusion_matrix_axes": "rows=true, columns=predicted",
        "confusion_matrix": confusion_matrix(truth, predicted, labels=[0, 1]).tolist(),
        "per_class": {name: {"precision": float(precision[i]), "recall": float(recall[i]),
                              "f1": float(f1[i]), "support": int(support[i])}
                      for i, name in enumerate(["Bearish", "Bullish"])},
    }


def evaluation_report(rows: pd.DataFrame, predictions, inference_seconds: float = 0.0) -> dict:
    predicted = np.asarray(predictions)
    return {"overall": classification_metrics(rows["Label"], predicted),
            "per_stock": {ticker: classification_metrics(rows.loc[mask, "Label"], predicted[mask])
                          for ticker in sorted(rows["Ticker"].unique())
                          for mask in [rows["Ticker"].eq(ticker).to_numpy()]},
            "inference_seconds": float(inference_seconds)}


def evaluate_pipeline(pipeline, rows, features=FEATURE_COLUMNS) -> tuple[dict, np.ndarray, np.ndarray]:
    inputs = model_inputs(rows, features)
    started = time.perf_counter()
    probabilities = np.empty(len(rows), dtype=float)
    per_stock_seconds = {}
    for ticker in sorted(rows["Ticker"].unique()):
        mask = rows["Ticker"].eq(ticker).to_numpy()
        stock_start = time.perf_counter()
        probabilities[mask] = bullish_probabilities(pipeline, inputs.loc[mask])
        per_stock_seconds[ticker] = time.perf_counter() - stock_start
    predictions = threshold_labels(probabilities)
    report = evaluation_report(rows, predictions, time.perf_counter() - started)
    for ticker, seconds in per_stock_seconds.items():
        report["per_stock"][ticker]["inference_seconds"] = seconds
    return report, predictions, probabilities


def redundancy_audit(training: pd.DataFrame) -> dict:
    values = training[list(FEATURE_COLUMNS)]
    constants = [name for name in FEATURE_COLUMNS if values[name].nunique(dropna=True) <= 1]
    correlation = values.corr(method="spearman")
    pairs = [{"first": a, "second": b, "spearman": float(correlation.loc[a, b])}
             for i, a in enumerate(FEATURE_COLUMNS) for b in FEATURE_COLUMNS[i + 1:]
             if np.isfinite(correlation.loc[a, b]) and abs(correlation.loc[a, b]) >= 0.90]
    full = [name for name in FEATURE_COLUMNS if name not in constants]
    # A single predeclared ablation: retain the simpler SMA20 distance and the
    # familiar RSI rather than the duplicate, band-width-normalized position.
    remove_bb = any(set((p["first"], p["second"])) in
                    ({"sma20_distance", "bb_position"}, {"rsi14", "bb_position"}) for p in pairs)
    reduced = [name for name in full if name != "bb_position"] if remove_bb else full
    return {"scope": "main training partition only; not a fold selector",
            "constants": constants, "missing_counts": {k: int(v) for k, v in values.isna().sum().items()},
            "spearman_matrix": correlation.to_dict(), "flagged_pairs": pairs,
            "candidate_sets": {"full": full, **({"reduced": reduced} if reduced != full else {})},
            "removal_reason": "Consider only bb_position when flagged against SMA20 distance or RSI14: SMA20 relative distance is simpler to explain; Bollinger position additionally divides by band width. Both need 20 closes. No history/missingness tie-break advantage is claimed.",
            "comparison_rule": "Identical tuned settings and preprocessing; drop only if reduced validation Macro F1 >= full. No feature selection is fitted from main validation or test. Fold tuning uses all ten; no full-training correlation decision enters a fold."}
