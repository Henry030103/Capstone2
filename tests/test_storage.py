"""Synthetic local fixtures only; these values are never dashboard data."""

from datetime import date, datetime, timezone
import json

import pandas as pd
import pytest

from src import storage


def sample(version, *, close=100.0):
    dates = pd.to_datetime(["2016-01-04", "2016-01-05"])
    clean = pd.DataFrame({"Date": dates, "Ticker": "AAPL", "Open": close, "High": close + 1, "Low": close - 1, "Close": close, "Volume": 1000.0})
    raw = clean.drop(columns=["Ticker"]).set_index("Date")
    raw.index = raw.index.tz_localize("America/New_York")
    raw.columns = pd.MultiIndex.from_product([raw.columns, ["AAPL"]], names=["Price", "Ticker"])
    report = {"ticker": "AAPL", "status": "usable", "cleaned_row_count": len(clean), "warnings": []}
    metadata = {"schema_version": storage.SCHEMA_VERSION, "purpose": "monitoring", "ticker": "AAPL", "version_id": version, "row_count": len(clean), "first_date": "2016-01-04", "last_date": "2016-01-05"}
    return raw, clean, pd.DataFrame(columns=["Date", "Reason"]), report, metadata


def publish(root, version, close=100.0):
    return storage.publish_monitoring("AAPL", *sample(version, close=close), data_root=root)


def test_lossless_raw_reload_checksums_and_previous_version(tmp_path):
    first = publish(tmp_path, "test_version_1")
    raw, _, _, _, _ = sample("unused")
    pd.testing.assert_frame_equal(raw, pd.read_parquet(tmp_path / first["files"]["raw"]["path"]))
    storage.verify_files(first["files"], tmp_path)
    before = storage.monitoring_revision("AAPL", tmp_path)
    publish(tmp_path, "test_version_2", close=120.0)
    assert storage.monitoring_revision("AAPL", tmp_path) != before
    active, metadata = storage.load_monitoring("AAPL", tmp_path)
    previous, previous_metadata = storage.load_previous_monitoring("AAPL", tmp_path)
    assert metadata["version_id"] == "test_version_2"
    assert active["Close"].eq(120.0).all()
    assert previous_metadata["version_id"] == "test_version_1"
    assert previous["Close"].eq(100.0).all()


def test_failed_pointer_replace_keeps_matching_old_generation(tmp_path, monkeypatch):
    publish(tmp_path, "test_version_1")
    pointer = tmp_path / "monitoring/AAPL/active.json"
    original_pointer = pointer.read_bytes()
    actual_replace = storage.os.replace

    def fail_active(source, destination):
        if str(destination).endswith("active.json"):
            raise OSError("synthetic interrupted atomic publication")
        return actual_replace(source, destination)

    monkeypatch.setattr(storage.os, "replace", fail_active)
    with pytest.raises(OSError):
        publish(tmp_path, "test_version_2", close=150.0)
    assert pointer.read_bytes() == original_pointer
    clean, metadata = storage.load_monitoring("AAPL", tmp_path)
    assert metadata["version_id"] == "test_version_1"
    assert clean["Close"].eq(100.0).all()


def test_corrupt_saved_file_is_rejected(tmp_path):
    metadata = publish(tmp_path, "test_version_1")
    path = tmp_path / metadata["files"]["clean"]["path"]
    path.write_bytes(b"synthetic corruption")
    with pytest.raises(ValueError, match="SHA-256"):
        storage.load_monitoring("AAPL", tmp_path)


def test_missing_monitoring_and_path_safety(tmp_path):
    assert storage.monitoring_revision("AAPL", tmp_path) == "missing"
    with pytest.raises(FileNotFoundError):
        storage.load_monitoring("AAPL", tmp_path)
    with pytest.raises(ValueError):
        storage.load_monitoring("../MSFT", tmp_path)
    with pytest.raises(ValueError):
        storage.resolve_data_file(tmp_path.resolve(), "../outside.json")


def test_utc_timestamps_require_explicit_timezone():
    with pytest.raises(ValueError):
        storage.utc_iso(datetime(2026, 1, 1))
    assert storage.utc_iso(datetime(2026, 1, 1, tzinfo=timezone.utc)).endswith("+00:00")


@pytest.mark.parametrize("tampering", ["raw", "quarantine", "schema", "ticker"])
def test_monitoring_verifier_requires_schema_identity_and_all_file_roles(tmp_path, tampering):
    publish(tmp_path, "test_version_1")
    pointer_path = tmp_path / "monitoring/AAPL/active.json"
    pointer = storage.read_json(pointer_path)
    metadata_path = tmp_path / pointer["metadata_path"]
    metadata = storage.read_json(metadata_path)
    if tampering in {"raw", "quarantine"}:
        metadata["files"].pop(tampering)
    elif tampering == "schema":
        metadata["schema_version"] = 999
    else:
        metadata["ticker"] = "MSFT"
    storage.write_json(metadata_path, metadata)
    pointer["metadata_sha256"] = storage.sha256_file(metadata_path)
    storage.write_json(pointer_path, pointer)
    with pytest.raises(ValueError):
        storage.load_monitoring("AAPL", tmp_path)


def test_duplicate_original_columns_are_preserved_with_recorded_normalization(tmp_path):
    original = pd.DataFrame([[1.2345678901234567, 2.345678901234567]], columns=["Open", "Open"])
    path = tmp_path / "original.parquet"
    details = storage.save_original_frame(original, path)
    restored_values = pd.read_parquet(path)
    assert restored_values.to_numpy().tolist() == original.to_numpy().tolist()
    assert details["column_normalization"].startswith("positional")
    assert details["column_labels"] == ["'Open'", "'Open'"]
