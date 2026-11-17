"""Synthetic-only preparation I/O, provenance and reproducibility checks."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from config.features import FEATURE_COLUMNS
from src import prepare_research as preparation
from src.market_calendar import expected_sessions
from src.storage import read_json, sha256_file, write_json


def synthetic_research():
    dates = pd.to_datetime(expected_sessions(pd.Timestamp("2016-01-01").date(), pd.Timestamp("2016-12-31").date())[:200])
    frames = []
    for offset, ticker in ((0, "AAPL"), (40, "MSFT")):
        close = np.arange(200, dtype=float) / 5 + 100 + offset
        frames.append(pd.DataFrame({"Date": dates, "Ticker": ticker, "Open": close - .1,
                                    "High": close + 1, "Low": close - 1, "Close": close,
                                    "Volume": np.arange(200) + 10000}))
    return pd.concat(frames, ignore_index=True)


def provenance():
    return {"snapshot_id": "SYNTHETIC-TEST-SNAPSHOT", "tickers": {"AAPL": {"warnings": []}, "MSFT": {"warnings": []}}}


def test_full_trace_inference_and_ten_feature_whitelist():
    original = synthetic_research()
    before = original.copy(deep=True)
    tables, documents = preparation.build_preparation(original, provenance())
    pd.testing.assert_frame_equal(original, before)
    assert len(tables["features_full.parquet"]) == 400
    assert documents["feature_definitions.json"]["model_input_columns"] == list(FEATURE_COLUMNS)
    assert len(FEATURE_COLUMNS) == 10
    assert not set(FEATURE_COLUMNS).intersection(preparation.MODEL_METADATA)
    assert "NextClose" not in tables["features_full.parquet"]
    assert "Label" not in tables["inference_eligible.parquet"]
    assert "NextClose" not in tables["inference_eligible.parquet"]
    for ticker, rows in tables["features_full.parquet"].groupby("Ticker"):
        assert rows["Warmup"].sum() == 59
        assert rows["FeatureEligible"].sum() == 141
        final_date = rows["Date"].max()
        assert final_date in set(tables["inference_eligible.parquet"].loc[lambda f: f["Ticker"].eq(ticker), "Date"])
        assert final_date not in set(tables["model_ready.parquet"].loc[lambda f: f["Ticker"].eq(ticker), "Date"])
        counts = documents["preparation_report.json"]["per_ticker"][ticker]
        assert counts["original_rows"] == counts["final_model_rows"] + counts["excluded_from_model_rows"]
        assert counts["boundary_excluded_rows"] == 2
        assert counts["last_observation_label_status"] == "final_without_target"
    assert np.isfinite(tables["model_ready.parquet"][list(FEATURE_COLUMNS)].to_numpy()).all()
    for name in ("train", "validation", "test"):
        frame = tables[f"partitions/{name}.parquet"]
        end = documents["split_manifest.json"]["partitions"][name]["end_date"]
        assert frame["TargetDate"].max() <= pd.Timestamp(end)


def test_serialized_outputs_are_byte_reproducible(tmp_path):
    first_tables, first_documents = preparation.build_preparation(synthetic_research(), provenance())
    second_tables, second_documents = preparation.build_preparation(synthetic_research(), provenance())
    first = preparation._write_outputs(tmp_path / "first", first_tables, first_documents)
    second = preparation._write_outputs(tmp_path / "second", second_tables, second_documents)
    assert {name: item["sha256"] for name, item in first.items()} == {name: item["sha256"] for name, item in second.items()}


def test_version_reuse_and_corruption_preserve_source_and_prior_outputs(tmp_path, monkeypatch):
    source = tmp_path / "synthetic-input.parquet"
    synthetic_research().to_parquet(source, index=False)
    original_sha = sha256_file(source)

    def load_inputs(snapshot_id, data_root):
        return pd.read_parquet(source), {**provenance(), "manifest_sha256": "synthetic", "path": str(source), "sha256": sha256_file(source)}

    monkeypatch.setattr(preparation, "load_research_inputs", load_inputs)
    output_root = tmp_path / "derived"
    first = preparation.prepare_research("SYNTHETIC-TEST-SNAPSHOT", data_root=tmp_path, output_root=output_root, verify_reproducibility=True)
    assert first["status"] == "prepared" and first["reproducibility_verified"]
    directory = Path(first["output_directory"])
    hashes = {path.relative_to(directory): sha256_file(path) for path in directory.rglob("*") if path.is_file()}
    second = preparation.prepare_research("SYNTHETIC-TEST-SNAPSHOT", data_root=tmp_path, output_root=output_root)
    assert second["status"] == "reused" and second["run_id"] == first["run_id"]
    assert {path.relative_to(directory): sha256_file(path) for path in directory.rglob("*") if path.is_file()} == hashes
    assert sha256_file(source) == original_sha
    target = directory / "partitions/train.parquet"
    target.write_bytes(target.read_bytes() + b"SYNTHETIC-CORRUPTION")
    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        preparation.prepare_research("SYNTHETIC-TEST-SNAPSHOT", data_root=tmp_path, output_root=output_root)
    assert sha256_file(source) == original_sha


def test_missing_output_roles_and_schema_are_rejected(tmp_path, monkeypatch):
    monkeypatch.setattr(preparation, "load_research_inputs", lambda *args: (synthetic_research(), provenance()))
    result = preparation.prepare_research("SYNTHETIC-TEST-SNAPSHOT", data_root=tmp_path, output_root=tmp_path / "derived")
    directory = Path(result["output_directory"])
    manifest = read_json(directory / "manifest.json")
    del manifest["files"]["features_full.parquet"]
    write_json(directory / "manifest.json", manifest)
    with pytest.raises(ValueError, match="required output"):
        preparation.verify_prepared_run(directory)
    manifest["schema_version"] = 999
    write_json(directory / "manifest.json", manifest)
    with pytest.raises(ValueError, match="schema or feature version"):
        preparation.verify_prepared_run(directory)


def test_failed_staging_write_does_not_block_safe_retry(tmp_path, monkeypatch):
    monkeypatch.setattr(preparation, "load_research_inputs", lambda *args: (synthetic_research(), provenance()))
    original_writer = preparation._write_outputs
    calls = []

    def fail_once(*args):
        calls.append(1)
        if len(calls) == 1:
            raise OSError("Synthetic temporary serialization failure")
        return original_writer(*args)

    monkeypatch.setattr(preparation, "_write_outputs", fail_once)
    output = tmp_path / "derived"
    with pytest.raises(OSError, match="Synthetic"):
        preparation.prepare_research("SYNTHETIC-TEST-SNAPSHOT", data_root=tmp_path, output_root=output)
    result = preparation.prepare_research("SYNTHETIC-TEST-SNAPSHOT", data_root=tmp_path, output_root=output)
    assert result["status"] == "prepared"
    assert preparation.verify_prepared_run(Path(result["output_directory"]))["status"] == "complete"
