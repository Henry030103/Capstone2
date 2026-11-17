"""Stage 4 development and explicitly guarded, one-time final evaluation.

Ordinary training NEVER opens test labels. There is no automatic training in
the dashboard. The final command consumes an immutable selection checksum.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.metadata
import json
from pathlib import Path
import sys
import time

from filelock import FileLock
import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import ParameterGrid, ParameterSampler

from config.datasets import DATA_ROOT, PROJECT_ROOT
from config.features import FEATURE_COLUMNS, RESEARCH_SNAPSHOT_ID, feature_configuration
from config.modeling import (CLASS_MAPPING, CPU_JOBS, LR_GRID, MODEL_ROOT, RF_COMBINATIONS,
                             RF_SPACE, SEED, STAGE3_DIRECTORY, STAGE3_ID, THRESHOLD)
from config.stocks import RESEARCH_STOCKS
from src.modeling import (build_pipeline, evaluate_pipeline, evaluation_report, fit_pipeline,
                          majority_class, model_inputs, previous_direction, redundancy_audit)
from src.prepare_research import REQUIRED_OUTPUTS
from src.storage import (atomic_write_json, file_record, json_bytes, read_json, sha256_file,
                         utc_iso, verify_files, verify_research_snapshot, write_json)


BASELINES = {
    "majority": "Global majority of relevant training labels only; count tie -> Bullish (1). Refit majority on saved train+validation for final evaluation.",
    "previous_direction": "Feature-date return_1d >= 0 -> Bullish (1), otherwise Bearish (0); exact zero -> Bullish. No future information.",
}
SOURCE_FILES = ("config/modeling.py", "src/modeling.py", "src/train_models.py")


def versions() -> dict:
    return {"python": sys.version.split()[0], **{name: importlib.metadata.version(name) for name in
            ("scikit-learn", "joblib", "scipy", "threadpoolctl", "numpy", "pandas", "pyarrow", "pandas_market_calendars")}}


def coverage(rows: pd.DataFrame) -> dict:
    return {"sample_count": len(rows), "feature_start": rows["Date"].min().date().isoformat(),
            "feature_end": rows["Date"].max().date().isoformat(),
            "target_start": rows["TargetDate"].min().date().isoformat(),
            "target_end": rows["TargetDate"].max().date().isoformat(),
            "per_stock_counts": {str(k): int(v) for k, v in rows["Ticker"].value_counts().items()}}


def row_identity(rows: pd.DataFrame) -> dict:
    ids = sorted(rows["RowId"].tolist())
    return {"count": len(ids), "sorted_row_ids_sha256": hashlib.sha256(("\n".join(ids) + "\n").encode()).hexdigest()}


def verify_selected_inputs(directory: Path = STAGE3_DIRECTORY) -> dict:
    """Hash all files, without opening test values or class-distribution audit."""
    manifest = read_json(directory / "manifest.json")
    if (manifest.get("run_id") != STAGE3_ID or manifest.get("status") != "complete"
            or manifest.get("purpose") != "research_preparation"
            or manifest.get("input", {}).get("snapshot_id") != RESEARCH_SNAPSHOT_ID):
        raise ValueError("The explicitly selected complete Stage 3 run/source snapshot does not match.")
    if set(manifest.get("files", {})) != REQUIRED_OUTPUTS or manifest.get("model_input_columns") != list(FEATURE_COLUMNS):
        raise ValueError("The Stage 3 output roles or numerical allowlist do not match.")
    verify_files(manifest["files"], directory)
    verify_research_snapshot(RESEARCH_SNAPSHOT_ID)
    if sha256_file(DATA_ROOT / "raw" / RESEARCH_SNAPSHOT_ID / "manifest.json") != manifest["input"]["manifest_sha256"]:
        raise ValueError("The selected research manifest checksum changed.")
    for name, digest in manifest["source_code_sha256"].items():
        if sha256_file(PROJECT_ROOT / name) != digest:
            raise ValueError(f"Stage 3 feature/preparation implementation changed: {name}")
    definitions = read_json(directory / "feature_definitions.json")
    if any(definitions.get(k) != v for k, v in feature_configuration().items()):
        raise ValueError("Stage 3 numerical conventions do not match the current feature functions.")
    return manifest


def validate_saved_rows(rows: pd.DataFrame, period: dict, *, expected_rows: int | None = None) -> None:
    if rows.empty or rows["RowId"].duplicated().any() or rows.duplicated(["Ticker", "Date"]).any():
        raise ValueError("Saved modelling rows are empty or have duplicate identifiers.")
    ids = rows["Ticker"] + ":" + pd.to_datetime(rows["Date"]).dt.strftime("%Y-%m-%d")
    if not rows["RowId"].equals(ids):
        raise ValueError("RowId must exactly identify ticker and feature date.")
    if expected_rows is not None and len(rows) != expected_rows:
        raise ValueError("Saved row counts do not match the partition/fold manifest.")
    dates, targets = pd.to_datetime(rows["Date"]), pd.to_datetime(rows["TargetDate"])
    if not dates.between(pd.Timestamp(period["start_date"]), pd.Timestamp(period["end_date"])).all():
        raise ValueError("Feature dates leave the saved period boundaries.")
    if not ((targets > dates) & (targets <= pd.Timestamp(period["end_date"]))).all():
        raise ValueError("Target dates cross the saved boundary or are not in the future.")
    if not set(rows["Label"]) <= {0, 1} or rows["Label"].isna().any():
        raise ValueError("Saved target mapping is not Bearish=0, Bullish=1.")
    inputs = model_inputs(rows)
    if not np.isfinite(inputs[list(FEATURE_COLUMNS)].to_numpy(dtype=float)).all():
        raise ValueError("Stage 3 eligible modelling rows must have ten finite features.")


def load_partition(name: str, directory: Path = STAGE3_DIRECTORY, *, allow_test=False) -> pd.DataFrame:
    if name == "test" and not allow_test:
        raise ValueError("Final test access requires the separate explicit final-evaluate command.")
    splits = read_json(directory / "split_manifest.json")
    rows = pd.read_parquet(directory / splits["files"][name])
    period = splits["partitions"][name]
    validate_saved_rows(rows, period, expected_rows=period["rows_after_boundary_exclusion"])
    return rows


def load_saved_folds(training: pd.DataFrame, directory: Path = STAGE3_DIRECTORY) -> list[dict]:
    """Consume exact saved fold tables; no random or row-based splitting."""
    manifest = read_json(directory / "fold_manifest.json")
    if [f["fold"] for f in manifest["folds"]] != [1, 2, 3]:
        raise ValueError("Exactly three saved expanding-window folds are required.")
    folds, training_ids, previous_train = [], set(training["RowId"]), set()
    for item in manifest["folds"]:
        fold = {"fold": item["fold"]}
        for name in ("train", "validation"):
            rows = pd.read_parquet(directory / item["files"][name])
            validate_saved_rows(rows, item[name], expected_rows=item[name]["rows_after_boundary_exclusion"])
            if not set(rows["RowId"]) <= training_ids:
                raise ValueError("A saved fold uses rows outside the main training partition.")
            reference = training.set_index("RowId").loc[rows["RowId"]].reset_index()
            pd.testing.assert_frame_equal(rows.reset_index(drop=True)[reference.columns], reference, check_exact=True)
            fold[name] = rows
        a, b = fold["train"], fold["validation"]
        if a["Date"].max() >= b["Date"].min() or a["TargetDate"].max() >= b["Date"].min():
            raise ValueError("A saved fold crosses its chronological boundary.")
        if not previous_train <= set(a["RowId"]):
            raise ValueError("Saved fold training does not expand.")
        previous_train = set(a["RowId"])
        folds.append(fold)
    return folds


def assert_development_allowed(root: Path = MODEL_ROOT) -> None:
    if (root / "stage4_final_test_guard.json").exists():
        raise ValueError("Stage 4 final evaluation has been reserved/completed. The evaluated experiment is frozen; ordinary training cannot reconsider it.")


def reserve_final_evaluation(root: Path, record: dict, selection_sha256: str) -> Path:
    """Exclusive durable reservation: failures also require an explicit bug audit."""
    root.mkdir(parents=True, exist_ok=True)
    marker = root / "stage4_final_test_guard.json"
    with marker.open("x", encoding="utf-8") as output:
        json.dump({"status": "reserved", "reserved_at_utc": utc_iso(),
                   "model_version": record["model_version"], "selection_sha256": selection_sha256,
                   "policy": "Do not delete or reset. Preserve failed evaluations; a genuine bug requires a separately documented correction."}, output, indent=2)
        output.flush()
        import os
        os.fsync(output.fileno())
    return marker


def baseline_reports(training, evaluation) -> dict:
    result = {}
    for name in BASELINES:
        start = time.perf_counter()
        majority = majority_class(training) if name == "majority" else None
        fit_seconds = time.perf_counter() - start
        start = time.perf_counter()
        predictions = np.full(len(evaluation), majority, dtype=int) if name == "majority" else previous_direction(evaluation)
        result[name] = {**evaluation_report(evaluation, predictions, time.perf_counter() - start),
                        "fit_seconds": fit_seconds, "majority_class": majority, "definition": BASELINES[name]}
    return result


def tuning_search(model_type: str, settings: list[dict], folds: list[dict], output: Path) -> dict:
    candidates = []
    for index, parameters in enumerate(settings, start=1):
        metrics = []
        for fold in folds:
            # All ten inputs during tuning: no global training correlations or
            # main-validation feature decisions can enter a fold.
            pipeline, fit = fit_pipeline(build_pipeline(model_type, parameters), fold["train"])
            report, _, _ = evaluate_pipeline(pipeline, fold["validation"])
            metrics.append({"fold": fold["fold"], "fit": fit, "metrics": report,
                            "training_rows": row_identity(fold["train"]),
                            "validation_rows": row_identity(fold["validation"])})
        scores = [fold["metrics"]["overall"]["macro_f1"] for fold in metrics]
        candidates.append({"candidate": index, "parameters": parameters, "folds": metrics,
                           "mean_macro_f1": float(np.mean(scores)), "std_macro_f1": float(np.std(scores))})
        write_json(output, {"model_type": model_type, "status": "running", "candidates": candidates})
        print(f"{model_type} {index}/{len(settings)} mean fold Macro F1={np.mean(scores):.6f}", flush=True)
    # Stable first-declared setting resolves an exact tuning tie.
    best = max(candidates, key=lambda row: row["mean_macro_f1"])
    result = {"model_type": model_type, "status": "complete", "candidates": candidates, "best": best,
              "primary_metric": "unweighted arithmetic mean of three fold Macro F1 values",
              "tie_policy": "first declared/sampled parameter combination"}
    write_json(output, result)
    return result


def develop(root: Path = MODEL_ROOT, directory: Path = STAGE3_DIRECTORY) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    with FileLock(str(root / ".stage4.lock"), timeout=0):
        assert_development_allowed(root)
        manifest = verify_selected_inputs(directory)
        training, validation = load_partition("train", directory), load_partition("validation", directory)
        if training["TargetDate"].max() >= validation["Date"].min():
            raise ValueError("Main train/validation targets overlap.")
        folds = load_saved_folds(training, directory)
        redundancy = redundancy_audit(training)
        if redundancy["constants"]:
            raise ValueError("Unexpected constant feature: requires a versioned fold-local selector before training. No experiment was run.")
        code_hashes = {name: sha256_file(PROJECT_ROOT / name) for name in SOURCE_FILES}
        lr_settings = list(ParameterGrid(LR_GRID))
        rf_settings = list(ParameterSampler(RF_SPACE, n_iter=RF_COMBINATIONS, random_state=SEED))
        plan = {"stage3_id": STAGE3_ID, "research_snapshot": RESEARCH_SNAPSHOT_ID,
                "stage3_manifest_sha256": sha256_file(directory / "manifest.json"),
                "feature_configuration": feature_configuration(), "redundancy": redundancy,
                "search_spaces": {"LogisticRegression": LR_GRID, "RandomForest": RF_SPACE},
                "search_settings": {"LogisticRegression": lr_settings, "RandomForest": rf_settings},
                "seed": SEED, "cpu_jobs": CPU_JOBS, "class_mapping": CLASS_MAPPING, "threshold": THRESHOLD,
                "preprocessing": {"numeric": "training median then StandardScaler", "ticker": "OneHotEncoder(handle_unknown=ignore), training fitted", "remainder": "drop"},
                "selection_rule": "Higher main validation Macro F1; review balanced accuracy, both class recalls and fold stability. Prefer Logistic Regression if difference <=0.01. Reduced features require no decline versus same full-set settings.",
                "baselines": BASELINES, "software_versions": versions(), "source_code_sha256": code_hashes}
        fingerprint = hashlib.sha256(json_bytes(plan)).hexdigest()[:16]
        model_version = f"stage4_daily-v1_{fingerprint}"
        output = root / model_version
        if output.exists():
            if (output / "selection_record.json").exists():
                print("Existing locked development result reused; no test evaluation.", flush=True)
                return read_json(output / "selection_record.json")
            raise ValueError(f"Incomplete version preserved at {output}; inspect it before any retry.")
        output.mkdir()
        write_json(output / "experiment_plan.json", {**plan, "model_version": model_version, "declared_at_utc": utc_iso()})
        write_json(output / "input_checksums.json", {"manifest": sha256_file(directory / "manifest.json"),
                                                   "files": manifest["files"], "source": manifest["input"]})
        searches = {model: tuning_search(model, settings, folds, output / f"tuning_{model}.json")
                    for model, settings in (("LogisticRegression", lr_settings), ("RandomForest", rf_settings))}
        candidates = {}
        for model_type, search in searches.items():
            for set_name, features in redundancy["candidate_sets"].items():
                pipeline, fit = fit_pipeline(build_pipeline(model_type, search["best"]["parameters"], features), training, features)
                report, predictions, probabilities = evaluate_pipeline(pipeline, validation, features)
                key = f"{model_type}_{set_name}"
                candidates[key] = {"model_type": model_type, "feature_set": set_name, "features": features,
                                   "parameters": search["best"]["parameters"], "fit": fit, "metrics": report,
                                   "fold_macro_f1": [f["metrics"]["overall"]["macro_f1"] for f in search["best"]["folds"]],
                                   "fold_std_macro_f1": search["best"]["std_macro_f1"],
                                   "fold_feature_scope": "all ten features; reduced-set ablation only on separate main validation"}
                pd.DataFrame({"RowId": validation["RowId"], "Prediction": predictions,
                              "P_Bullish": probabilities}).to_parquet(output / f"validation_predictions_{key}.parquet", index=False)
        finalists = {}
        for model_type in searches:
            full = candidates[f"{model_type}_full"]
            reduced = candidates.get(f"{model_type}_reduced")
            finalists[model_type] = reduced if reduced is not None and reduced["metrics"]["overall"]["macro_f1"] >= full["metrics"]["overall"]["macro_f1"] else full
        lr, rf = finalists["LogisticRegression"], finalists["RandomForest"]
        lr_f1, rf_f1 = lr["metrics"]["overall"]["macro_f1"], rf["metrics"]["overall"]["macro_f1"]
        selected = lr if lr_f1 >= rf_f1 or abs(lr_f1 - rf_f1) <= 0.01 else rf
        rationale = (f"Validation Macro F1 LR={lr_f1:.8f}, RF={rf_f1:.8f}. "
                     + ("Difference <=0.01: prefer simpler Logistic Regression. " if abs(lr_f1-rf_f1) <= 0.01 else "Select higher validation Macro F1. ")
                     + "Balanced accuracy, Bearish/Bullish recall and fold standard deviations are recorded below for review. No minimum performance target was imposed.")
        report = {"coverage": coverage(validation), "eligible_rows": row_identity(validation), "candidates": candidates,
                  "baselines": baseline_reports(training, validation), "selected_candidate": f"{selected['model_type']}_{selected['feature_set']}",
                  "selection_rationale": rationale,
                  "secondary_review": {model: {"balanced_accuracy": row["metrics"]["overall"]["balanced_accuracy"],
                                               "per_class": row["metrics"]["overall"]["per_class"],
                                               "fold_std_macro_f1": row["fold_std_macro_f1"]} for model, row in finalists.items()}}
        write_json(output / "validation_report.json", report)
        selection = {**plan, "status": "selection_locked", "model_version": model_version, "locked_at_utc": utc_iso(),
                     "selected_model": selected["model_type"], "selected_features": selected["features"],
                     "selected_parameters": selected["parameters"], "selected_feature_set": selected["feature_set"],
                     "input_columns": selected["features"] + ["Ticker"],
                     "training_rows": row_identity(training), "validation_rows": row_identity(validation),
                     "training_coverage": coverage(training), "validation_coverage": coverage(validation),
                     "validation_evidence": report,
                     "test_policy": "No test outcomes examined; selected pipeline only, refit saved train+validation with original exclusions. One explicit final evaluation, guarded globally."}
        write_json(output / "selection_record.json", selection)
        selection_sha = sha256_file(output / "selection_record.json")
        write_json(output / "selection_lock.json", {"selection_sha256": selection_sha,
                                                  "plan_sha256": sha256_file(output / "experiment_plan.json")})
        atomic_write_json(root / "development.json", {"model_version": model_version, "path": model_version,
                                                      "selection_sha256": selection_sha})
        print(f"Selection locked: {model_version} {selected['model_type']} {selected['features']}\n{rationale}", flush=True)
        return selection


def final_evaluate(model_version: str, root: Path = MODEL_ROOT, directory: Path = STAGE3_DIRECTORY) -> dict:
    with FileLock(str(root / ".stage4.lock"), timeout=0):
        output = (root / model_version).resolve()
        if output.parent != root.resolve() or not model_version.startswith("stage4_"):
            raise ValueError("Final evaluation requires a trusted project experiment version.")
        if (root / "stage4_final_test_guard.json").exists():
            raise ValueError("Final test evaluation was already reserved/completed. It cannot be repeated; read the saved report.")
        record = read_json(output / "selection_record.json")
        locked = read_json(output / "selection_lock.json")
        selection_sha = sha256_file(output / "selection_record.json")
        if record.get("status") != "selection_locked" or selection_sha != locked["selection_sha256"]:
            raise ValueError("The locked selection record checksum/status changed.")
        if sha256_file(output / "experiment_plan.json") != locked["plan_sha256"]:
            raise ValueError("The predeclared experiment plan changed.")
        for name, digest in record["source_code_sha256"].items():
            if sha256_file(PROJECT_ROOT / name) != digest:
                raise ValueError(f"Training/evaluation implementation changed since selection: {name}")
        if versions() != record["software_versions"]:
            raise ValueError("Software versions changed since selection.")
        verify_selected_inputs(directory)
        if sha256_file(directory / "manifest.json") != record["stage3_manifest_sha256"]:
            raise ValueError("Stage 3 selection input changed.")
        train, validation = load_partition("train", directory), load_partition("validation", directory)
        if row_identity(train) != record["training_rows"] or row_identity(validation) != record["validation_rows"]:
            raise ValueError("Saved allowed refit rows changed.")
        combined = pd.concat([train, validation], ignore_index=True).sort_values(["Date", "Ticker"]).reset_index(drop=True)
        if combined["RowId"].duplicated().any():
            raise ValueError("Train+validation refit contains duplicate rows.")
        features = record["selected_features"]
        pipeline, fit = fit_pipeline(build_pipeline(record["selected_model"], record["selected_parameters"], features), combined, features)
        joblib.dump(pipeline, output / "pipeline.joblib", compress=3)
        # Reload equivalence verified using permitted development rows BEFORE
        # consuming test labels. Joblib loads only this project-generated file.
        reloaded = joblib.load(output / "pipeline.joblib")
        original, labels, probabilities = evaluate_pipeline(pipeline, validation, features)
        replay, replay_labels, replay_probabilities = evaluate_pipeline(reloaded, validation, features)
        if not np.array_equal(labels, replay_labels) or not np.allclose(probabilities, replay_probabilities, rtol=0, atol=1e-14):
            raise ValueError("Saved pipeline reload did not exactly reproduce predictions/probabilities.")
        combined[["RowId", "Ticker", "Date", "TargetDate"]].to_parquet(output / "refit_rows.parquet", index=False)
        write_json(output / "refit_report.json", {"coverage": coverage(combined), "rows": row_identity(combined),
                                                  "fit": fit, "reload_labels_exact": True,
                                                  "reload_probability_absolute_tolerance": 1e-14,
                                                  "exclusions": "Exact saved train+validation union; neither five-row boundary exclusion was restored."})
        # This durable global reservation is made before the first test read or
        # prediction. It is retained on any exception, preventing silent reruns.
        marker = reserve_final_evaluation(root, record, selection_sha)
        started = time.perf_counter()
        try:
            test = load_partition("test", directory, allow_test=True)
            if combined["TargetDate"].max() >= test["Date"].min():
                raise ValueError("Final refit target crosses the test start.")
            final, predictions, probabilities = evaluate_pipeline(reloaded, test, features)
            baselines = baseline_reports(combined, test)
            result = {"status": "complete", "evaluated_at_utc": utc_iso(), "model_version": model_version,
                      "selection_sha256": selection_sha, "coverage": coverage(test), "test_rows": row_identity(test),
                      "selected_model": record["selected_model"], "selected_features": features,
                      "model": final, "baselines": baselines, "refit": fit,
                      "evaluation_seconds": time.perf_counter() - started,
                      "test_policy": "One evaluation of the preselected pipeline only; no further candidate or threshold selection."}
            write_json(output / "final_evaluation.json", result)
            pd.DataFrame({"RowId": test["RowId"], "TrueLabel": test["Label"], "Prediction": predictions,
                          "P_Bullish": probabilities}).to_parquet(output / "final_test_predictions.parquet", index=False)
            metadata = {"model_version": model_version, "model_type": record["selected_model"],
                        "research_snapshot": RESEARCH_SNAPSHOT_ID, "stage3_id": STAGE3_ID,
                        "feature_configuration": feature_configuration(), "selected_features": features,
                        "input_columns": features + ["Ticker"], "supported_tickers": list(RESEARCH_STOCKS),
                        "class_mapping": CLASS_MAPPING, "probability_class_order": reloaded.classes_.tolist(),
                        "threshold": THRESHOLD, "selected_parameters": record["selected_parameters"],
                        "prediction_horizon": "next Nasdaq trading session adjusted-Close direction",
                        "training_coverage": coverage(combined), "test_coverage": coverage(test),
                        "software_versions": versions(), "validation_metrics": record["validation_evidence"]["candidates"][f"{record['selected_model']}_{record['selected_feature_set']}"]["metrics"],
                        "final_test_metrics": final, "reload_verified": True,
                        "limitations": ["Evaluated on five selected stocks, not all stocks or future market conditions.",
                                        "Daily direction only; no movement-size prediction, trading strategy or profit estimate.",
                                        "Model probabilities are uncalibrated estimates, not historical accuracy or guaranteed success.",
                                        "Historical adjusted prices may be revised by the provider; current monitoring may differ from the frozen research snapshot.",
                                        "Model stays fixed; market refreshes do not retrain it."]}
            write_json(output / "metadata.json", metadata)
            files = {p.relative_to(output).as_posix(): file_record(p, output) for p in sorted(output.rglob("*")) if p.is_file() and p.name != "artifact_manifest.json"}
            write_json(output / "artifact_manifest.json", {"status": "complete", "model_version": model_version,
                                                         "created_at_utc": utc_iso(), "files": files})
            atomic_write_json(root / "active.json", {"model_version": model_version, "path": model_version,
                                                      "manifest_sha256": sha256_file(output / "artifact_manifest.json")})
            atomic_write_json(marker, {"status": "complete", "model_version": model_version,
                                       "selection_sha256": selection_sha, "evaluated_at_utc": result["evaluated_at_utc"],
                                       "evaluation_sha256": sha256_file(output / "final_evaluation.json"),
                                       "policy": "Final evaluation consumed. Read saved reports; do not reset or rerun."})
            print(json.dumps({"model_version": model_version, "overall": final["overall"], "baseline_macro_f1": {k:v["overall"]["macro_f1"] for k,v in baselines.items()}}, indent=2), flush=True)
            return result
        except Exception as exc:
            write_json(output / "final_evaluation_failure.json", {"failed_at_utc": utc_iso(), "error": repr(exc),
                                                                 "selection_sha256": selection_sha,
                                                                 "policy": "Reservation preserved. A genuine implementation bug requires an explained, separately versioned correction; never silently rerun."})
            raise


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("develop", help="Tune and validate without reading final test labels.")
    final = commands.add_parser("final-evaluate", help="Consume the one-time final-test authorization.")
    final.add_argument("--model-version", required=True)
    final.add_argument("--confirm-final-test-once", action="store_true", required=True)
    args = parser.parse_args()
    try:
        if args.command == "develop":
            develop()
        else:
            final_evaluate(args.model_version)
    except (ValueError, FileExistsError) as exc:
        parser.exit(2, f"Stage 4 safeguard: {exc}\n")


if __name__ == "__main__":
    main()
