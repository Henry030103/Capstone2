"""Small synthetic saved-fold and final-test safeguard checks, never research fits."""

import json

import numpy as np
import pandas as pd
import pytest

from src import prepare_research, train_models
from src.market_calendar import expected_sessions
from src.storage import read_json, sha256_file, write_json


@pytest.fixture
def saved_preparation(tmp_path):
    dates = pd.to_datetime(expected_sessions(pd.Timestamp("2016-01-01").date(),
                                            pd.Timestamp("2016-12-31").date())[:180])
    frames = []
    for index, ticker in enumerate(("AAPL", "MSFT")):
        axis = np.arange(len(dates))
        close = 100 + index * 20 + axis * .02 + np.sin(axis * 1.7)
        frames.append(pd.DataFrame({"Date": dates, "Ticker": ticker,
                                    "Open": close - .1, "High": close + 1,
                                    "Low": close - 1, "Close": close,
                                    "Volume": 10000 + axis * 9}))
    tables, documents = prepare_research.build_preparation(
        pd.concat(frames, ignore_index=True),
        {"snapshot_id": "SYNTHETIC-STAGE4-TEST", "tickers": {
            "AAPL": {"warnings": []}, "MSFT": {"warnings": []}}})
    directory = tmp_path / "derived"
    prepare_research._write_outputs(directory, tables, documents)
    return directory, tables, documents


def test_saved_three_folds_are_consumed_exactly_without_splitting_tickers(saved_preparation):
    directory, tables, documents = saved_preparation
    training = train_models.load_partition("train", directory)
    folds = train_models.load_saved_folds(training, directory)
    assert [fold["fold"] for fold in folds] == [1, 2, 3]
    previous = set()
    for fold in folds:
        for period in ("train", "validation"):
            pd.testing.assert_frame_equal(fold[period], tables[f"folds/fold_{fold['fold']}/{period}.parquet"])
        train, validation = fold["train"], fold["validation"]
        assert set(train["Date"]).isdisjoint(validation["Date"])
        assert train["TargetDate"].max() < validation["Date"].min()
        assert previous <= set(train["RowId"])
        previous = set(train["RowId"])
        assert set(train["RowId"]) <= set(training["RowId"])
        assert set(validation["RowId"]) <= set(training["RowId"])


def test_fold_features_must_equal_main_training_rows(saved_preparation):
    directory, _, _ = saved_preparation
    training = train_models.load_partition("train", directory)
    path = directory / "folds/fold_1/train.parquet"
    rows = pd.read_parquet(path)
    rows.loc[0, "return_1d"] += .123
    rows.to_parquet(path, index=False)
    with pytest.raises(AssertionError):
        train_models.load_saved_folds(training, directory)


def test_fold_target_boundary_violation_is_rejected(saved_preparation):
    directory, _, _ = saved_preparation
    training = train_models.load_partition("train", directory)
    path = directory / "folds/fold_1/train.parquet"
    rows = pd.read_parquet(path)
    end = read_json(directory / "fold_manifest.json")["folds"][0]["train"]["end_date"]
    rows.loc[0, "TargetDate"] = pd.Timestamp(end) + pd.Timedelta(days=1)
    rows.to_parquet(path, index=False)
    with pytest.raises(ValueError, match="Target dates cross"):
        train_models.load_saved_folds(training, directory)


def test_fold_outside_main_training_is_rejected(saved_preparation):
    directory, _, _ = saved_preparation
    training = train_models.load_partition("train", directory)
    first = pd.read_parquet(directory / "folds/fold_1/train.parquet").iloc[0]["RowId"]
    with pytest.raises(ValueError, match="outside the main training"):
        train_models.load_saved_folds(training.loc[training["RowId"].ne(first)].reset_index(drop=True), directory)


def test_exactly_three_saved_folds_required(saved_preparation):
    directory, _, _ = saved_preparation
    manifest = read_json(directory / "fold_manifest.json")
    manifest["folds"] = manifest["folds"][:2]
    write_json(directory / "fold_manifest.json", manifest)
    with pytest.raises(ValueError, match="Exactly three"):
        train_models.load_saved_folds(train_models.load_partition("train", directory), directory)


def test_test_partition_blocked_before_any_disk_read(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("The guard must run before any manifest or parquet read")
    monkeypatch.setattr(train_models, "read_json", forbidden)
    monkeypatch.setattr(train_models.pd, "read_parquet", forbidden)
    with pytest.raises(ValueError, match="separate explicit final-evaluate"):
        train_models.load_partition("test", tmp_path)


def test_explicit_test_access_uses_saved_rows_without_regeneration(saved_preparation):
    directory, tables, _ = saved_preparation
    hashes = {path: sha256_file(path) for path in directory.rglob("*") if path.is_file()}
    result = train_models.load_partition("test", directory, allow_test=True)
    pd.testing.assert_frame_equal(result, tables["partitions/test.parquet"])
    assert {path: sha256_file(path) for path in hashes} == hashes


@pytest.mark.parametrize("field,value,message", [
    ("RowId", "AAPL:2099-01-01", "RowId"),
    ("Label", 2, "target mapping"),
    ("Ticker", "META", "RowId"),
    ("return_1d", np.inf, "Infinite"),
])
def test_saved_row_schema_and_allowlist_checks(saved_preparation, field, value, message):
    directory, tables, documents = saved_preparation
    rows = tables["partitions/train.parquet"].copy()
    rows.loc[0, field] = value
    with pytest.raises(ValueError, match=message):
        train_models.validate_saved_rows(rows, documents["split_manifest.json"]["partitions"]["train"])


def test_reservation_is_exclusive_durable_and_freezes_development(tmp_path):
    train_models.assert_development_allowed(tmp_path)
    marker = train_models.reserve_final_evaluation(tmp_path, {"model_version": "stage4_synthetic"}, "abc123")
    original = marker.read_bytes()
    record = json.loads(original)
    assert record["status"] == "reserved"
    assert record["model_version"] == "stage4_synthetic"
    assert record["selection_sha256"] == "abc123"
    with pytest.raises(FileExistsError):
        train_models.reserve_final_evaluation(tmp_path, {"model_version": "stage4_other"}, "other")
    assert marker.read_bytes() == original
    with pytest.raises(ValueError, match="experiment is frozen"):
        train_models.assert_development_allowed(tmp_path)


def test_develop_guard_runs_before_input_or_training_access(tmp_path, monkeypatch):
    train_models.reserve_final_evaluation(tmp_path, {"model_version": "stage4_synthetic"}, "abc123")
    def forbidden(*args, **kwargs):
        pytest.fail("Frozen development must not inspect input or retrain")
    monkeypatch.setattr(train_models, "verify_selected_inputs", forbidden)
    monkeypatch.setattr(train_models, "fit_pipeline", forbidden)
    with pytest.raises(ValueError, match="experiment is frozen"):
        train_models.develop(root=tmp_path, directory=tmp_path / "not-real")


def test_final_evaluation_guard_precedes_any_model_input_read(tmp_path, monkeypatch):
    train_models.reserve_final_evaluation(tmp_path, {"model_version": "stage4_synthetic"}, "abc123")
    def forbidden(*args, **kwargs):
        pytest.fail("Repeated final evaluation must not read data or model")
    monkeypatch.setattr(train_models, "read_json", forbidden)
    monkeypatch.setattr(train_models, "fit_pipeline", forbidden)
    monkeypatch.setattr(train_models.joblib, "load", forbidden)
    with pytest.raises(ValueError, match="already reserved/completed"):
        train_models.final_evaluate("stage4_synthetic", root=tmp_path)


def test_failure_after_final_reservation_preserves_marker_and_failure_record(saved_preparation, tmp_path, monkeypatch):
    source, _, _ = saved_preparation
    train = train_models.load_partition("train", source)
    validation = train_models.load_partition("validation", source)
    model_root = tmp_path / "models"
    model_root.mkdir()
    version = "stage4_synthetic_failure"
    output = model_root / version
    output.mkdir()
    (source / "manifest.json").write_text("{}", encoding="utf-8")
    record = {"status": "selection_locked", "model_version": version,
              "source_code_sha256": {}, "software_versions": train_models.versions(),
              "stage3_manifest_sha256": sha256_file(source / "manifest.json"),
              "training_rows": train_models.row_identity(train),
              "validation_rows": train_models.row_identity(validation),
              "selected_features": ["return_1d"], "selected_model": "LogisticRegression",
              "selected_parameters": {}}
    write_json(output / "selection_record.json", record)
    write_json(output / "experiment_plan.json", {"synthetic": True})
    write_json(output / "selection_lock.json", {
        "selection_sha256": sha256_file(output / "selection_record.json"),
        "plan_sha256": sha256_file(output / "experiment_plan.json")})
    monkeypatch.setattr(train_models, "verify_selected_inputs", lambda *args: {})
    monkeypatch.setattr(train_models, "fit_pipeline", lambda *args: ("SYNTHETIC-PIPELINE", {"fit_seconds": 0.0}))
    monkeypatch.setattr(train_models, "evaluate_pipeline", lambda *args: (
        {}, np.array([0, 1]), np.array([.3, .7])))
    reads = []
    def partitions(name, directory, **kwargs):
        reads.append(name)
        if name == "test":
            assert (model_root / "stage4_final_test_guard.json").exists()
            assert kwargs.get("allow_test") is True
            raise ValueError("SYNTHETIC failure after reservation")
        return {"train": train, "validation": validation}[name].copy()
    monkeypatch.setattr(train_models, "load_partition", partitions)
    with pytest.raises(ValueError, match="SYNTHETIC failure"):
        train_models.final_evaluate(version, root=model_root, directory=source)
    assert reads == ["train", "validation", "test"]
    marker = model_root / "stage4_final_test_guard.json"
    original = marker.read_bytes()
    assert read_json(marker)["status"] == "reserved"
    assert "SYNTHETIC failure" in read_json(output / "final_evaluation_failure.json")["error"]
    with pytest.raises(ValueError, match="already reserved/completed"):
        train_models.final_evaluate(version, root=model_root, directory=source)
    assert marker.read_bytes() == original
    assert reads == ["train", "validation", "test"]


def test_selection_tampering_fails_before_final_test_read(tmp_path, monkeypatch):
    version = "stage4_synthetic"
    directory = tmp_path / version
    directory.mkdir()
    write_json(directory / "selection_record.json", {"status": "selection_locked", "model_version": version})
    write_json(directory / "selection_lock.json", {"selection_sha256": "not-the-current-hash"})
    def forbidden(*args, **kwargs):
        pytest.fail("Tampered selection must never reach partition reads")
    monkeypatch.setattr(train_models, "load_partition", forbidden)
    with pytest.raises(ValueError, match="locked selection record checksum/status changed"):
        train_models.final_evaluate(version, root=tmp_path)
    assert not (tmp_path / "stage4_final_test_guard.json").exists()


def test_final_cli_requires_confirmation_before_dispatch(monkeypatch):
    monkeypatch.setattr(train_models.sys, "argv", ["train_models", "final-evaluate", "--model-version", "stage4_synthetic"])
    monkeypatch.setattr(train_models, "final_evaluate", lambda *args, **kwargs: pytest.fail("Missing explicit option must not dispatch"))
    with pytest.raises(SystemExit) as error:
        train_models.main()
    assert error.value.code == 2


def test_ordinary_cli_dispatches_only_development(monkeypatch):
    calls = []
    monkeypatch.setattr(train_models.sys, "argv", ["train_models", "develop"])
    monkeypatch.setattr(train_models, "develop", lambda: calls.append("develop"))
    monkeypatch.setattr(train_models, "final_evaluate", lambda *args, **kwargs: pytest.fail("Ordinary command must not evaluate test"))
    train_models.main()
    assert calls == ["develop"]


def test_refit_union_preserves_existing_boundary_exclusions(saved_preparation):
    directory, tables, _ = saved_preparation
    training = train_models.load_partition("train", directory)
    validation = train_models.load_partition("validation", directory)
    combined = pd.concat([training, validation], ignore_index=True)
    assert set(combined["RowId"]) == set(training["RowId"]) | set(validation["RowId"])
    assert len(combined) == len(training) + len(validation)
    excluded = tables["excluded_rows.parquet"]
    boundary = excluded.loc[excluded["Context"].isin(["split/train", "split/validation"]) &
                            excluded["Reason"].eq("target_crosses_partition_boundary"), "RowId"]
    assert len(boundary) == 4
    assert set(boundary).isdisjoint(combined["RowId"])
