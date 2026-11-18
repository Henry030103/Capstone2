"""Generalisation experiment: does the model work on stocks beyond the five evaluated ones?

Separate from the website. It compares, on data the models never saw
(input dates after the locked research period, January 2026 onwards):

* **B – current model**: the unchanged saved Stage 4 Logistic Regression
  applied to other US stocks (their ticker is unknown to it and ignored);
* **C – pilot model**: the same Stage 4 configuration (Logistic Regression,
  C=0.01, balanced classes, the same nine features and preprocessing) trained
  on 100 randomly chosen US stocks using input dates up to 2025-12-30 only;
* **baselines**: "same direction as yesterday" and "always the training
  majority class".

Two random, non-overlapping groups are drawn from the official US directory
(fixed seed, excluding the five evaluated stocks): 100 **training** stocks
(C learns from their pre-2026 history) and 50 **holdout** stocks that C never
sees. All models are scored on both groups in 2026, and on the five evaluated
stocks for reference.

Data is downloaded with the website's provider function and validated with the
same cleaning code, but stored only under ``data/experiments/generalisation``.
The saved model, research data, monitoring data and website are not modified;
their files are hashed before and after.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import json
import random
import time

from filelock import FileLock
import numpy as np
import pandas as pd

from config.datasets import DATA_ROOT, PROJECT_ROOT, RESEARCH_START
from config.stocks import RESEARCH_STOCKS
from src import collection, market_calendar, prediction, storage
from src.features import compute_features
from src.labels import generate_labels
from src.modeling import build_pipeline, classification_metrics
from src.provider import download_history
from src.validation import clean_history

SEED = 42
TRAIN_STOCKS, HOLDOUT_STOCKS = 100, 50
MAX_CANDIDATES = 320
TRAIN_LAST_INPUT = date(2025, 12, 30)    # its target (2025-12-31) stays inside the research period
TEST_FIRST_INPUT = date(2026, 1, 2)      # first session after the locked research period
MIN_TRAIN_ROWS = 250                     # about one year of eligible pre-2026 rows
EXPERIMENT_DIR = DATA_ROOT / "experiments" / "generalisation"
PAUSE_SECONDS = 1.5


def log(message: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


# --------------------------------------------------------------------------- data

def clean_daily(ticker: str, expected: date) -> pd.DataFrame:
    """Cached clean history for one stock (download once, reuse on later runs)."""
    path = EXPERIMENT_DIR / "clean" / f"{ticker}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    lock = FileLock(str(DATA_ROOT / ".provider-download.lock"), timeout=180)   # shared with the website
    with lock:
        raw = download_history(ticker, RESEARCH_START, expected + timedelta(days=1))
    if not isinstance(raw, pd.DataFrame) or raw.empty:
        raise ValueError("empty provider response")
    start = collection.coverage_start(raw, ticker)
    result = clean_history(raw, ticker, start, expected, latest_completed=expected)
    if result.report.get("status") == "failed" or result.report.get("blocking_issues"):
        raise ValueError("blocking validation failure")
    path.parent.mkdir(parents=True, exist_ok=True)
    result.clean.to_parquet(path, index=False)
    time.sleep(PAUSE_SECONDS)
    return result.clean


def labelled_rows(clean: pd.DataFrame) -> pd.DataFrame:
    """Eligible feature rows joined to strict next-session labels (Stage 3 functions)."""
    features = compute_features(clean)
    labels = generate_labels(clean)[["Date", "Ticker", "TargetDate", "Label", "LabelStatus"]]
    rows = features.merge(labels, on=["Date", "Ticker"], how="inner", validate="one_to_one")
    rows = rows[rows["FeatureEligible"] & rows["LabelStatus"].eq("labelled")].copy()
    rows["Label"] = rows["Label"].astype(int)
    rows["InputDate"] = rows["Date"].dt.date
    return rows


def split(rows: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    train = rows[rows["InputDate"] <= TRAIN_LAST_INPUT]
    test = rows[rows["InputDate"] >= TEST_FIRST_INPUT]
    return train, test


# --------------------------------------------------------------------------- scoring

def score(truth, predicted) -> dict:
    truth, predicted = np.asarray(truth, dtype=int), np.asarray(predicted, dtype=int)
    metrics = classification_metrics(truth, predicted)
    return {"rows": int(len(truth)), "accuracy": float((truth == predicted).mean()),
            "macro_f1": metrics["macro_f1"], "balanced_accuracy": metrics["balanced_accuracy"],
            "predicted_bullish_share": float(predicted.mean()), "actual_bullish_share": float(truth.mean())}


def predict(pipeline, rows: pd.DataFrame, features: list[str]) -> np.ndarray:
    inputs = rows.loc[:, [*features, "Ticker"]]
    classes = np.asarray(pipeline.classes_)
    bullish = pipeline.predict_proba(inputs)[:, int(np.flatnonzero(classes == 1)[0])]
    return (bullish >= 0.50).astype(int)


def evaluate_group(name: str, test: pd.DataFrame, current, pilot, features, majority: int) -> dict:
    truth = test["Label"].to_numpy(dtype=int)
    approaches = {
        "B_current_model": predict(current, test, features),
        "C_pilot_model": predict(pilot, test, features),
        "baseline_previous_direction": (test["return_1d"].to_numpy(dtype=float) >= 0).astype(int),
        "baseline_majority": np.full(len(test), majority, dtype=int),
    }
    result = {"group": name, "stocks": int(test["Ticker"].nunique()),
              "overall": {key: score(truth, values) for key, values in approaches.items()}}
    per_stock = {}
    for ticker, stock in test.groupby("Ticker"):
        index = stock.index
        mask = test.index.isin(index)
        if len(set(stock["Label"])) < 2:
            continue
        per_stock[ticker] = {key: classification_metrics(stock["Label"], values[mask])["macro_f1"]
                             for key, values in approaches.items()}
    frame = pd.DataFrame(per_stock).T
    result["per_stock_macro_f1"] = {
        key: {"median": float(frame[key].median()), "p25": float(frame[key].quantile(.25)),
              "p75": float(frame[key].quantile(.75))} for key in frame.columns} if not frame.empty else {}
    if not frame.empty:
        base = frame["baseline_previous_direction"]
        result["share_of_stocks_beating_previous_direction"] = {
            "B_current_model": float((frame["B_current_model"] > base).mean()),
            "C_pilot_model": float((frame["C_pilot_model"] > base).mean())}
    return result


# --------------------------------------------------------------------------- protection

def protected_hashes() -> dict:
    roots = [DATA_ROOT / name for name in ("raw", "processed", "research_derived", "monitoring", "history")]
    roots.append(PROJECT_ROOT / "models")
    from src.explanations import sha256
    return {str(p.relative_to(PROJECT_ROOT)): sha256(p) for root in roots if root.exists()
            for p in sorted(root.rglob("*")) if p.is_file() and not p.name.endswith(".lock")}


# --------------------------------------------------------------------------- main

def run(train_n: int = TRAIN_STOCKS, holdout_n: int = HOLDOUT_STOCKS) -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = PROJECT_ROOT / "reports" / f"generalisation_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    before = protected_hashes()
    expected = market_calendar.latest_completed_session()
    current, metadata, revision = prediction.load_active_model()
    features = list(metadata["selected_features"])
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(), "seed": SEED,
              "design": {"train_stocks": train_n, "holdout_stocks": holdout_n,
                         "train_last_input": TRAIN_LAST_INPUT.isoformat(), "test_first_input": TEST_FIRST_INPUT.isoformat(),
                         "latest_completed_session": expected.isoformat(),
                         "pilot_configuration": "Stage 4 build_pipeline LogisticRegression C=0.01, balanced, same features",
                         "features": features, "current_model_version": metadata["model_version"]},
              "rejected": {}}

    from src import universe
    directory, info = universe.directory()
    candidates = sorted(set(directory["ticker"]) - set(RESEARCH_STOCKS))
    random.Random(SEED).shuffle(candidates)
    accepted: list[tuple[str, pd.DataFrame]] = []
    for ticker in candidates[:MAX_CANDIDATES]:
        if len(accepted) >= train_n + holdout_n:
            break
        try:
            rows = labelled_rows(clean_daily(ticker, expected))
            train, test = split(rows)
            if len(train) < MIN_TRAIN_ROWS:
                raise ValueError(f"only {len(train)} eligible pre-2026 rows")
            if len(test) < 100:
                raise ValueError(f"only {len(test)} eligible 2026 rows")
            accepted.append((ticker, rows))
            log(f"accepted {ticker} ({len(accepted)}/{train_n + holdout_n}) train={len(train)} test={len(test)}")
        except Exception as error:  # noqa: BLE001 - a rejected stock is recorded and replaced
            report["rejected"][ticker] = f"{type(error).__name__}: {error}"[:200]
            log(f"rejected {ticker}: {report['rejected'][ticker]}")
    if len(accepted) < train_n + holdout_n:
        log(f"WARNING: only {len(accepted)} stocks accepted")
    training_group = [t for t, _ in accepted[:train_n]]
    holdout_group = [t for t, _ in accepted[train_n:]]
    report["directory"] = {"source": info.get("source"), "copy": info.get("copy"), "rows": info.get("rows")}
    report["training_group"], report["holdout_group"] = training_group, holdout_group
    all_rows = {t: r for t, r in accepted}

    train_rows = pd.concat([split(all_rows[t])[0] for t in training_group], ignore_index=True)
    pilot = build_pipeline("LogisticRegression", {"C": 0.01, "class_weight": "balanced"}, features)
    pilot.fit(train_rows.loc[:, [*features, "Ticker"]], train_rows["Label"].to_numpy(dtype=int))
    majority = int(train_rows["Label"].mean() >= 0.5)
    report["pilot_training"] = {"rows": len(train_rows), "stocks": len(training_group),
                                "first_input": str(train_rows["InputDate"].min()),
                                "last_input": str(train_rows["InputDate"].max()),
                                "bullish_share": float(train_rows["Label"].mean())}

    groups = {"training_stocks_2026": training_group, "holdout_stocks_2026": holdout_group}
    results = {}
    for name, tickers in groups.items():
        test = pd.concat([split(all_rows[t])[1] for t in tickers], ignore_index=True)
        results[name] = evaluate_group(name, test, current, pilot, features, majority)
    evaluated = []
    for ticker in RESEARCH_STOCKS:
        frame, _ = storage.load_monitoring(ticker)
        evaluated.append(split(labelled_rows(frame))[1])
    results["evaluated_five_2026"] = evaluate_group("evaluated_five_2026", pd.concat(evaluated, ignore_index=True),
                                                    current, pilot, features, majority)
    report["results"] = results

    after = protected_hashes()
    changes = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    report["protected_files"] = {"count": len(before), "unchanged": not changes, "differences": changes[:20]}
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    (output / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    summary = summary_table(results)
    (output / "summary.md").write_text(summary, encoding="utf-8")
    log(f"report: {output}")
    print(summary)
    print(json.dumps(report["protected_files"], indent=2))
    return report


def summary_table(results: dict) -> str:
    names = {"B_current_model": "B: current model", "C_pilot_model": "C: pilot model (trained on 100 stocks)",
             "baseline_previous_direction": "Baseline: same direction as yesterday",
             "baseline_majority": "Baseline: always majority class"}
    lines = ["| Group | Approach | Rows | Accuracy | Macro F1 | Balanced acc. | Median stock Macro F1 |",
             "| --- | --- | ---: | ---: | ---: | ---: | ---: |"]
    for group, result in results.items():
        for key, label in names.items():
            o = result["overall"][key]
            median = result["per_stock_macro_f1"].get(key, {}).get("median")
            lines.append(f"| {group} ({result['stocks']} stocks) | {label} | {o['rows']:,} | {o['accuracy']:.3f} | "
                         f"{o['macro_f1']:.3f} | {o['balanced_accuracy']:.3f} | "
                         f"{'—' if median is None else f'{median:.3f}'} |")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--train", type=int, default=TRAIN_STOCKS)
    parser.add_argument("--holdout", type=int, default=HOLDOUT_STOCKS)
    arguments = parser.parse_args(argv)
    run(arguments.train, arguments.holdout)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
