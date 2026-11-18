"""Confidence check: is the current model more accurate when it is more confident?

Reuses the stocks and cached clean data from the latest generalisation
experiment (no downloads, no model or website changes). For every 2026 input
day, the unchanged saved model gives P(Bullish); confidence is the probability
of the predicted direction, max(p, 1 - p).

To avoid fitting a pattern to noise, confidence bands are *explored* on the
100 training-group stocks and *confirmed* on the 50 holdout stocks and on the
five evaluated stocks.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np
import pandas as pd

from config.datasets import PROJECT_ROOT
from config.stocks import RESEARCH_STOCKS
from src import prediction, storage
from src.generalisation_test import EXPERIMENT_DIR, labelled_rows, split

BANDS = [(0.50, 0.51), (0.51, 0.52), (0.52, 0.53), (0.53, 0.55), (0.55, 0.60), (0.60, 1.01)]
THRESHOLDS = [0.51, 0.52, 0.53, 0.55, 0.60]


def latest_report() -> Path:
    reports = sorted((PROJECT_ROOT / "reports").glob("generalisation_*/report.json"))
    if not reports:
        raise FileNotFoundError("Run python -m src.generalisation_test first.")
    return reports[-1]


def test_rows(tickers: list[str], *, evaluated: bool = False) -> pd.DataFrame:
    frames = []
    for ticker in tickers:
        clean = storage.load_monitoring(ticker)[0] if evaluated else pd.read_parquet(
            EXPERIMENT_DIR / "clean" / f"{ticker}.parquet")
        frames.append(split(labelled_rows(clean))[1])
    return pd.concat(frames, ignore_index=True)


def scored(rows: pd.DataFrame, pipeline, features: list[str]) -> pd.DataFrame:
    classes = np.asarray(pipeline.classes_)
    bullish = pipeline.predict_proba(rows.loc[:, [*features, "Ticker"]])[:, int(np.flatnonzero(classes == 1)[0])]
    out = pd.DataFrame({"Ticker": rows["Ticker"].to_numpy(), "p_bullish": bullish,
                        "label": rows["Label"].to_numpy(dtype=int),
                        "baseline": (rows["return_1d"].to_numpy(dtype=float) >= 0).astype(int)})
    out["predicted"] = (out["p_bullish"] >= 0.5).astype(int)
    out["confidence"] = np.maximum(out["p_bullish"], 1 - out["p_bullish"])
    out["correct"] = out["predicted"] == out["label"]
    out["baseline_correct"] = out["baseline"] == out["label"]
    return out


def band_table(frame: pd.DataFrame) -> list[dict]:
    rows = []
    for low, high in BANDS:
        part = frame[(frame["confidence"] >= low) & (frame["confidence"] < high)]
        rows.append({"band": f"{low:.0%}-{min(high, 1):.0%}" if high <= 1 else f">={low:.0%}", "rows": len(part),
                     "share_of_rows": len(part) / len(frame),
                     "accuracy": float(part["correct"].mean()) if len(part) else None,
                     "baseline_accuracy": float(part["baseline_correct"].mean()) if len(part) else None})
    return rows


def threshold_table(frame: pd.DataFrame) -> list[dict]:
    rows = []
    for threshold in THRESHOLDS:
        part = frame[frame["confidence"] >= threshold]
        rows.append({"threshold": threshold, "rows": len(part), "share_of_rows": len(part) / len(frame),
                     "accuracy": float(part["correct"].mean()) if len(part) else None})
    return rows


def main() -> int:
    source = latest_report()
    design = json.loads(source.read_text(encoding="utf-8"))
    pipeline, metadata, _ = prediction.load_active_model()
    features = list(metadata["selected_features"])
    groups = {
        "explore_training_100": test_rows(design["training_group"]),
        "confirm_holdout_50": test_rows(design["holdout_group"]),
        "confirm_evaluated_5": test_rows(list(RESEARCH_STOCKS), evaluated=True),
    }
    report = {"created_at_utc": datetime.now(timezone.utc).isoformat(), "source_experiment": str(source.parent.name),
              "model_version": metadata["model_version"], "groups": {}}
    for name, rows in groups.items():
        frame = scored(rows, pipeline, features)
        quantiles = frame["confidence"].quantile([0.5, 0.9, 0.99]).to_dict()
        report["groups"][name] = {
            "rows": len(frame), "overall_accuracy": float(frame["correct"].mean()),
            "confidence_median": quantiles[0.5], "confidence_p90": quantiles[0.9], "confidence_p99": quantiles[0.99],
            "confidence_max": float(frame["confidence"].max()),
            "correlation_confidence_correct": float(np.corrcoef(frame["confidence"], frame["correct"])[0, 1]),
            "bands": band_table(frame), "thresholds": threshold_table(frame)}
    output = source.parent / "confidence_check.json"
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, result in report["groups"].items():
        print(f"\n== {name}: {result['rows']:,} rows · overall accuracy {result['overall_accuracy']:.3f} · "
              f"confidence median {result['confidence_median']:.3f}, 90th pct {result['confidence_p90']:.3f}, "
              f"max {result['confidence_max']:.3f} · corr(conf, correct) {result['correlation_confidence_correct']:+.3f}")
        print("   band         rows   share   accuracy   baseline")
        for band in result["bands"]:
            acc = "—" if band["accuracy"] is None else f"{band['accuracy']:.3f}"
            base = "—" if band["baseline_accuracy"] is None else f"{band['baseline_accuracy']:.3f}"
            print(f"   {band['band']:<10} {band['rows']:>6,} {band['share_of_rows']:>7.1%}   {acc:>8}   {base:>8}")
    print(f"\nSaved: {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
