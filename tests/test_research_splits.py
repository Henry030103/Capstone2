"""Synthetic chronological split fixtures; no downloaded data are changed."""

import json

import pandas as pd
from pandas.testing import assert_frame_equal
import pytest

from src.research_splits import prepare_partitions


def synthetic_examples(count=40):
    """An artificial business-date sequence, with the last date unlabelled."""
    dates = pd.bdate_range("2024-01-02", periods=count)
    records = []
    for index in range(count - 1):
        for ticker in ("AAPL", "MSFT"):
            records.append({
                "RowId": f"{ticker}:{dates[index].date().isoformat()}",
                "Ticker": ticker, "Date": dates[index],
                "TargetDate": dates[index + 1],
                "CurrentClose": 100.0 + index,
                "NextClose": 101.0 + index,
                "Label": index % 2,
                "return_1d": 0.01 + index / 10000,
            })
    return dates, pd.DataFrame(records)


def ranges(manifest):
    return {
        name: (details["start_date"], details["end_date"], details["eligible_unique_date_count"])
        for name, details in manifest["partitions"].items()
    }


def test_independent_expected_date_partitions_and_boundary_counts():
    dates, examples = synthetic_examples()
    result = prepare_partitions(dates, examples)
    # 40 unique eligible dates -> 28/6/6 dates, independently of 78 labels.
    expected = {
        "train": (dates[0], dates[27], 28, 56, 54),
        "validation": (dates[28], dates[33], 6, 12, 10),
        "test": (dates[34], dates[39], 6, 10, 10),
    }
    for name, (start, end, date_count, before, after) in expected.items():
        report = result.split_manifest["partitions"][name]
        assert report["start_date"] == start.date().isoformat()
        assert report["end_date"] == end.date().isoformat()
        assert report["eligible_unique_date_count"] == date_count
        assert report["rows_before_boundary_exclusion"] == before
        assert report["rows_after_boundary_exclusion"] == after
        assert len(result.partitions[name]) == after
        assert result.partitions[name]["Date"].between(start, end).all()
        assert result.partitions[name]["TargetDate"].between(start, end).all()
        assert report["per_ticker"]["AAPL"]["rows_after_boundary_exclusion"] == after // 2
    assert result.split_manifest["boundary_exclusions"] == 4
    assert set(result.audit.loc[result.audit["Context"] == "split/train", "Date"]) == {dates[27]}
    assert set(result.audit.loc[result.audit["Context"] == "split/validation", "Date"]) == {dates[33]}
    # The last unlabelled date still defines coverage, rather than shrinking test.
    assert result.split_manifest["partitions"]["test"]["end_date"] == dates[-1].date().isoformat()


def test_boundaries_ignore_label_values_equality_exclusions_and_input_order():
    dates, examples = synthetic_examples()
    baseline = prepare_partitions(dates, examples)
    changed = examples.iloc[::-1].copy()
    changed["Label"] = "values are deliberately not inspected"
    changed = changed.loc[changed["Date"] != dates[20]]
    result = prepare_partitions(list(reversed(dates)) + [dates[0]], changed)
    assert ranges(result.split_manifest) == ranges(baseline.split_manifest)
    assert result.fold_manifest["blocks"] == baseline.fold_manifest["blocks"]
    assert [(item["train"]["start_date"], item["train"]["end_date"], item["validation"]["start_date"], item["validation"]["end_date"])
            for item in result.fold_manifest["folds"]] == [
                (item["train"]["start_date"], item["train"]["end_date"], item["validation"]["start_date"], item["validation"]["end_date"])
                for item in baseline.fold_manifest["folds"]
            ]


def test_three_expanding_folds_have_independently_expected_ranges():
    dates, examples = synthetic_examples()
    result = prepare_partitions(dates, examples)
    prior_training_ids = set()
    for fold_number, train_end, validation_start, validation_end, expected_train_rows in (
        (1, 6, 7, 13, 12), (2, 13, 14, 20, 26), (3, 20, 21, 27, 40),
    ):
        fold = result.folds[fold_number - 1]
        report = result.fold_manifest["folds"][fold_number - 1]
        assert fold["fold"] == fold_number
        assert report["train"]["start_date"] == dates[0].date().isoformat()
        assert report["train"]["end_date"] == dates[train_end].date().isoformat()
        assert report["validation"]["start_date"] == dates[validation_start].date().isoformat()
        assert report["validation"]["end_date"] == dates[validation_end].date().isoformat()
        assert len(fold["train"]) == expected_train_rows
        assert len(fold["validation"]) == 12
        assert fold["train"]["TargetDate"].max() <= dates[train_end]
        assert fold["validation"]["TargetDate"].between(dates[validation_start], dates[validation_end]).all()
        assert fold["train"]["Date"].max() < fold["validation"]["Date"].min()
        assert prior_training_ids.issubset(set(fold["train"]["RowId"]))
        prior_training_ids = set(fold["train"]["RowId"])
        assert set(fold["train"]["RowId"]).isdisjoint(set(fold["validation"]["RowId"]))
    # Main training's final targets are checked again in fold 3 validation.
    contextual = result.audit.loc[result.audit["RowId"] == f"AAPL:{dates[27].date().isoformat()}"]
    assert set(contextual["Context"]) == {"split/train", "fold_3/validation"}


def test_non_divisible_counts_use_floor_and_earliest_remainder_blocks():
    dates, examples = synthetic_examples(43)
    result = prepare_partitions(dates, examples)
    assert [item["eligible_unique_date_count"] for item in result.split_manifest["partitions"].values()] == [30, 6, 7]
    assert [block["eligible_unique_date_count"] for block in result.fold_manifest["blocks"]] == [8, 8, 7, 7]
    assert result.fold_manifest["blocks"][1]["start_date"] == dates[8].date().isoformat()
    assert result.fold_manifest["blocks"][-1]["end_date"] == dates[29].date().isoformat()


def test_rows_remain_grouped_sorted_and_unique_without_changing_features():
    dates, examples = synthetic_examples()
    unordered = examples.iloc[::-1].copy()
    result = prepare_partitions(dates, unordered)
    assignment = {}
    for name, frame in result.partitions.items():
        assert not frame.duplicated(["Ticker", "Date"]).any()
        assert list(zip(frame["Date"], frame["Ticker"])) == sorted(zip(frame["Date"], frame["Ticker"]))
        for feature_date in frame["Date"].unique():
            assert feature_date not in assignment
            assignment[feature_date] = name
        assert frame.groupby("Date")["Ticker"].nunique().eq(2).all()
        expected_values = examples.set_index("RowId").loc[frame["RowId"], "return_1d"]
        assert frame["return_1d"].tolist() == expected_values.tolist()


def test_exchange_local_dates_preserved_when_time_and_timezone_are_present():
    dates, examples = synthetic_examples()
    aware_dates = dates.tz_localize("America/New_York") + pd.Timedelta(hours=23)
    examples["Date"] = examples["Date"].dt.tz_localize("America/New_York") + pd.Timedelta(hours=23)
    examples["TargetDate"] = examples["TargetDate"].dt.tz_localize("America/New_York") + pd.Timedelta(hours=23)
    result = prepare_partitions(aware_dates, examples)
    assert result.split_manifest["partitions"]["train"]["start_date"] == "2024-01-02"
    assert result.partitions["train"]["Date"].dt.tz is None
    assert result.partitions["train"]["Date"].dt.hour.eq(0).all()
    assert result.partitions["train"]["Date"].min() == dates[0]


def test_reproducible_manifests_and_input_frames_are_immutable():
    dates, examples = synthetic_examples()
    original = examples.copy(deep=True)
    first = prepare_partitions(dates, examples)
    second = prepare_partitions(dates, examples)
    assert_frame_equal(examples, original)
    assert first.split_manifest == second.split_manifest
    assert first.fold_manifest == second.fold_manifest
    json.dumps(first.split_manifest, allow_nan=False)
    json.dumps(first.fold_manifest, allow_nan=False)
    for name in ("train", "validation", "test"):
        assert_frame_equal(first.partitions[name], second.partitions[name])
    assert_frame_equal(first.audit, second.audit)


def test_empty_label_table_does_not_move_eligible_date_boundaries():
    dates, examples = synthetic_examples()
    result = prepare_partitions(dates, examples.iloc[:0])
    assert all(frame.empty for frame in result.partitions.values())
    assert result.audit.empty
    assert result.split_manifest["eligible_unique_date_count"] == 40
    assert result.split_manifest["partitions"]["train"]["end_date"] == dates[27].date().isoformat()


@pytest.mark.parametrize("count", [0, 1, 4, 6])
def test_insufficient_eligible_date_universe_fails_clearly(count):
    dates, examples = synthetic_examples(10)
    with pytest.raises(ValueError, match="Insufficient eligible dates"):
        prepare_partitions(dates[:count], examples.iloc[:0])


@pytest.mark.parametrize("issue,match", [
    ("unknown_date", "absent from"),
    ("same_target_date", "strictly later"),
    ("earlier_target_date", "strictly later"),
    ("missing_target", "missing trading date"),
    ("invalid_date", "invalid trading date"),
    ("numeric_date", "valid trading dates"),
    ("duplicate_key", "unique RowId"),
    ("empty_ticker", "Ticker must"),
    ("empty_row_id", "RowId must"),
    ("missing_column", "missing required columns"),
])
def test_malformed_metadata_fails_instead_of_silent_exclusion(issue, match):
    dates, examples = synthetic_examples()
    if issue == "unknown_date":
        examples.loc[0, "Date"] = dates[0] - pd.Timedelta(days=100)
    elif issue == "same_target_date":
        examples.loc[0, "TargetDate"] = examples.loc[0, "Date"]
    elif issue == "earlier_target_date":
        examples.loc[0, "TargetDate"] = dates[0] - pd.Timedelta(days=1)
    elif issue == "missing_target":
        examples.loc[0, "TargetDate"] = pd.NaT
    elif issue == "invalid_date":
        examples["Date"] = examples["Date"].astype(object)
        examples.loc[0, "Date"] = "not-a-date"
    elif issue == "numeric_date":
        examples["Date"] = examples["Date"].astype(object)
        examples.loc[0, "Date"] = 12345
    elif issue == "duplicate_key":
        examples = pd.concat([examples, examples.iloc[[0]]], ignore_index=True)
    elif issue == "empty_ticker":
        examples.loc[0, "Ticker"] = " "
    elif issue == "empty_row_id":
        examples.loc[0, "RowId"] = ""
    else:
        examples = examples.drop(columns="TargetDate")
    with pytest.raises(ValueError, match=match):
        prepare_partitions(dates, examples)
