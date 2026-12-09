"""Extension experiment: does the company's sector improve next-trading-day direction?

Separate from the website, the saved model and the frozen research modules. It
re-uses the generalisation experiment exactly (same 100 training stocks, same 50
holdout stocks, same cached clean prices, same split: train on input dates up to
2025-12-30, test on 2026) and changes ONE thing:

* **C - control**: the pilot model, price-and-volume inputs only (the nine saved
  features and the stock identity);
* **D - sector**: the same model with the company's **sector** added as a category.

Exploratory variant (not used for the decision): **D2 - industry** instead of sector.

The sector and industry come from the Yahoo Finance company profile as it is today,
and are static. They are applied to every date of a stock. That is a limitation: a
company that changed sector over the years is labelled with its current one. The
profile is fetched directly (not through the website's profile cache) and stored
only under ``data/experiments/profile_features`` (not committed). Stocks with no
profile are labelled "Unknown" for both models, so both use identical rows.

Both models use the same pipeline (median imputation, scaling, one-hot categories)
and Logistic Regression with C=0.01 and balanced classes.

Decision rule, declared before the experiment was run (see
docs/profile-features-experiment.md): D counts as an improvement only if its
holdout accuracy is at least 1.0 percentage point above C AND the 95% interval of
the difference, from resampling trading dates, excludes zero.
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
import time

import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from config.datasets import DATA_ROOT, PROJECT_ROOT
from config.stocks import RESEARCH_STOCKS
from src import generalisation_test as gen
from src import market_features_experiment as mf
from src import storage

SEED = 42
REPORT = mf.REPORT
EXPERIMENT_DIR = DATA_ROOT / "experiments" / "profile_features"
BASE = mf.BASE
PAUSE_SECONDS = 1.5


def log(message: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


# --------------------------------------------------------------------------- profile data

def fetch_profiles(tickers: list[str]) -> dict[str, dict]:
    """Sector and industry for each ticker (cached on disk, fetched once)."""
    path = EXPERIMENT_DIR / "profiles.json"
    cache = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    for ticker in tickers:
        if ticker in cache:
            continue
        entry = {"Sector": "Unknown", "Industry": "Unknown"}
        for attempt in range(2):
            try:
                info = yf.Ticker(ticker).get_info() or {}
                entry = {"Sector": info.get("sector") or "Unknown", "Industry": info.get("industry") or "Unknown"}
                break
            except Exception as error:  # noqa: BLE001
                log(f"{ticker} attempt {attempt + 1}: {type(error).__name__}")
                time.sleep(2)
        cache[ticker] = entry
        EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(cache, indent=1), encoding="utf-8")
        time.sleep(PAUSE_SECONDS)
    return {t: cache[t] for t in tickers}


def add_profile(rows: pd.DataFrame, profiles: dict[str, dict]) -> pd.DataFrame:
    out = rows.copy()
    out["Sector"] = out["Ticker"].map(lambda t: profiles.get(t, {}).get("Sector", "Unknown"))
    out["Industry"] = out["Ticker"].map(lambda t: profiles.get(t, {}).get("Industry", "Unknown"))
    return out


# --------------------------------------------------------------------------- model

def make_pipeline(categories: list[str]) -> Pipeline:
    """Same settings as the Stage 4 pilot; ``categories`` are one-hot columns (always includes Ticker)."""
    preprocessing = ColumnTransformer([
        ("numeric", Pipeline([("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                              ("scaler", StandardScaler())]), BASE),
        ("categories", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categories),
    ], remainder="drop", verbose_feature_names_out=True)
    classifier = LogisticRegression(l1_ratio=0.0, solver="lbfgs", max_iter=3000, random_state=SEED,
                                    C=0.01, class_weight="balanced")
    return Pipeline([("preprocessing", preprocessing), ("classifier", classifier)])


def fit(rows: pd.DataFrame, categories: list[str]) -> Pipeline:
    pipeline = make_pipeline(categories)
    pipeline.fit(rows.loc[:, [*BASE, *categories]], rows["Label"].to_numpy(dtype=int))
    return pipeline


def predict(pipeline: Pipeline, rows: pd.DataFrame, categories: list[str]) -> np.ndarray:
    classes = np.asarray(pipeline.classes_)
    bullish = pipeline.predict_proba(rows.loc[:, [*BASE, *categories]])[:, int(np.flatnonzero(classes == 1)[0])]
    return (bullish >= 0.50).astype(int)


def compare(name: str, test: pd.DataFrame, models: dict) -> dict:
    truth = test["Label"].to_numpy(dtype=int)
    predictions = {key: predict(model, test, categories) for key, (model, categories) in models.items()}
    predictions["baseline_previous_direction"] = (test["return_1d"].to_numpy(dtype=float) >= 0).astype(int)
    result = {"group": name, "stocks": int(test["Ticker"].nunique()),
              "overall": {key: gen.score(truth, value) for key, value in predictions.items()}}
    control = (predictions["C_control"] == truth).astype(int)
    result["difference_vs_control"] = {
        key: mf.date_bootstrap(test, control, (value == truth).astype(int))
        for key, value in predictions.items() if key.startswith("D")}
    return result


# --------------------------------------------------------------------------- main

def run() -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = PROJECT_ROOT / "reports" / f"profile_features_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    before = gen.protected_hashes()
    earlier = json.loads(REPORT.read_text(encoding="utf-8"))
    training_group, holdout_group = earlier["training_group"], earlier["holdout_group"]
    expected = pd.Timestamp(earlier["design"]["latest_completed_session"])
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(), "seed": SEED,
              "design": {"based_on": str(REPORT.relative_to(PROJECT_ROOT)),
                         "training_stocks": len(training_group), "holdout_stocks": len(holdout_group),
                         "train_last_input": gen.TRAIN_LAST_INPUT.isoformat(),
                         "test_first_input": gen.TEST_FIRST_INPUT.isoformat(), "base_features": BASE,
                         "decision_rule": f"gain >= {mf.MIN_GAIN:.3f} and 95% date-bootstrap interval above zero"}}

    profiles = fetch_profiles(training_group + holdout_group + list(RESEARCH_STOCKS))
    sectors = pd.Series({t: p["Sector"] for t, p in profiles.items()})
    report["profiles"] = {"stocks": len(profiles), "unknown_sector": int((sectors == "Unknown").sum()),
                          "sectors": sectors.value_counts().to_dict(),
                          "industries": int(pd.Series({t: p["Industry"] for t, p in profiles.items()}).nunique())}
    log(f"profiles {report['profiles']}")

    all_rows = {t: gen.labelled_rows(gen.clean_daily(t, expected.date())) for t in training_group + holdout_group}
    train = add_profile(pd.concat([gen.split(all_rows[t])[0] for t in training_group], ignore_index=True), profiles)
    report["training"] = {"rows": int(len(train)), "first_input": str(train["InputDate"].min()),
                          "last_input": str(train["InputDate"].max())}
    variants = {"C_control": ["Ticker"], "D_sector": ["Ticker", "Sector"], "D2_industry_exploratory": ["Ticker", "Industry"]}
    models = {key: (fit(train, categories), categories) for key, categories in variants.items()}
    log("models fitted")

    results = {}
    for name, tickers in {"holdout_stocks_2026": holdout_group, "training_stocks_2026": training_group}.items():
        test = add_profile(pd.concat([gen.split(all_rows[t])[1] for t in tickers], ignore_index=True), profiles)
        results[name] = compare(name, test, models)
        log(f"{name}: " + ", ".join(f"{k}={v['accuracy']:.3f}" for k, v in results[name]["overall"].items()))
    evaluated = []
    for ticker in RESEARCH_STOCKS:
        frame, _ = storage.load_monitoring(ticker)
        evaluated.append(gen.split(gen.labelled_rows(frame))[1])
    results["evaluated_five_2026"] = compare(
        "evaluated_five_2026", add_profile(pd.concat(evaluated, ignore_index=True), profiles), models)
    report["results"] = results
    report["decision"] = mf.decision({"difference_vs_control": {"D_market": results["holdout_stocks_2026"]["difference_vs_control"]["D_sector"]}})

    after = gen.protected_hashes()
    changes = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    report["protected_files"] = {"count": len(before), "unchanged": not changes, "differences": changes[:20]}
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    (output / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    summary = summary_table(results, report["decision"])
    (output / "summary.md").write_text(summary, encoding="utf-8")
    log(f"report: {output}")
    print(summary.encode("ascii", "replace").decode())
    print(json.dumps(report["protected_files"], indent=2))
    return report


def summary_table(results: dict, decision_result: dict) -> str:
    names = {"C_control": "C: control (price and volume only)", "D_sector": "D: + sector",
             "D2_industry_exploratory": "D2: + industry (exploratory)",
             "baseline_previous_direction": "Baseline: same direction as yesterday"}
    lines = ["| Group | Approach | Rows | Accuracy | Macro F1 | Gain vs C (95% interval) |",
             "| --- | --- | ---: | ---: | ---: | --- |"]
    for group, result in results.items():
        for key, label in names.items():
            o = result["overall"][key]
            d = result["difference_vs_control"].get(key)
            gain = "-" if d is None else f"{d['difference'] * 100:+.2f} pts ({d['ci95_low'] * 100:+.2f} to {d['ci95_high'] * 100:+.2f})"
            lines.append(f"| {group} ({result['stocks']} stocks) | {label} | {o['rows']:,} | {o['accuracy']:.3f} | "
                         f"{o['macro_f1']:.3f} | {gain} |")
    verdict = "IMPROVEMENT" if decision_result["improvement"] else "no reliable improvement"
    lines += ["", f"**Decision (declared in advance):** holdout gain {decision_result['holdout_gain'] * 100:+.2f} points, "
              f"95% interval {decision_result['ci95'][0] * 100:+.2f} to {decision_result['ci95'][1] * 100:+.2f}, "
              f"required at least +{mf.MIN_GAIN * 100:.1f} with the interval above zero -> **{verdict}**."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
