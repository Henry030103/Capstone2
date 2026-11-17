"""Synthetic serialization fixtures for the saved-data verification command."""

from datetime import date

import pandas as pd
import pytest

from src.storage import file_record, write_json
from src.validation import clean_history
from src.verify_data import _replay_and_compare


def _synthetic_saved_files(tmp_path):
    raw = pd.DataFrame({
        "Open": [100.1234567890123, 101.1234567890123],
        "High": [102.0, 103.0], "Low": [99.0, 100.0],
        "Close": [101.0, 102.0], "Volume": [12345, 23456],
    }, index=pd.DatetimeIndex(["2016-01-04", "2016-01-05"], tz="America/New_York", name="Date"))
    validation = clean_history(raw, "AAPL", date(2016, 1, 1), date(2016, 1, 5), date(2016, 1, 5))
    clean, quarantine = validation.clean.copy(), validation.quarantine.copy()
    clean["Date"] = clean["Date"].astype("datetime64[ms]")
    quarantine["Date"] = quarantine["Date"].astype("datetime64[ms]")
    raw.to_parquet(tmp_path / "raw.parquet")
    clean.to_parquet(tmp_path / "clean.parquet", index=False)
    quarantine.to_parquet(tmp_path / "quarantine.parquet", index=False)
    write_json(tmp_path / "quality.json", validation.report)
    files = {
        name: file_record(tmp_path / filename, tmp_path)
        for name, filename in {
            "raw": "raw.parquet", "clean": "clean.parquet",
            "quarantine": "quarantine.parquet", "quality": "quality.json",
        }.items()
    }
    return {"files": files}


def test_daily_date_storage_resolution_does_not_change_observations(tmp_path):
    metadata = _synthetic_saved_files(tmp_path)
    result = _replay_and_compare(tmp_path, "AAPL", metadata, date(2016, 1, 5))
    assert result["cleaned_rows"] == 2
    assert result["last_date"] == "2016-01-05"


def test_verification_detects_even_small_changes_in_saved_prices(tmp_path):
    metadata = _synthetic_saved_files(tmp_path)
    clean = pd.read_parquet(tmp_path / "clean.parquet")
    clean.loc[0, "Open"] += 1e-10
    clean.to_parquet(tmp_path / "clean.parquet", index=False)
    with pytest.raises(AssertionError):
        _replay_and_compare(tmp_path, "AAPL", metadata, date(2016, 1, 5))
