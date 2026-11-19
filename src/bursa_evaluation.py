"""Bursa Malaysia test: do the US-built direction and risk signals work on Bursa stocks?

The design and rules are fixed in ``config/bursa_evaluation.py`` (committed
before this was run). Run ``python -m src.bursa_evaluation``.

Data is downloaded with the website's provider function and cleaned with the
same market-aware rules the website uses, but stored only under
``data/experiments/bursa``. The saved model, research data, monitoring data
and website are not modified; their files are hashed before and after.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
import random
import time

from filelock import FileLock
import numpy as np
import pandas as pd

from config import bursa_evaluation as design
from config import risk_model
from config.datasets import DATA_ROOT, PROJECT_ROOT, RESEARCH_START
from src import collection, market_data, markets, prediction
from src.generalisation_test import predict, protected_hashes, score as direction_score
from src.provider import download_history
from src.risk import rolling_estimates
from src.risk_evaluation import level, score as risk_score, window

EXPERIMENT_DIR = DATA_ROOT / "experiments" / "bursa"
SNAPSHOT = PROJECT_ROOT / "reference" / "bursa_stocks.csv"
PAUSE_SECONDS = 1.5


def log(message: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


def clean_daily(ticker: str, expected) -> pd.DataFrame:
    """Cached clean history for one Bursa stock (download once, reuse on later runs)."""
    path = EXPERIMENT_DIR / "clean" / f"{ticker}.parquet"
    if path.exists():
        return pd.read_parquet(path)
    symbol = markets.provider_symbol(ticker)
    with FileLock(str(DATA_ROOT / ".provider-download.lock"), timeout=180):   # shared with the website
        raw = download_history(symbol, RESEARCH_START, expected + timedelta(days=1))
    if not isinstance(raw, pd.DataFrame) or raw.empty:
        raise ValueError("empty provider response")
    raw = raw.rename(columns={symbol: ticker})
    start = collection.coverage_start(raw, ticker)
    result = market_data.clean_history(raw, ticker, start, expected, latest_completed=expected)
    if result.report.get("status") == "failed" or result.report.get("blocking_issues"):
        raise ValueError("blocking validation failure")
    path.parent.mkdir(parents=True, exist_ok=True)
    result.clean.to_parquet(path, index=False)
    time.sleep(PAUSE_SECONDS)
    return result.clean


def labelled_rows(clean: pd.DataFrame) -> pd.DataFrame:
    features = market_data.compute_features(clean)
    labels = market_data.generate_labels(clean)[["Date", "Ticker", "TargetDate", "Label", "LabelStatus"]]
    rows = features.merge(labels, on=["Date", "Ticker"], how="inner", validate="one_to_one")
    rows = rows[rows["FeatureEligible"] & rows["LabelStatus"].eq("labelled")].copy()
    rows["Label"] = rows["Label"].astype(int)
    rows["InputDate"] = rows["Date"].dt.date
    return rows


def direction_results(rows: pd.DataFrame, model, features: list[str], majority: int) -> dict:
    test = rows[rows["InputDate"] >= design.DIRECTION_TEST_FIRST_INPUT]
    truth = test["Label"].to_numpy(dtype=int)
    approaches = {
        "current_model": predict(model, test, features),
        "baseline_previous_direction": (test["return_1d"].to_numpy(dtype=float) >= 0).astype(int),
        "baseline_majority": np.full(len(test), majority, dtype=int),
    }
    result = {"stocks": int(test["Ticker"].nunique()),
              "overall": {key: direction_score(truth, values) for key, values in approaches.items()}}
    model_accuracy = result["overall"]["current_model"]["accuracy"]
    baseline_accuracy = result["overall"]["baseline_previous_direction"]["accuracy"]
    result["beats_previous_direction_baseline"] = bool(model_accuracy > baseline_accuracy)
    return result


def risk_results(frames: list[pd.DataFrame], cutoffs, majority_level: int) -> dict:
    data = pd.concat(frames, ignore_index=True)
    main = window(data, design.RISK_TEST_START, design.RISK_TEST_END)
    confirm = data[data["Date"] >= design.RISK_CONFIRM_START].dropna(subset=["expected", "realised"])
    return {"test_2024_07_to_2025_12": risk_score(main, cutoffs, majority_level),
            "confirm_2026": risk_score(confirm, cutoffs, majority_level)}


def reliability(result: dict) -> str:
    for label, (corr, acc) in risk_model.RELIABILITY_RULE.items():
        if result["correlation_log"] >= corr and result["level_accuracy"] >= acc:
            return label
    return "Low"


def run() -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = PROJECT_ROOT / "reports" / f"bursa_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    before = protected_hashes()
    expected = markets.latest_completed_session(markets.MY)
    model, metadata, _ = prediction.load_active_model()
    features = list(metadata["selected_features"])
    snapshot = pd.read_csv(SNAPSHOT, dtype=str, keep_default_na=False)
    snapshot["rank"] = snapshot["rank"].astype(int)
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(), "seed": design.SEED,
              "latest_completed_session": expected.isoformat(), "model_version": metadata["model_version"],
              "risk_cutoffs": list(risk_model.LEVEL_CUTOFFS), "snapshot_rows": len(snapshot), "rejected": {}}

    def accept(ticker: str) -> pd.DataFrame | None:
        try:
            clean = clean_daily(ticker, expected)
            rows = labelled_rows(clean)
            test_rows = int((rows["InputDate"] >= design.DIRECTION_TEST_FIRST_INPUT).sum())
            if test_rows < design.MIN_DIRECTION_TEST_ROWS:
                raise ValueError(f"only {test_rows} eligible 2026 rows")
            return clean
        except Exception as error:  # noqa: BLE001 - a rejected stock is recorded
            report["rejected"][ticker] = f"{type(error).__name__}: {error}"[:200]
            log(f"rejected {ticker}: {report['rejected'][ticker]}")
            return None

    candidates = sorted(snapshot["ticker"])
    random.Random(design.SEED).shuffle(candidates)
    random_group: dict[str, pd.DataFrame] = {}
    for ticker in candidates[:design.MAX_CANDIDATES]:
        if len(random_group) >= design.RANDOM_STOCKS:
            break
        clean = accept(ticker)
        if clean is not None:
            random_group[ticker] = clean
            log(f"random_50: accepted {ticker} ({len(random_group)}/{design.RANDOM_STOCKS})")
    top_group: dict[str, pd.DataFrame] = {}
    for ticker in snapshot.sort_values("rank")["ticker"].head(design.TOP_STOCKS):
        clean = random_group.get(ticker)
        clean = clean if clean is not None else accept(ticker)
        if clean is not None:
            top_group[ticker] = clean
            log(f"top_100: accepted {ticker} ({len(top_group)})")
    report["groups"] = {"random_50": sorted(random_group), "top_100": sorted(top_group)}

    cutoffs = list(risk_model.LEVEL_CUTOFFS)
    results = {}
    for name, group in (("random_50", random_group), ("top_100", top_group)):
        rows = pd.concat([labelled_rows(clean) for clean in group.values()], ignore_index=True)
        before_test = rows[rows["InputDate"] < design.DIRECTION_TEST_FIRST_INPUT]
        majority = int(before_test["Label"].mean() >= 0.5)
        estimates = []
        for ticker, clean in group.items():
            frame = rolling_estimates(clean)
            frame["Ticker"] = ticker
            estimates.append(frame)
        history = pd.concat(estimates, ignore_index=True)
        calibration = history[history["Date"] < design.RISK_TEST_START].dropna(subset=["realised"])
        majority_level = int(np.bincount(level(calibration["realised"].to_numpy(), cutoffs), minlength=3).argmax())
        risk = risk_results(estimates, cutoffs, majority_level)
        results[name] = {"direction_2026": direction_results(rows, model, features, majority),
                         "risk": risk,
                         "risk_reliability_main_test": reliability(risk["test_2024_07_to_2025_12"]),
                         "risk_reliability_confirmation": reliability(risk["confirm_2026"])}
    report["results"] = results
    after = protected_hashes()
    changes = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    report["protected_files"] = {"count": len(before), "unchanged": not changes, "differences": changes[:20]}
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    (output / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    log(f"report: {output}")
    for name, result in results.items():
        d = result["direction_2026"]["overall"]
        r = result["risk"]["test_2024_07_to_2025_12"]
        c = result["risk"]["confirm_2026"]
        print(f"{name}: direction accuracy {d['current_model']['accuracy']:.3f} (baseline "
              f"{d['baseline_previous_direction']['accuracy']:.3f}, majority {d['baseline_majority']['accuracy']:.3f}), "
              f"macro F1 {d['current_model']['macro_f1']:.3f}, rows {d['current_model']['rows']:,} | risk corr "
              f"{r['correlation_log']:.2f}, level acc {r['level_accuracy']:.3f} -> {result['risk_reliability_main_test']}; "
              f"2026 corr {c['correlation_log']:.2f}, acc {c['level_accuracy']:.3f} -> {result['risk_reliability_confirmation']}")
    print(json.dumps(report["protected_files"], indent=2))
    return report


if __name__ == "__main__":
    run()
