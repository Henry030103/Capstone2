r"""Prepare versioned research features/labels/splits without training a model.

Windows: & '.\.venv\Scripts\python.exe' -m src.prepare_research
Add --verify-reproducibility to rebuild in a temporary directory and compare
every output checksum. The selected Stage 2 input files are never modified.
"""

from __future__ import annotations

import argparse
from datetime import date
import hashlib
import importlib.metadata
import json
import os
from pathlib import Path
import sys
import tempfile

from filelock import FileLock
import numpy as np
import pandas as pd

from config.datasets import DATA_ROOT, PROJECT_ROOT, RESEARCH_START, RESEARCH_END_EXCLUSIVE
from config.features import FEATURE_COLUMNS, FEATURE_VERSION, RESEARCH_SNAPSHOT_ID, feature_configuration
from config.stocks import RESEARCH_STOCKS
from src.features import compute_features
from src.labels import generate_labels
from src.research_splits import prepare_partitions
from src.storage import (
    file_record, json_bytes, read_json, resolve_data_file, sha256_file,
    utc_iso, verify_files, verify_research_snapshot, write_json,
)


MODEL_METADATA = ["RowId", "Ticker", "Date", "TargetDate", "CurrentClose", "NextClose", "Label"]
INPUT_ONLY_METADATA = ["RowId", "Ticker", "Date", "HistoryCount", "SegmentId"]
VERSIONED_MODULES = [
    "src/features.py", "src/labels.py", "src/research_splits.py", "src/prepare_research.py",
    "src/market_calendar.py", "src/validation.py", "src/storage.py", "config/features.py",
]
REQUIRED_OUTPUTS = frozenset(
    ["features_full.parquet", "labels_full.parquet", "inference_eligible.parquet",
     "eligible_labelled.parquet", "model_ready.parquet", "excluded_rows.parquet",
     "feature_definitions.json", "split_manifest.json", "fold_manifest.json",
     "preparation_report.json", "class_distribution_audit.json"]
    + [f"partitions/{name}.parquet" for name in ("train", "validation", "test")]
    + [f"folds/fold_{number}/{name}.parquet" for number in (1, 2, 3) for name in ("train", "validation")]
)


def software_versions() -> dict:
    return {"python": sys.version.split()[0], **{
        package: importlib.metadata.version(package)
        for package in ("pandas", "numpy", "pyarrow", "pandas_market_calendars", "streamlit", "plotly")
    }}


def load_research_inputs(snapshot_id: str, data_root: Path | None = None) -> tuple[pd.DataFrame, dict]:
    """Require the explicitly selected, complete, checked five-stock snapshot."""
    root = Path(DATA_ROOT if data_root is None else data_root).resolve()
    manifest = verify_research_snapshot(snapshot_id, root)
    if set(manifest["requested_tickers"]) != set(RESEARCH_STOCKS):
        raise ValueError("Stage 3 requires the complete fixed five-stock research universe.")
    request = manifest["request"]
    if request["start"] != RESEARCH_START.isoformat() or request["end_exclusive"] != RESEARCH_END_EXCLUSIVE.isoformat():
        raise ValueError("The selected research request does not cover January 2016 through December 2025.")
    if manifest.get("adjustment_settings", {}).get("auto_adjust") is not True:
        raise ValueError("Stage 3 requires consistently auto-adjusted research OHLC prices.")
    frames, inputs = [], {}
    for ticker in RESEARCH_STOCKS:
        entry = manifest["results"][ticker]
        path = resolve_data_file(root, entry["files"]["clean"]["path"])
        quality = read_json(resolve_data_file(root, entry["files"]["quality"]["path"]))
        if quality.get("status") == "failed" or quality.get("blocking_issues"):
            raise ValueError(f"The research quality report has blocking failures for {ticker}.")
        frame = pd.read_parquet(path)
        dates = pd.to_datetime(frame["Date"])
        if dates.min().date() < RESEARCH_START or dates.max().date() >= RESEARCH_END_EXCLUSIVE:
            raise ValueError(f"Research dates for {ticker} fall outside the fixed study period.")
        frames.append(frame)
        inputs[ticker] = {
            "path": str(path), "sha256": sha256_file(path), "rows": len(frame),
            "first_date": dates.min().date().isoformat(), "last_date": dates.max().date().isoformat(),
            "quality_status": quality["status"], "warnings": quality.get("warnings", []),
            "source_files": entry["files"],
        }
    manifest_path = root / "raw" / snapshot_id / "manifest.json"
    provenance = {
        "snapshot_id": snapshot_id, "manifest_path": str(manifest_path),
        "manifest_sha256": sha256_file(manifest_path), "tickers": inputs,
        "research_start": RESEARCH_START.isoformat(),
        "research_end_exclusive": RESEARCH_END_EXCLUSIVE.isoformat(),
        "provider": manifest["provider"], "adjustment_settings": manifest["adjustment_settings"],
    }
    return pd.concat(frames, ignore_index=True), provenance


def _canonical(frame: pd.DataFrame) -> pd.DataFrame:
    result = frame.copy()
    result.attrs = {}
    for name in ("Date", "TargetDate"):
        if name in result:
            result[name] = pd.to_datetime(result[name]).astype("datetime64[ns]")
    if "Label" in result:
        result["Label"] = result["Label"].astype("Int64")
    return result.reset_index(drop=True)


def _retained_coverage(frame: pd.DataFrame) -> dict:
    """Distinguish assigned period boundaries from rows retained after purging."""
    return {
        "retained_feature_start": None if frame.empty else frame["Date"].min().date().isoformat(),
        "retained_feature_end": None if frame.empty else frame["Date"].max().date().isoformat(),
        "retained_target_start": None if frame.empty else frame["TargetDate"].min().date().isoformat(),
        "retained_target_end": None if frame.empty else frame["TargetDate"].max().date().isoformat(),
    }


def build_preparation(clean: pd.DataFrame, provenance: dict) -> tuple[dict, dict]:
    """Calculate all history first; define dates before consulting label values."""
    full = compute_features(clean)
    full["RowId"] = full["Ticker"] + ":" + full["Date"].dt.strftime("%Y-%m-%d")
    eligible_dates = full.loc[full["FeatureEligible"], "Date"].drop_duplicates().sort_values()
    labels = generate_labels(clean)
    joined = full.merge(labels, on=["RowId", "Ticker", "Date"], how="left", validate="one_to_one")
    labelled = joined.loc[
        joined["FeatureEligible"] & joined["LabelStatus"].eq("labelled"),
        MODEL_METADATA + list(FEATURE_COLUMNS),
    ].sort_values(["Date", "Ticker"], kind="stable").reset_index(drop=True)
    if labelled.empty or not np.isfinite(labelled[list(FEATURE_COLUMNS)].to_numpy(dtype=float)).all():
        raise ValueError("No finite eligible labelled modelling table could be prepared.")
    result = prepare_partitions(eligible_dates, labelled)
    for name, frame in result.partitions.items():
        result.split_manifest["partitions"][name].update(_retained_coverage(frame))
    for fold_summary, fold in zip(result.fold_manifest["folds"], result.folds):
        for name in ("train", "validation"):
            fold_summary[name].update(_retained_coverage(fold[name]))
    combined = pd.concat(
        [frame.assign(Partition=name) for name, frame in result.partitions.items()], ignore_index=True
    ).sort_values(["Date", "Ticker"], kind="stable").reset_index(drop=True)
    inference = full.loc[full["FeatureEligible"], INPUT_ONLY_METADATA + list(FEATURE_COLUMNS)].copy()

    audit_parts = [result.audit]
    for reason, mask in (
        ("invalid_feature_input", ~joined["InputValid"]),
        ("feature_history_warmup", joined["Warmup"]),
        ("undefined_features_after_warmup", joined["InputValid"] & ~joined["Warmup"] & ~joined["FeatureEligible"]),
    ):
        part = joined.loc[mask, ["RowId", "Ticker", "Date", "TargetDate"]].copy()
        part["Context"], part["Reason"] = "feature_eligibility", reason
        audit_parts.append(part)
    unlabelled = joined.loc[~joined["LabelStatus"].eq("labelled"), ["RowId", "Ticker", "Date", "TargetDate", "LabelStatus"]].copy()
    unlabelled["Context"] = "historical_label"
    unlabelled = unlabelled.rename(columns={"LabelStatus": "Reason"})
    audit_parts.append(unlabelled)
    audit = pd.concat(audit_parts, ignore_index=True).sort_values(
        ["Context", "Date", "Ticker", "RowId", "Reason"], kind="stable"
    ).reset_index(drop=True)
    tables = {
        "features_full.parquet": full, "labels_full.parquet": labels,
        "inference_eligible.parquet": inference, "eligible_labelled.parquet": labelled,
        "model_ready.parquet": combined, "excluded_rows.parquet": audit,
    }
    for name, frame in result.partitions.items():
        tables[f"partitions/{name}.parquet"] = frame
    for fold in result.folds:
        for name in ("train", "validation"):
            tables[f"folds/fold_{fold['fold']}/{name}.parquet"] = fold[name]

    counts = {}
    for ticker, stock in full.groupby("Ticker", sort=True):
        target_rows = labels.loc[labels["Ticker"].eq(ticker)]
        usable_labels = labelled.loc[labelled["Ticker"].eq(ticker)]
        ready = combined.loc[combined["Ticker"].eq(ticker)]
        eligible_keys = set(stock.loc[stock["FeatureEligible"], "RowId"])
        equal = target_rows["LabelStatus"].eq("equal_close")
        counts[ticker] = {
            "original_rows": len(stock), "warmup_rows": int(stock["Warmup"].sum()),
            "numerically_unavailable_rows": int((~np.isfinite(stock[list(FEATURE_COLUMNS)].to_numpy(dtype=float)).all(axis=1)).sum()),
            "invalid_input_rows": int((~stock["InputValid"]).sum()),
            "gap_restarts": int(stock["GapBefore"].sum()),
            "feature_eligible_rows": int(stock["FeatureEligible"].sum()),
            "eligible_labelled_before_boundaries": len(usable_labels),
            "equal_close_rows_all_history": int(equal.sum()),
            "equal_close_percentage_all_history": float(100 * equal.sum() / len(stock)) if len(stock) else 0,
            "eligible_equal_close_rows": int((equal & target_rows["RowId"].isin(eligible_keys)).sum()),
            "eligible_rows_without_label": int((~target_rows["LabelStatus"].eq("labelled") & target_rows["RowId"].isin(eligible_keys)).sum()),
            "boundary_excluded_rows": len(usable_labels) - len(ready),
            "final_model_rows": len(ready), "excluded_from_model_rows": len(stock) - len(ready),
            "last_observation_feature_eligible": bool(stock.iloc[-1]["FeatureEligible"]),
            "last_observation_label_status": str(target_rows.iloc[-1]["LabelStatus"]),
        }
    training = result.partitions["train"]
    train_summary = {
        ticker: {"Bearish_0": int(group["Label"].eq(0).sum()), "Bullish_1": int(group["Label"].eq(1).sum())}
        for ticker, group in training.groupby("Ticker", sort=True)
    }
    # The proposal requests an audit by partition. This separate file is sealed
    # reporting evidence, never used to choose formulas, boundaries or settings.
    class_audit = {
        "purpose": "report-only audit; do not use validation/test outcomes for development",
        "partitions": {
            name: {ticker: {"rows": len(group), "Bearish_0": int(group["Label"].eq(0).sum()),
                            "Bullish_1": int(group["Label"].eq(1).sum()),
                            "Bearish_percent": float(100 * group["Label"].eq(0).sum() / len(group)),
                            "Bullish_percent": float(100 * group["Label"].eq(1).sum() / len(group))}
                   for ticker, group in frame.groupby("Ticker", sort=True)}
            for name, frame in result.partitions.items()
        },
    }
    shared = {"input_snapshot": provenance["snapshot_id"], "feature_version": FEATURE_VERSION,
              "feature_columns": list(FEATURE_COLUMNS), "metadata_columns": MODEL_METADATA}
    splits = {**result.split_manifest, **shared, "files": {name: f"partitions/{name}.parquet" for name in result.partitions}}
    folds = {**result.fold_manifest, **shared, "source_table": "eligible_labelled.parquet"}
    for fold in folds["folds"]:
        fold["files"] = {name: f"folds/fold_{fold['fold']}/{name}.parquet" for name in ("train", "validation")}
    report = {
        **shared, "purpose": "Stage 3 preparation only; no models or fitted preprocessing",
        "per_ticker": counts, "split_summary": result.split_manifest,
        "fold_summary": result.fold_manifest, "training_label_summary": train_summary,
        "test_outcomes": "not inspected for development; separate report-only class audit",
        "counting": "numerical warm-up overlaps policy warm-up; excluded_from_model_rows is the unique original-minus-final count; fold audit contexts may repeat main split exclusions",
        "input_warnings": {ticker: entry["warnings"] for ticker, entry in provenance.get("tickers", {}).items()},
    }
    configuration = {**feature_configuration(), "model_input_columns": list(FEATURE_COLUMNS),
                     "metadata_not_model_inputs": MODEL_METADATA + ["Partition", "SMA5", "SMA20", "EMA12", "EMA26", "BBLower", "BBUpper"]}
    documents = {
        "feature_definitions.json": configuration, "split_manifest.json": splits,
        "fold_manifest.json": folds, "preparation_report.json": report,
        "class_distribution_audit.json": class_audit,
    }
    return {name: _canonical(frame) for name, frame in tables.items()}, documents


def _write_outputs(directory: Path, tables: dict, documents: dict) -> dict:
    files = {}
    for name, frame in sorted(tables.items()):
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        frame.to_parquet(path, engine="pyarrow", index=False, compression="zstd", version="2.6")
        pd.testing.assert_frame_equal(_canonical(pd.read_parquet(path)), frame, check_exact=True)
        files[name] = {**file_record(path, directory), "rows": len(frame), "columns": list(frame.columns)}
    for name, value in sorted(documents.items()):
        write_json(directory / name, value)
        files[name] = file_record(directory / name, directory)
    return files


def verify_prepared_run(directory: Path) -> dict:
    manifest = read_json(directory / "manifest.json")
    if manifest.get("purpose") != "research_preparation" or manifest.get("status") != "complete":
        raise ValueError("The Stage 3 preparation manifest is not complete.")
    if manifest.get("schema_version") != 1 or manifest.get("feature_version") != FEATURE_VERSION:
        raise ValueError("Unsupported Stage 3 manifest schema or feature version.")
    if set(manifest.get("files", {})) != REQUIRED_OUTPUTS:
        raise ValueError("The Stage 3 manifest does not record every required output file role.")
    verify_files(manifest["files"], directory)
    if manifest["model_input_columns"] != list(FEATURE_COLUMNS):
        raise ValueError("The prepared input whitelist is not exactly the ten configured features.")
    for name, info in manifest["files"].items():
        if name.endswith(".parquet"):
            frame = pd.read_parquet(directory / info["path"])
            if len(frame) != info["rows"] or list(frame.columns) != info["columns"]:
                raise ValueError(f"Saved preparation schema/count mismatch: {name}")
    return manifest


def prepare_research(snapshot_id: str = RESEARCH_SNAPSHOT_ID, *, data_root: Path | None = None,
                     output_root: Path | None = None, verify_reproducibility: bool = False) -> dict:
    root = Path(DATA_ROOT if data_root is None else data_root).resolve()
    destination_root = Path(root / "research_derived" if output_root is None else output_root).resolve()
    destination_root.mkdir(parents=True, exist_ok=True)
    with FileLock(str(destination_root / ".prepare.lock"), timeout=0):
        clean, provenance = load_research_inputs(snapshot_id, root)
        source_hashes = {name: sha256_file(PROJECT_ROOT / name) for name in VERSIONED_MODULES}
        descriptor = {"input": provenance, "configuration": feature_configuration(),
                      "software_versions": software_versions(), "source_code_sha256": source_hashes}
        fingerprint = hashlib.sha256(json_bytes(descriptor)).hexdigest()
        run_id = f"stage3_{FEATURE_VERSION}_{fingerprint[:16]}"
        destination = destination_root / run_id
        reused = destination.exists()
        if reused:
            manifest = verify_prepared_run(destination)
            if manifest.get("fingerprint") != fingerprint:
                raise ValueError("The existing derived version has incompatible provenance.")
        else:
            tables, documents = build_preparation(clean, provenance)
            stage = Path(tempfile.mkdtemp(prefix=f".{run_id}.stage-", dir=destination_root)).resolve()
            if not stage.is_relative_to(destination_root):
                raise ValueError("Unexpected preparation staging directory.")
            files = _write_outputs(stage, tables, documents)
            manifest = {
                "purpose": "research_preparation", "schema_version": 1, "status": "complete",
                "run_id": run_id, "fingerprint": fingerprint, "prepared_at_utc": utc_iso(),
                "input": provenance, "feature_version": FEATURE_VERSION,
                "model_input_columns": list(FEATURE_COLUMNS), "software_versions": software_versions(),
                "source_code_sha256": source_hashes, "configuration": feature_configuration(), "files": files,
            }
            write_json(stage / "manifest.json", manifest)
            verify_prepared_run(stage)
            _, before_publication = load_research_inputs(snapshot_id, root)
            if before_publication != provenance:
                raise ValueError("Input research files changed before publication.")
            os.rename(stage, destination)
        reproduced = False
        if verify_reproducibility:
            tables, documents = build_preparation(clean, provenance)
            # The temporary directory is explicitly confined to this output
            # root before its context manager performs recursive cleanup.
            with tempfile.TemporaryDirectory(prefix=".stage3-reproduce-", dir=destination_root) as temporary:
                temp_path = Path(temporary).resolve()
                if not temp_path.is_relative_to(destination_root):
                    raise ValueError("Unexpected reproducibility temporary directory.")
                actual = _write_outputs(temp_path, tables, documents)
                if {name: info["sha256"] for name, info in actual.items()} != {name: info["sha256"] for name, info in manifest["files"].items()}:
                    raise ValueError("Recalculation did not reproduce the saved output file checksums.")
            reproduced = True
        # Recheck the original source files after all calculations/publication.
        _, after = load_research_inputs(snapshot_id, root)
        if after != provenance:
            raise ValueError("Input research files changed during preparation.")
        return {"status": "reused" if reused else "prepared", "run_id": run_id,
                "output_directory": str(destination), "input_snapshot": snapshot_id,
                "manifest_sha256": sha256_file(destination / "manifest.json"),
                "reproducibility_verified": reproduced,
                "report": read_json(destination / "preparation_report.json")}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot-id", default=RESEARCH_SNAPSHOT_ID)
    parser.add_argument("--verify-reproducibility", action="store_true")
    args = parser.parse_args(argv)
    try:
        result = prepare_research(args.snapshot_id, verify_reproducibility=args.verify_reproducibility)
        public = {key: value for key, value in result.items() if key != "report"}
        public["per_ticker"] = result["report"]["per_ticker"]
        public["partitions"] = result["report"]["split_summary"]["partitions"]
        public["folds"] = result["report"]["fold_summary"]["folds"]
        write_json(PROJECT_ROOT / "reports" / "stage3_preparation_report.json", public)
        print(json.dumps(public, indent=2))
        return 0
    except Exception as exc:
        print(f"Stage 3 preparation failed safely: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
