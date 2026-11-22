"""Stage 11: the packaged SHAP background gives exactly the same explanations as the training partition.

Deployments (Streamlit Community Cloud, a fresh clone) have no research data, so the dashboard
falls back to models/explanation_background/, a checksum-verified copy of the 256 training rows
the explanation method selects.
"""

import json
import shutil

import numpy as np
import pandas as pd
import pytest

from config.datasets import DATA_ROOT
from src import explanations as ex, prediction, storage

REAL_TRAINING = (DATA_ROOT / "research_derived").exists()


def _no_research_data(monkeypatch, tmp_path):
    monkeypatch.setattr(ex, "research_root", lambda: (tmp_path / "no_research").resolve())


def test_package_records_the_training_data_it_came_from():
    package = json.loads((ex.background_dir() / ex.BACKGROUND_MANIFEST).read_text(encoding="utf-8"))
    metadata = prediction.load_active_metadata()
    assert package["stage3_id"] == metadata["stage3_id"]
    assert package["background_size"] == ex.BACKGROUND_SIZE and package["seed"] == ex.SEED
    assert package["columns"] == metadata["input_columns"]
    assert ex.sha256(ex.background_dir() / ex.BACKGROUND_FILE) == package["background_sha256"]
    assert len(package["background_row_ids"]) == 256 == len(set(package["background_row_ids"]))


def test_without_research_data_the_package_is_used(monkeypatch, tmp_path):
    _no_research_data(monkeypatch, tmp_path)
    reference = ex.source_reference()
    assert "background_path" in reference and "training_path" not in reference
    context = ex.build_context(reference)
    assert context["provenance"]["actual_background_rows"] == 256
    assert context["provenance"]["sampling"].startswith("packaged copy")


@pytest.mark.skipif(not REAL_TRAINING, reason="real research data not present")
def test_packaged_background_is_identical_to_a_fresh_selection():
    reference = ex.source_reference()
    _, metadata, _ = prediction.load_active_model()
    fresh, fresh_ids = ex.select_background(pd.read_parquet(reference["training_path"]), metadata["input_columns"])
    packaged, packaged_ids = ex._packaged_background(
        {"background_path": str(ex.background_dir() / ex.BACKGROUND_FILE),
         "background_sha256": ex.sha256(ex.background_dir() / ex.BACKGROUND_FILE)}, metadata["input_columns"])
    pd.testing.assert_frame_equal(packaged, fresh)
    assert packaged_ids == fresh_ids


@pytest.mark.skipif(not (DATA_ROOT / "monitoring" / "AAPL").exists() or not REAL_TRAINING,
                    reason="real saved data not present")
@pytest.mark.parametrize("ticker", ["AAPL", "MY.1155"])
def test_explanations_are_the_same_from_either_source(ticker, monkeypatch, tmp_path):
    frame, metadata = storage.load_monitoring(ticker)
    result = prediction.predict_monitoring(frame, ticker, storage.monitoring_revision(ticker),
                                           metadata.get("quality_report"))
    assert result["status"] in ("available", "historical")
    full = ex.explain_prediction(ex.build_context(ex.source_reference()), result)
    _no_research_data(monkeypatch, tmp_path)
    packaged = ex.explain_prediction(ex.build_context(ex.source_reference()), result)
    assert packaged["base_value"] == full["base_value"] and packaged["score"] == full["score"]
    np.testing.assert_array_equal([f["contribution"] for f in packaged["features"]],
                                  [f["contribution"] for f in full["features"]])


@pytest.mark.parametrize("tamper, message", [
    ("parquet", "checksum mismatch"),
    ("training", "not made from this model's training data"),
    ("missing", "Neither the training partition"),
])
def test_altered_or_missing_package_withholds_the_explanation(tamper, message, monkeypatch, tmp_path):
    _no_research_data(monkeypatch, tmp_path)
    copy = tmp_path / "package"
    shutil.copytree(ex.background_dir(), copy)
    monkeypatch.setattr(ex, "background_dir", lambda: copy)
    if tamper == "parquet":
        frame = pd.read_parquet(copy / ex.BACKGROUND_FILE)
        frame.loc[0, "rsi14"] += 1.0
        frame.to_parquet(copy / ex.BACKGROUND_FILE, index=False)
    elif tamper == "training":
        manifest = json.loads((copy / ex.BACKGROUND_MANIFEST).read_text(encoding="utf-8"))
        manifest["training_sha256"] = "0" * 64
        (copy / ex.BACKGROUND_MANIFEST).write_text(json.dumps(manifest), encoding="utf-8")
    else:
        (copy / ex.BACKGROUND_MANIFEST).unlink()
    with pytest.raises(ValueError, match=message):
        ex.source_reference()
