"""Formal evaluation of the risk outlook (expected daily move over the next 20 sessions).

Two steps, run in order:

``calibrate``
    Uses only the 100 training-group stocks from the generalisation experiment
    and input dates up to 2024-07-11 (the Stage 3 training end). It proposes
    Low/Medium/High cut-offs as the terciles of the expected daily move, rounded
    to 0.25 percentage points. They are then copied into ``config/risk_model.py``.

``evaluate``
    Applies the frozen estimator and cut-offs. The main test period is input dates
    2024-07-12 to the last date whose 20-session future ends by 2025-12-31 (the
    same span as the locked direction test). January–November 2026 confirms it.
    Groups: 50 holdout stocks (main), 100 training stocks and the five evaluated
    stocks. Measures: correlation of log expected vs log realised move, median
    error, share within ±50%, three-level accuracy against chance and two
    baselines, and the pre-declared reliability label.

Uses cached data only. No model, website or research file is changed.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import json

import numpy as np
import pandas as pd

from config import risk_model
from config.datasets import PROJECT_ROOT
from config.stocks import RESEARCH_STOCKS
from src import storage
from src.generalisation_test import EXPERIMENT_DIR, protected_hashes
from src.risk import rolling_estimates

CALIBRATION_END = date(2024, 7, 11)
TEST_START, TEST_END = date(2024, 7, 12), date(2025, 12, 31)
CONFIRM_START = date(2026, 1, 2)


def experiment_report() -> dict:
    reports = sorted((PROJECT_ROOT / "reports").glob("generalisation_*/report.json"))
    return json.loads(reports[-1].read_text(encoding="utf-8")), reports[-1].parent


def estimates(ticker: str, evaluated: bool = False) -> pd.DataFrame:
    clean = storage.load_monitoring(ticker)[0] if evaluated else pd.read_parquet(
        EXPERIMENT_DIR / "clean" / f"{ticker}.parquet")
    frame = rolling_estimates(clean)
    frame["Ticker"] = ticker
    return frame


def window(frame: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Rows with input date in [start, end] whose full 20-session future lies within the period."""
    rows = frame[(frame["Date"] >= start) & (frame["Date"] <= end)].dropna(subset=["expected", "realised"])
    last_valid = {}
    for ticker, stock in frame.groupby("Ticker"):
        dates = list(stock["Date"])
        valid = [d for i, d in enumerate(dates) if i + risk_model.HORIZON_SESSIONS < len(dates)
                 and dates[i + risk_model.HORIZON_SESSIONS] <= end]
        last_valid[ticker] = max(valid) if valid else start
    return rows[rows.apply(lambda r: r["Date"] <= last_valid[r["Ticker"]], axis=1)]


def calibrate() -> dict:
    report, _ = experiment_report()
    frames = pd.concat([estimates(t) for t in report["training_group"]], ignore_index=True)
    training = frames[frames["Date"] <= CALIBRATION_END].dropna(subset=["expected"])
    low, high = np.quantile(training["expected"], [1 / 3, 2 / 3])
    proposal = {"rows": len(training), "stocks": training["Ticker"].nunique(),
                "tercile_low": float(low), "tercile_high": float(high),
                "proposed_cutoffs": [round(low * 4) / 4, round(high * 4) / 4]}
    print(json.dumps(proposal, indent=2))
    return proposal


def level(values: np.ndarray, cutoffs) -> np.ndarray:
    return np.digitize(values, cutoffs)          # 0 Low, 1 Medium, 2 High


def score(rows: pd.DataFrame, cutoffs, majority_level: int) -> dict:
    expected, realised = rows["expected"].to_numpy(), rows["realised"].to_numpy()
    usual = rows["usual"].to_numpy()
    truth, predicted = level(realised, cutoffs), level(expected, cutoffs)
    long_run = level(np.where(np.isfinite(usual), usual, expected), cutoffs)
    # Log measures are undefined when a stock did not move at all over a 20-session window
    # (e.g. suspended or very thinly traded). Those rows are excluded from log measures only
    # and counted; the rank correlation and level accuracy use every row.
    positive = (expected > 0) & (realised > 0)
    ratio = np.abs(np.log(expected[positive] / realised[positive]))
    return {
        "rows": int(len(rows)), "stocks": int(rows["Ticker"].nunique()),
        "zero_movement_rows_excluded_from_log_measures": int((~positive).sum()),
        "correlation_log": float(np.corrcoef(np.log(expected[positive]), np.log(realised[positive]))[0, 1]),
        "correlation_rank_all_rows": float(pd.Series(expected).corr(pd.Series(realised), method="spearman")),
        "median_abs_error_pct_points": float(np.median(np.abs(expected - realised))),
        "median_relative_error": float(np.median(np.abs(expected[positive] - realised[positive]) / realised[positive])),
        "within_50_percent": float(np.mean(ratio < np.log(1.5))),
        "level_accuracy": float(np.mean(truth == predicted)),
        "level_accuracy_chance": 1 / 3,
        "level_accuracy_always_majority": float(np.mean(truth == majority_level)),
        "level_accuracy_long_run_usual": float(np.mean(truth == long_run)),
        "actual_level_shares": (np.bincount(truth, minlength=3) / len(truth)).tolist(),
        "high_precision": float(np.mean(truth[predicted == 2] == 2)) if np.any(predicted == 2) else None,
        "high_recall": float(np.mean(predicted[truth == 2] == 2)) if np.any(truth == 2) else None,
    }


def reliability(result: dict) -> str:
    for label, (corr, acc) in risk_model.RELIABILITY_RULE.items():
        if result["correlation_log"] >= corr and result["level_accuracy"] >= acc:
            return label
    return "Low"


def evaluate() -> dict:
    if risk_model.LEVEL_CUTOFFS is None:
        raise SystemExit("Run calibrate first and freeze LEVEL_CUTOFFS in config/risk_model.py.")
    cutoffs = list(risk_model.LEVEL_CUTOFFS)
    report, folder = experiment_report()
    before = protected_hashes()
    groups = {"holdout_50": [estimates(t) for t in report["holdout_group"]],
              "training_100": [estimates(t) for t in report["training_group"]],
              "evaluated_5": [estimates(t, evaluated=True) for t in RESEARCH_STOCKS]}
    calibration = pd.concat(groups["training_100"], ignore_index=True)
    calibration = calibration[calibration["Date"] <= CALIBRATION_END].dropna(subset=["realised"])
    majority_level = int(np.bincount(level(calibration["realised"].to_numpy(), cutoffs), minlength=3).argmax())
    results = {}
    for name, frames in groups.items():
        data = pd.concat(frames, ignore_index=True)
        test = window(data, TEST_START, TEST_END)
        confirm = data[data["Date"] >= CONFIRM_START].dropna(subset=["expected", "realised"])
        results[name] = {"test_2024_07_to_2025_12": score(test, cutoffs, majority_level),
                         "confirm_2026": score(confirm, cutoffs, majority_level)}
    label = reliability(results["holdout_50"]["test_2024_07_to_2025_12"])
    confirm_label = reliability(results["holdout_50"]["confirm_2026"])
    after = protected_hashes()
    changes = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    output = {"created_at_utc": datetime.now(timezone.utc).isoformat(), "cutoffs": cutoffs,
              "majority_level": majority_level, "horizon_sessions": risk_model.HORIZON_SESSIONS,
              "estimator": f"std of last {risk_model.RECENT_SESSIONS} daily returns",
              "reliability_rule": risk_model.RELIABILITY_RULE, "reliability_main_test": label,
              "reliability_confirmation": confirm_label, "results": results,
              "protected_files": {"count": len(before), "unchanged": not changes}}
    path = folder / "risk_evaluation.json"
    path.write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps({k: output[k] for k in ("cutoffs", "reliability_main_test", "reliability_confirmation",
                                              "protected_files")}, indent=2))
    for name, periods in results.items():
        for period, r in periods.items():
            print(f"{name:13} {period:24} rows={r['rows']:6,} corr={r['correlation_log']:.2f} "
                  f"within±50%={r['within_50_percent']:.0%} level acc={r['level_accuracy']:.0%} "
                  f"(chance 33%, majority {r['level_accuracy_always_majority']:.0%}, long-run {r['level_accuracy_long_run_usual']:.0%}) "
                  f"High precision={r['high_precision'] if r['high_precision'] is None else round(r['high_precision'], 2)}")
    print(f"Saved: {path}")
    return output


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Risk outlook evaluation")
    parser.add_argument("command", choices=["calibrate", "evaluate"])
    arguments = parser.parse_args(argv)
    calibrate() if arguments.command == "calibrate" else evaluate()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
