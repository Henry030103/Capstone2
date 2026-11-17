"""Lossless research snapshots and atomic monitoring-generation pointers.

Monitoring datasets live in immutable version folders. The only active-state
mutation is an ``os.replace`` of one small JSON pointer, so a reader never mixes
data from one successful update with metadata from another update.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import uuid

import pandas as pd

from config.datasets import DATA_ROOT


SCHEMA_VERSION = 1
REQUIRED_FILE_ROLES = frozenset({"raw", "clean", "quarantine", "quality"})
SERIALIZATION = (
    "Parquet with pandas/pyarrow metadata preserves returned numeric values, "
    "index, timezone, and MultiIndex column labels before cleaning. No rounding "
    "or price adjustment is performed during serialization."
)


def utc_iso(now: datetime | None = None) -> str:
    value = now if now is not None else datetime.now(timezone.utc)
    if value.tzinfo is None:
        raise ValueError("Retrieval times must be timezone-aware.")
    return value.astimezone(timezone.utc).isoformat()


def make_id(prefix: str, now: datetime | None = None) -> str:
    timestamp = datetime.fromisoformat(utc_iso(now)).strftime("%Y%m%dT%H%M%S%fZ")
    return f"{prefix}_{timestamp}_{uuid.uuid4().hex[:8]}"


def checked_ticker(ticker: str) -> str:
    ticker = ticker.upper()
    if not re.fullmatch(r"[A-Z][A-Z0-9.^=-]{0,19}", ticker):
        raise ValueError("Invalid configured ticker.")
    return ticker


def root_path(data_root: Path | str | None = None) -> Path:
    return Path(DATA_ROOT if data_root is None else data_root).resolve()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")


def atomic_write_json(path: Path, value: dict) -> None:
    """Flush a sibling temporary file and replace the destination atomically."""
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp_path = Path(temp_name)
    try:
        with os.fdopen(descriptor, "wb") as output:
            output.write(json_bytes(value))
            output.flush()
            os.fsync(output.fileno())
        os.replace(temp_path, path)
    finally:
        temp_path.unlink(missing_ok=True)


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json_bytes(value))


def read_json(path: Path) -> dict:
    value = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(value, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return value


def resolve_data_file(data_root: Path, relative: str) -> Path:
    path = (data_root / relative).resolve()
    if not path.is_relative_to(data_root):
        raise ValueError("Manifest path escapes the data directory.")
    return path


def file_record(path: Path, data_root: Path, *, final_path: Path | None = None) -> dict:
    location = final_path if final_path is not None else path
    return {"path": location.relative_to(data_root).as_posix(), "sha256": sha256_file(path)}


def save_original_frame(raw: pd.DataFrame, path: Path) -> dict:
    """Preserve returned values even if column labels cannot be stored directly.

    Standard yfinance frames retain their exact index and MultiIndex columns.
    A malformed frame with duplicate/unsupported column labels is serialized
    using positional column names; the original label representations and
    index names are recorded explicitly. Numeric values are never rounded.
    """
    details = {
        "format": "Parquet/pyarrow", "column_labels": [repr(label) for label in raw.columns],
        "column_index_names": [repr(name) for name in raw.columns.names],
        "index_names": [repr(name) for name in raw.index.names],
        "column_normalization": "none",
    }
    try:
        raw.to_parquet(path, engine="pyarrow", index=True)
    except (ValueError, TypeError) as exc:
        positional = raw.copy(deep=False)
        positional.columns = [f"provider_column_{index:04d}" for index in range(len(raw.columns))]
        positional.attrs = {}
        positional.to_parquet(path, engine="pyarrow", index=True)
        details["column_normalization"] = "positional names; original label reprs recorded above"
        details["normalization_reason"] = f"{type(exc).__name__}: {exc}"
    return details


def verify_files(files: dict, data_root: Path, *, required_roles=None) -> None:
    if not isinstance(files, dict) or not files:
        raise ValueError("No file checksums were recorded.")
    if required_roles is not None and not set(required_roles).issubset(files):
        missing = sorted(set(required_roles) - set(files))
        raise ValueError("Required file roles are missing: " + ", ".join(missing))
    for name, record in files.items():
        if not isinstance(record, dict) or "path" not in record or "sha256" not in record:
            raise ValueError(f"Invalid file record: {name}")
        path = resolve_data_file(data_root, record["path"])
        if not path.is_file() or sha256_file(path) != record["sha256"]:
            raise ValueError(f"Missing file or SHA-256 mismatch: {record['path']}")


def ticker_directory(ticker: str, data_root: Path | None = None) -> Path:
    return root_path(data_root) / "monitoring" / checked_ticker(ticker)


def monitoring_revision(ticker: str, data_root: Path | None = None) -> str:
    """A cache key that changes only when the active generation changes."""
    pointer = ticker_directory(ticker, data_root) / "active.json"
    try:
        return hashlib.sha256(pointer.read_bytes()).hexdigest()
    except FileNotFoundError:
        return "missing"


def _load_generation(pointer: dict, ticker: str, data_root: Path) -> tuple[pd.DataFrame, dict]:
    if pointer.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported monitoring pointer schema version.")
    metadata_path = resolve_data_file(data_root, pointer["metadata_path"])
    if sha256_file(metadata_path) != pointer["metadata_sha256"]:
        raise ValueError("The monitoring metadata checksum does not match its active pointer.")
    metadata = read_json(metadata_path)
    if metadata.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported monitoring metadata schema version.")
    if metadata.get("ticker") != ticker or metadata.get("purpose") != "monitoring":
        raise ValueError("The active metadata does not belong to this monitoring stock.")
    if metadata.get("version_id") != pointer.get("version_id"):
        raise ValueError("Active data and metadata generation identifiers differ.")
    verify_files(metadata["files"], data_root, required_roles=REQUIRED_FILE_ROLES)
    clean = pd.read_parquet(resolve_data_file(data_root, metadata["files"]["clean"]["path"]))
    report = read_json(resolve_data_file(data_root, metadata["files"]["quality"]["path"]))
    validate_clean_reload(clean, ticker, metadata, report)
    metadata["quality_report"] = report
    return clean, metadata


def validate_clean_reload(clean: pd.DataFrame, ticker: str, metadata: dict, report: dict) -> None:
    expected_columns = ["Date", "Ticker", "Open", "High", "Low", "Close", "Volume"]
    if list(clean.columns) != expected_columns or clean.empty:
        raise ValueError("The saved clean dataset is empty or has an unexpected schema.")
    if not clean["Ticker"].eq(ticker).all() or clean.duplicated(["Ticker", "Date"]).any():
        raise ValueError("The saved dataset has incorrect tickers or duplicate keys.")
    if metadata.get("ticker") != ticker or report.get("ticker") != ticker:
        raise ValueError("Dataset metadata and quality report must identify the requested ticker.")
    if len(clean) != metadata["row_count"] or len(clean) != report["cleaned_row_count"]:
        raise ValueError("Saved row counts do not agree with the metadata and quality report.")
    dates = pd.to_datetime(clean["Date"])
    if dates.min().date().isoformat() != metadata["first_date"]:
        raise ValueError("Saved first date does not match metadata.")
    if dates.max().date().isoformat() != metadata["last_date"]:
        raise ValueError("Saved last date does not match metadata.")


def load_monitoring(ticker: str, data_root: Path | None = None) -> tuple[pd.DataFrame, dict]:
    ticker = checked_ticker(ticker)
    root = root_path(data_root)
    pointer = read_json(ticker_directory(ticker, root) / "active.json")
    return _load_generation(pointer, ticker, root)


def publish_monitoring(
    ticker: str, raw: pd.DataFrame, clean: pd.DataFrame,
    quarantine: pd.DataFrame, report: dict, metadata: dict,
    data_root: Path | None = None,
) -> dict:
    """Write a complete immutable generation, then switch one active pointer.

    Caller must hold the per-stock update lock. A failed write or validation
    leaves the old pointer unchanged. Completed generations remain recoverable.
    """
    root = root_path(data_root)
    directory = ticker_directory(ticker, root)
    version_id = metadata["version_id"]
    destination = directory / "versions" / version_id
    stage = directory / "versions" / f".{version_id}.stage"
    stage.mkdir(parents=True, exist_ok=False)
    if destination.exists():
        raise FileExistsError("Monitoring version identifiers must never be reused.")
    original_structure = save_original_frame(raw, stage / "raw.parquet")
    clean.to_parquet(stage / "clean.parquet", engine="pyarrow", index=False)
    quarantine.to_parquet(stage / "quarantine.parquet", engine="pyarrow", index=False)
    write_json(stage / "quality.json", report)
    names = {"raw": "raw.parquet", "clean": "clean.parquet", "quarantine": "quarantine.parquet", "quality": "quality.json"}
    metadata = dict(metadata)
    metadata["files"] = {
        key: file_record(stage / filename, root, final_path=destination / filename)
        for key, filename in names.items()
    }
    metadata["serialization"] = SERIALIZATION
    metadata["serialization_details"] = original_structure
    write_json(stage / "metadata.json", metadata)
    validate_clean_reload(pd.read_parquet(stage / "clean.parquet"), ticker, metadata, report)
    # Rename occurs on the same filesystem. The directory is complete before
    # any active reader can discover it through the atomic pointer.
    os.rename(stage, destination)
    old_pointer = None
    if (directory / "active.json").exists():
        old_pointer = read_json(directory / "active.json")
        old_pointer.pop("previous", None)
    pointer = {
        "schema_version": SCHEMA_VERSION,
        "version_id": version_id,
        "metadata_path": (destination / "metadata.json").relative_to(root).as_posix(),
        "metadata_sha256": sha256_file(destination / "metadata.json"),
        "previous": old_pointer,
    }
    # Validate every checksum through the same read path used by the dashboard.
    _load_generation(pointer, ticker, root)
    atomic_write_json(directory / "active.json", pointer)
    metadata["quality_report"] = report
    return metadata


def load_previous_monitoring(ticker: str, data_root: Path | None = None) -> tuple[pd.DataFrame, dict]:
    """Read and verify the recoverable previous version without changing active data."""
    ticker = checked_ticker(ticker)
    root = root_path(data_root)
    pointer = read_json(ticker_directory(ticker, root) / "active.json")
    if not pointer.get("previous"):
        raise FileNotFoundError("No previous successful monitoring version is recorded.")
    return _load_generation(pointer["previous"], ticker, root)


def verify_research_snapshot(snapshot_id: str, data_root: Path | None = None) -> dict:
    root = root_path(data_root)
    directory = resolve_data_file(root, f"raw/{snapshot_id}")
    manifest = read_json(directory / "manifest.json")
    if manifest.get("schema_version") != SCHEMA_VERSION:
        raise ValueError("Unsupported research manifest schema version.")
    if manifest.get("snapshot_id") != snapshot_id or manifest.get("purpose") != "research":
        raise ValueError("Invalid research snapshot identity.")
    if manifest.get("status") != "complete":
        raise ValueError("Research snapshot is incomplete; create a new snapshot explicitly.")
    tickers = manifest.get("requested_tickers")
    if not isinstance(tickers, list) or not tickers or len(set(tickers)) != len(tickers):
        raise ValueError("Research manifest must name a nonempty unique stock universe.")
    for ticker in tickers:
        if checked_ticker(ticker) != ticker:
            raise ValueError("Research manifest contains a noncanonical ticker.")
        entry = manifest["results"][ticker]
        if entry.get("status") != "success" or entry.get("ticker") != ticker:
            raise ValueError(f"Research snapshot is incomplete for {ticker}.")
        verify_files(entry["files"], root, required_roles=REQUIRED_FILE_ROLES)
        clean = pd.read_parquet(resolve_data_file(root, entry["files"]["clean"]["path"]))
        report = read_json(resolve_data_file(root, entry["files"]["quality"]["path"]))
        validate_clean_reload(clean, ticker, entry, report)
    return manifest
