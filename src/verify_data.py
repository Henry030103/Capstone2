"""Recheck saved Stage 2 files without downloading or changing market data.

Run: python -m src.verify_data
The generated verification summary is separate from the frozen snapshots.
"""

from __future__ import annotations

import argparse
from datetime import date, timedelta
import json
from pathlib import Path

import pandas as pd

from config.datasets import DATA_ROOT, PROJECT_ROOT, RESEARCH_START, RESEARCH_END_EXCLUSIVE
from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS
from src.market_calendar import latest_completed_session
from src.storage import (
    load_monitoring, read_json, resolve_data_file, sha256_file,
    utc_iso, verify_research_snapshot, write_json,
)
from src.validation import clean_history


def _replay_and_compare(root: Path, ticker: str, metadata: dict, end: date) -> dict:
    files = metadata["files"]
    raw = pd.read_parquet(resolve_data_file(root, files["raw"]["path"]))
    clean = pd.read_parquet(resolve_data_file(root, files["clean"]["path"]))
    quarantine = pd.read_parquet(resolve_data_file(root, files["quarantine"]["path"]))
    quality = read_json(resolve_data_file(root, files["quality"]["path"]))
    bound = date.fromisoformat(quality["latest_completed_session_bound"])
    replay = clean_history(raw, ticker, RESEARCH_START, end, latest_completed=bound)
    # Parquet can represent identical daily dates in milliseconds while pandas
    # reconstructs them in seconds. Compare both at nanosecond resolution;
    # numeric fields are still compared exactly, with no rounding/tolerance.
    for saved, recalculated in ((clean, replay.clean), (quarantine, replay.quarantine)):
        saved_comparison, replay_comparison = saved.copy(), recalculated.copy()
        if "Date" in saved_comparison:
            saved_comparison["Date"] = saved_comparison["Date"].astype("datetime64[ns]")
            replay_comparison["Date"] = replay_comparison["Date"].astype("datetime64[ns]")
        pd.testing.assert_frame_equal(saved_comparison, replay_comparison, check_exact=True)
    if quality != replay.report:
        raise ValueError(f"{ticker}: saved quality report differs from validation replay.")
    if len(raw) != len(clean) + len(quarantine) + quality["exact_duplicate_count"]:
        raise ValueError(f"{ticker}: original/clean/quarantine counts do not reconcile.")
    if clean["Date"].max().date() > bound:
        raise ValueError(f"{ticker}: a potentially unfinished observation was accepted.")
    # Verify all retained market values against normalization/cleaning of the
    # original returned frame, rather than just checking that files exist.
    return {
        "ticker": ticker, "original_rows": len(raw), "cleaned_rows": len(clean),
        "first_date": quality["first_date"], "last_date": quality["last_date"],
        "quality_status": quality["status"], "warnings": metadata.get("warnings", []),
        "missing_expected_sessions": quality["missing_expected_sessions"],
        "quarantined_rows": len(quarantine),
        "exact_duplicates_removed": quality["exact_duplicate_count"],
        "conflicting_duplicate_rows": quality["conflicting_duplicate_count"],
        "zero_volume_dates": quality["zero_volume_dates"],
        "unusual_movements": quality["unusual_movements"],
        "validation_replay": "passed", "checksums": "passed",
    }


def verify_saved_data(data_root: Path | None = None) -> dict:
    """Check every complete research snapshot and each configured dashboard stock."""
    root = Path(DATA_ROOT if data_root is None else data_root).resolve()
    summary = {
        "verified_at_utc": utc_iso(), "data_root": str(root),
        "status": "passed", "research": {}, "monitoring": {}, "errors": [],
    }
    try:
        expected = latest_completed_session()
        summary["latest_expected_completed_session_at_verification"] = expected.isoformat()
    except Exception as exc:
        summary["errors"].append(f"Exchange calendar unavailable: {exc}")
        expected = None
    manifests = sorted((root / "raw").glob("research_*/manifest.json"))
    complete_count = 0
    full_universe_count = 0
    for path in manifests:
        try:
            manifest = read_json(path)
            if manifest.get("status") != "complete":
                summary["research"][path.parent.name] = {"status": "incomplete", "tickers": {}}
                continue
            snapshot = verify_research_snapshot(path.parent.name, root)
            end = RESEARCH_END_EXCLUSIVE - timedelta(days=1)
            tickers = {
                ticker: _replay_and_compare(root, ticker, snapshot["results"][ticker], end)
                for ticker in snapshot["requested_tickers"]
            }
            if any(entry["last_date"] > "2025-12-31" for entry in tickers.values()):
                raise ValueError("Research data extends beyond December 2025.")
            summary["research"][snapshot["snapshot_id"]] = {
                "status": "passed", "manifest_sha256": sha256_file(path), "tickers": tickers,
            }
            complete_count += 1
            if set(RESEARCH_STOCKS).issubset(snapshot["requested_tickers"]):
                full_universe_count += 1
        except Exception as exc:
            summary["errors"].append(f"Research {path.parent.name}: {type(exc).__name__}: {exc}")
    if not complete_count:
        summary["errors"].append("No complete research snapshot passed verification.")
    elif not full_universe_count:
        summary["errors"].append("No verified research snapshot covers the full fixed research universe.")
    for ticker in DASHBOARD_STOCKS:
        try:
            _, metadata = load_monitoring(ticker, root)
            entry = _replay_and_compare(
                root, ticker, metadata, date.fromisoformat(metadata["latest_expected_session"])
            )
            entry.update({
                "version_id": metadata["version_id"],
                "retrieved_at_utc": metadata["retrieved_at_utc"],
                "latest_expected_at_retrieval": metadata["latest_expected_session"],
                "latest_available_completed_session": metadata["latest_available_session"],
                "currently_behind_calendar": expected is not None and date.fromisoformat(entry["last_date"]) < expected,
            })
            summary["monitoring"][ticker] = entry
        except Exception as exc:
            summary["errors"].append(f"Monitoring {ticker}: {type(exc).__name__}: {exc}")
    if summary["errors"]:
        summary["status"] = "failed"
    return summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=PROJECT_ROOT / "reports" / "stage2_data_verification.json")
    args = parser.parse_args(argv)
    result = verify_saved_data()
    write_json(args.output, result)
    for snapshot_id, snapshot in result["research"].items():
        for ticker, entry in snapshot["tickers"].items():
            print(f"Research {ticker}: {entry['cleaned_rows']} rows, {entry['first_date']} to {entry['last_date']} ({entry['quality_status']})")
    for ticker, entry in result["monitoring"].items():
        print(f"Monitoring {ticker}: {entry['cleaned_rows']} rows, {entry['first_date']} to {entry['last_date']} ({entry['quality_status']})")
    print(json.dumps({"status": result["status"], "errors": result["errors"], "report": str(args.output)}, indent=2))
    return 0 if result["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
