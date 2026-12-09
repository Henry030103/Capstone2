"""Extension experiment: do market-wide inputs improve next-trading-day direction?

Separate from the website, the saved model and the frozen research modules. It
re-uses the generalisation experiment exactly (same 100 training stocks, same 50
holdout stocks, same cached clean prices, same split: train on input dates up to
2025-12-30, test on 2026) and changes ONE thing:

* **C - control**: the pilot model, price-and-volume inputs only (the nine saved
  features and the stock identity). It must reproduce the earlier pilot result.
* **D - market**: the same model with six market-wide inputs added.

Market inputs (all known at the close of the input date, so no look-ahead):

* ``mkt_return_1d``, ``mkt_return_5d``: S&P 500 (^GSPC) return over 1 and 5 sessions;
* ``rel_return_1d``: the stock's one-day return minus ``mkt_return_1d``;
* ``vix_level``, ``vix_change_1d``: the VIX (^VIX) close and its one-day change;
* ``yield_change_1d``: one-day change in the 10-year Treasury yield (^TNX, percentage points).

Both models use the same pipeline (median imputation, scaling, stock identity
one-hot) and Logistic Regression with C=0.01 and balanced classes. Rows without
market data are dropped for BOTH models, so both are scored on identical rows.

Decision rule, declared before the experiment was run (see
docs/market-features-experiment.md): D counts as an improvement only if its
holdout accuracy is at least 1.0 percentage point above C AND the 95% interval of
the difference, from resampling trading dates, excludes zero. Anything else is
reported as no reliable improvement. Feature-group variants (index only, VIX only,
yield only) are exploratory and are not used for the decision.

The data is stored only under ``data/experiments/market_features`` (not committed).
The saved model, research data, monitoring data and website are hashed before and
after the run and must be unchanged.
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

from config.datasets import DATA_ROOT, PROJECT_ROOT, RESEARCH_START
from config.stocks import RESEARCH_STOCKS
from src import generalisation_test as gen
from src import storage

SEED = 42
REPORT = PROJECT_ROOT / "reports" / "generalisation_20261118T150706Z" / "report.json"
EXPERIMENT_DIR = DATA_ROOT / "experiments" / "market_features"
SERIES = {"^GSPC": "sp500", "^VIX": "vix", "^TNX": "yield10"}
BASE = ["return_1d", "price_range", "volume_change", "sma5_distance", "sma20_distance",
        "momentum_5d", "volatility_10d", "rsi14", "macd"]
INDEX = ["mkt_return_1d", "mkt_return_5d", "rel_return_1d"]
VIX = ["vix_level", "vix_change_1d"]
YIELD = ["yield_change_1d"]
MARKET = INDEX + VIX + YIELD
MIN_GAIN = 0.010
BOOTSTRAPS = 2000


def log(message: str) -> None:
    print(f"[{datetime.now():%H:%M:%S}] {message}", flush=True)


# --------------------------------------------------------------------------- market data

def download_market(end: pd.Timestamp) -> pd.DataFrame:
    """Daily closes for the three market series (cached); one row per date."""
    path = EXPERIMENT_DIR / "market_closes.parquet"
    if path.exists():
        cached = pd.read_parquet(path)
        if pd.Timestamp(cached["Date"].max()) >= end - pd.Timedelta(days=4):
            return cached
    frames = {}
    for symbol, name in SERIES.items():
        for attempt in range(3):
            try:
                raw = yf.download(symbol, start=RESEARCH_START.isoformat(),
                                  end=(end + pd.Timedelta(days=2)).date().isoformat(), interval="1d",
                                  auto_adjust=False, progress=False, threads=False, timeout=30,
                                  multi_level_index=False)
                if raw is not None and not raw.empty:
                    break
            except Exception as error:  # noqa: BLE001
                log(f"{symbol} attempt {attempt + 1} failed: {error}")
            time.sleep(2 * (attempt + 1))
        else:
            raise RuntimeError(f"could not download {symbol}")
        close = raw["Close"].astype(float)
        close.index = pd.to_datetime(close.index).tz_localize(None).normalize()
        frames[name] = close
        time.sleep(1.5)
    table = pd.DataFrame(frames).sort_index().rename_axis("Date").reset_index()
    EXPERIMENT_DIR.mkdir(parents=True, exist_ok=True)
    table.to_parquet(path, index=False)
    return table


def market_inputs(closes: pd.DataFrame) -> pd.DataFrame:
    """Market features by date, from that date's close and earlier closes only."""
    table = closes.sort_values("Date").reset_index(drop=True)
    out = pd.DataFrame({"Date": table["Date"]})
    out["mkt_return_1d"] = table["sp500"].pct_change(1)
    out["mkt_return_5d"] = table["sp500"].pct_change(5)
    out["vix_level"] = table["vix"]
    out["vix_change_1d"] = table["vix"].pct_change(1)
    out["yield_change_1d"] = table["yield10"].diff(1)
    return out


def add_market(rows: pd.DataFrame, market: pd.DataFrame) -> pd.DataFrame:
    joined = rows.copy()
    joined["Date"] = pd.to_datetime(joined["Date"]).dt.tz_localize(None).dt.normalize()
    joined = joined.merge(market, on="Date", how="left", validate="many_to_one")
    joined["rel_return_1d"] = joined["return_1d"] - joined["mkt_return_1d"]
    return joined


# --------------------------------------------------------------------------- model

def make_pipeline(features: list[str]) -> Pipeline:
    """Same structure and settings as the Stage 4 pilot (src.modeling.build_pipeline), with extra inputs."""
    preprocessing = ColumnTransformer([
        ("numeric", Pipeline([("imputer", SimpleImputer(strategy="median", keep_empty_features=True)),
                              ("scaler", StandardScaler())]), features),
        ("ticker", OneHotEncoder(handle_unknown="ignore", sparse_output=False), ["Ticker"]),
    ], remainder="drop", verbose_feature_names_out=True)
    classifier = LogisticRegression(l1_ratio=0.0, solver="lbfgs", max_iter=3000, random_state=SEED,
                                    C=0.01, class_weight="balanced")
    return Pipeline([("preprocessing", preprocessing), ("classifier", classifier)])


def fit(rows: pd.DataFrame, features: list[str]) -> Pipeline:
    pipeline = make_pipeline(features)
    pipeline.fit(rows.loc[:, [*features, "Ticker"]], rows["Label"].to_numpy(dtype=int))
    return pipeline


def predict(pipeline: Pipeline, rows: pd.DataFrame, features: list[str]) -> np.ndarray:
    classes = np.asarray(pipeline.classes_)
    bullish = pipeline.predict_proba(rows.loc[:, [*features, "Ticker"]])[:, int(np.flatnonzero(classes == 1)[0])]
    return (bullish >= 0.50).astype(int)


# --------------------------------------------------------------------------- statistics

def date_bootstrap(test: pd.DataFrame, correct_a: np.ndarray, correct_b: np.ndarray) -> dict:
    """95% interval for accuracy(b) - accuracy(a), resampling whole trading dates (stocks move together)."""
    frame = pd.DataFrame({"d": test["InputDate"].to_numpy(), "a": correct_a, "b": correct_b})
    per_date = frame.groupby("d").agg(a=("a", "sum"), b=("b", "sum"), n=("a", "size"))
    rng = np.random.default_rng(SEED)
    indices = rng.integers(0, len(per_date), size=(BOOTSTRAPS, len(per_date)))
    a, b, n = per_date["a"].to_numpy(), per_date["b"].to_numpy(), per_date["n"].to_numpy()
    diffs = (b[indices].sum(axis=1) - a[indices].sum(axis=1)) / n[indices].sum(axis=1)
    low, high = np.percentile(diffs, [2.5, 97.5])
    return {"dates": int(len(per_date)), "difference": float((b.sum() - a.sum()) / n.sum()),
            "ci95_low": float(low), "ci95_high": float(high)}


def compare(name: str, test: pd.DataFrame, models: dict, majority: int) -> dict:
    truth = test["Label"].to_numpy(dtype=int)
    predictions = {key: predict(model, test, features) for key, (model, features) in models.items()}
    predictions["baseline_previous_direction"] = (test["return_1d"].to_numpy(dtype=float) >= 0).astype(int)
    result = {"group": name, "stocks": int(test["Ticker"].nunique()),
              "overall": {key: gen.score(truth, value) for key, value in predictions.items()}}
    control = (predictions["C_control"] == truth).astype(int)
    result["difference_vs_control"] = {
        key: date_bootstrap(test, control, (value == truth).astype(int))
        for key, value in predictions.items() if key.startswith("D")}
    return result


def decision(result: dict) -> dict:
    d = result["difference_vs_control"]["D_market"]
    improved = d["difference"] >= MIN_GAIN and d["ci95_low"] > 0
    return {"holdout_gain": d["difference"], "ci95": [d["ci95_low"], d["ci95_high"]],
            "required_gain": MIN_GAIN, "improvement": bool(improved)}


# --------------------------------------------------------------------------- main

def run() -> dict:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = PROJECT_ROOT / "reports" / f"market_features_{stamp}"
    output.mkdir(parents=True, exist_ok=False)
    before = gen.protected_hashes()
    earlier = json.loads(REPORT.read_text(encoding="utf-8"))
    training_group, holdout_group = earlier["training_group"], earlier["holdout_group"]
    expected = pd.Timestamp(earlier["design"]["latest_completed_session"])
    report = {"started_at_utc": datetime.now(timezone.utc).isoformat(), "seed": SEED,
              "design": {"based_on": str(REPORT.relative_to(PROJECT_ROOT)),
                         "training_stocks": len(training_group), "holdout_stocks": len(holdout_group),
                         "train_last_input": gen.TRAIN_LAST_INPUT.isoformat(),
                         "test_first_input": gen.TEST_FIRST_INPUT.isoformat(),
                         "base_features": BASE, "market_features": MARKET,
                         "decision_rule": f"gain >= {MIN_GAIN:.3f} and 95% date-bootstrap interval above zero"}}

    market = market_inputs(download_market(expected))
    report["market_data"] = {"first_date": str(market["Date"].min().date()), "last_date": str(market["Date"].max().date()),
                             "rows": int(len(market))}
    log(f"market data {report['market_data']}")

    all_rows = {}
    for ticker in training_group + holdout_group:
        all_rows[ticker] = gen.labelled_rows(gen.clean_daily(ticker, expected.date()))   # cached clean prices
    train = pd.concat([gen.split(all_rows[t])[0] for t in training_group], ignore_index=True)
    train = add_market(train, market)
    rows_before = len(train)
    train = train.dropna(subset=MARKET).reset_index(drop=True)
    report["training"] = {"rows": int(len(train)), "dropped_without_market_data": int(rows_before - len(train)),
                          "first_input": str(train["InputDate"].min()), "last_input": str(train["InputDate"].max())}
    log(f"training rows {len(train):,} (dropped {rows_before - len(train)})")

    variants = {"C_control": BASE, "D_market": BASE + MARKET, "D1_index_only": BASE + INDEX,
                "D2_vix_only": BASE + VIX, "D3_yield_only": BASE + YIELD}
    models = {key: (fit(train, features), features) for key, features in variants.items()}
    majority = int(train["Label"].mean() >= 0.5)

    results = {}
    for name, tickers in {"holdout_stocks_2026": holdout_group, "training_stocks_2026": training_group}.items():
        test = add_market(pd.concat([gen.split(all_rows[t])[1] for t in tickers], ignore_index=True), market)
        total = len(test)
        test = test.dropna(subset=MARKET).reset_index(drop=True)
        results[name] = compare(name, test, models, majority)
        results[name]["rows_dropped_without_market_data"] = int(total - len(test))
        log(f"{name}: " + ", ".join(f"{k}={v['accuracy']:.3f}" for k, v in results[name]["overall"].items()))
    evaluated = []
    for ticker in RESEARCH_STOCKS:
        frame, _ = storage.load_monitoring(ticker)
        evaluated.append(gen.split(gen.labelled_rows(frame))[1])
    five = add_market(pd.concat(evaluated, ignore_index=True), market).dropna(subset=MARKET).reset_index(drop=True)
    results["evaluated_five_2026"] = compare("evaluated_five_2026", five, models, majority)
    report["results"] = results
    report["decision"] = decision(results["holdout_stocks_2026"])

    after = gen.protected_hashes()
    changes = sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k))
    report["protected_files"] = {"count": len(before), "unchanged": not changes, "differences": changes[:20]}
    report["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    (output / "report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    summary = summary_table(results, report["decision"])
    (output / "summary.md").write_text(summary, encoding="utf-8")
    log(f"report: {output}")
    print(summary)
    print(json.dumps(report["protected_files"], indent=2))
    return report


def summary_table(results: dict, decision_result: dict) -> str:
    names = {"C_control": "C: control (price and volume only)", "D_market": "D: + market-wide inputs",
             "D1_index_only": "D1: + S&P 500 only (exploratory)", "D2_vix_only": "D2: + VIX only (exploratory)",
             "D3_yield_only": "D3: + 10-year yield only (exploratory)",
             "baseline_previous_direction": "Baseline: same direction as yesterday"}
    lines = ["| Group | Approach | Rows | Accuracy | Macro F1 | Gain vs C (95% interval) |",
             "| --- | --- | ---: | ---: | ---: | --- |"]
    for group, result in results.items():
        for key, label in names.items():
            o = result["overall"][key]
            d = result["difference_vs_control"].get(key)
            gain = "—" if d is None else f"{d['difference'] * 100:+.2f} pts ({d['ci95_low'] * 100:+.2f} to {d['ci95_high'] * 100:+.2f})"
            lines.append(f"| {group} ({result['stocks']} stocks) | {label} | {o['rows']:,} | {o['accuracy']:.3f} | "
                         f"{o['macro_f1']:.3f} | {gain} |")
    verdict = "IMPROVEMENT" if decision_result["improvement"] else "no reliable improvement"
    lines += ["", f"**Decision (declared in advance):** holdout gain {decision_result['holdout_gain'] * 100:+.2f} points, "
              f"95% interval {decision_result['ci95'][0] * 100:+.2f} to {decision_result['ci95'][1] * 100:+.2f}, "
              f"required at least +{MIN_GAIN * 100:.1f} with the interval above zero -> **{verdict}**."]
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
