"""Outcome-independent chronological research partitions and expanding folds.

The date universe must come from *feature eligibility*, before requiring a
historical label.  Consequently equal-price exclusions and the final unlabelled
observation cannot move a boundary.  This module neither reads label values nor
fits preprocessing.  It only carries supplied columns into date-based subsets.
"""

from dataclasses import dataclass
from datetime import date, datetime
from numbers import Number
from typing import Iterable

import pandas as pd


PARTITION_NAMES = ("train", "validation", "test")
AUDIT_COLUMNS = ("RowId", "Ticker", "Date", "TargetDate", "Context", "Reason")
ROUNDING_RULE = "train=floor(70*N/100); validation=floor(15*N/100); test=remaining dates"


@dataclass
class SplitResult:
    """Data subsets and serializable, outcome-free preparation evidence."""

    partitions: dict[str, pd.DataFrame]
    split_manifest: dict
    folds: list[dict]
    fold_manifest: dict
    audit: pd.DataFrame


def _trading_date(value, description: str) -> pd.Timestamp:
    """Preserve the supplied exchange-local date, without conversion to UTC."""
    if value is None or value is pd.NaT or value is pd.NA:
        raise ValueError(f"{description} contains a missing trading date.")
    if isinstance(value, Number) or not isinstance(value, (str, date, datetime, pd.Timestamp)):
        # numpy datetime64 is accepted below through its ISO representation.
        if type(value).__name__ != "datetime64":
            raise ValueError(f"{description} must contain valid trading dates, not {value!r}.")
    try:
        timestamp = pd.Timestamp(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{description} contains an invalid trading date: {value!r}.") from exc
    if pd.isna(timestamp):
        raise ValueError(f"{description} contains a missing trading date.")
    # Daily market observations are identified by the exchange date.  Stripping
    # timezone information after date extraction avoids shifting midnight bars.
    return pd.Timestamp(timestamp.date())


def _normalize_dates(values: Iterable, description: str) -> pd.DatetimeIndex:
    if isinstance(values, (str, bytes)):
        raise ValueError(f"{description} must be a sequence of trading dates.")
    try:
        normalized = [_trading_date(value, description) for value in values]
    except TypeError as exc:
        raise ValueError(f"{description} must be a sequence of trading dates.") from exc
    return pd.DatetimeIndex(normalized, dtype="datetime64[ns]")


def _ordered(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.sort_values(["Date", "Ticker", "RowId"], kind="stable").reset_index(drop=True)


def _iso(value: pd.Timestamp) -> str:
    return value.date().isoformat()


def _date_summary(dates: pd.DatetimeIndex) -> dict:
    return {
        "start_date": _iso(dates[0]),
        "end_date": _iso(dates[-1]),
        "eligible_unique_date_count": int(len(dates)),
    }


def _period_rows(frame: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.DataFrame:
    return frame.loc[frame["Date"].isin(dates)].copy()


def _purge(
    assigned: pd.DataFrame,
    dates: pd.DatetimeIndex,
    context: str,
    reason: str,
) -> tuple[pd.DataFrame, dict, pd.DataFrame]:
    """Retain only examples whose feature and target belong to this period."""
    keep = assigned["TargetDate"].between(dates[0], dates[-1])
    kept = _ordered(assigned.loc[keep].copy())
    removed = assigned.loc[~keep].copy()
    audit = removed.loc[:, ["RowId", "Ticker", "Date", "TargetDate"]].copy()
    audit["Context"] = context
    audit["Reason"] = reason
    per_ticker = {}
    for ticker in sorted(assigned["Ticker"].unique()):
        before = int((assigned["Ticker"] == ticker).sum())
        after = int((kept["Ticker"] == ticker).sum())
        per_ticker[str(ticker)] = {
            "rows_before_boundary_exclusion": before,
            "rows_after_boundary_exclusion": after,
            "boundary_exclusions": before - after,
        }
    summary = {
        **_date_summary(dates),
        "rows_before_boundary_exclusion": int(len(assigned)),
        "rows_after_boundary_exclusion": int(len(kept)),
        "boundary_exclusions": int(len(removed)),
        "exclusion_reasons": {reason: int(len(removed))} if len(removed) else {},
        "per_ticker": per_ticker,
    }
    return kept, summary, audit


def prepare_partitions(eligible_feature_dates: Iterable, labelled: pd.DataFrame) -> SplitResult:
    """Split eligible dates 70/15/15, then prepare three training-only folds.

    ``labelled`` is the eligible, historically labelled table prepared by the
    caller.  Required metadata are RowId, Ticker, Date and TargetDate.  Its Label
    and feature columns are carried unchanged; their values are never consulted.
    All rows on a feature date share one partition, and each target must remain
    inside that partition.  Main and fold exclusions have separate audit contexts
    because one example may be excluded at more than one diagnostic boundary.

    Date inputs may include a time or timezone; the supplied exchange-local
    calendar date is preserved.  Invalid dates, duplicate keys, targets on/before
    their feature dates, and labelled dates absent from the eligibility universe
    fail explicitly.  No randomization, imputation, encoding or scaling occurs.
    """
    if not isinstance(labelled, pd.DataFrame):
        raise ValueError("labelled must be a pandas DataFrame.")
    required = {"RowId", "Ticker", "Date", "TargetDate"}
    missing = sorted(required.difference(labelled.columns))
    if missing:
        raise ValueError(f"Labelled examples are missing required columns: {', '.join(missing)}.")
    dates = _normalize_dates(eligible_feature_dates, "eligible_feature_dates").unique().sort_values()
    count = len(dates)
    train_count, validation_count = (count * 70) // 100, (count * 15) // 100
    test_count = count - train_count - validation_count
    if min(train_count, validation_count, test_count) < 1 or train_count < 4:
        raise ValueError("Insufficient eligible dates: all three partitions need dates and training needs at least four dates for three folds.")

    rows = labelled.copy(deep=True)
    rows["Date"] = _normalize_dates(rows["Date"], "Date")
    rows["TargetDate"] = _normalize_dates(rows["TargetDate"], "TargetDate")
    for column in ("RowId", "Ticker"):
        if rows[column].isna().any() or not rows[column].map(lambda value: isinstance(value, str) and bool(value.strip())).all():
            raise ValueError(f"{column} must contain non-empty strings.")
    if rows["RowId"].duplicated().any() or rows.duplicated(["Ticker", "Date"]).any():
        raise ValueError("Labelled examples must have unique RowId and Ticker/Date keys.")
    if not rows["Date"].isin(dates).all():
        raise ValueError("A labelled feature date is absent from the eligible feature-date universe.")
    if (rows["TargetDate"] <= rows["Date"]).any():
        raise ValueError("Every target trading date must be strictly later than its feature date.")
    rows = _ordered(rows)

    date_periods = {
        "train": dates[:train_count],
        "validation": dates[train_count:train_count + validation_count],
        "test": dates[train_count + validation_count:],
    }
    partitions, period_summaries, audits = {}, {}, []
    assigned_periods = {}
    for name, period_dates in date_periods.items():
        assigned = _period_rows(rows, period_dates)
        assigned_periods[name] = assigned
        kept, summary, audit = _purge(
            assigned, period_dates, f"split/{name}", "target_crosses_partition_boundary"
        )
        partitions[name] = kept
        period_summaries[name] = summary
        audits.append(audit)
    split_manifest = {
        "schema_version": 1,
        "boundary_basis": "unique eligible feature dates before requiring labels or examining outcomes",
        "rounding_rule": ROUNDING_RULE,
        "eligible_unique_date_count": int(count),
        "eligible_date_coverage": _date_summary(dates),
        "labelled_rows_before_boundary_exclusion": int(len(rows)),
        "labelled_rows_after_boundary_exclusion": int(sum(len(frame) for frame in partitions.values())),
        "boundary_exclusions": int(sum(item["boundary_exclusions"] for item in period_summaries.values())),
        "partitions": period_summaries,
        "preprocessing": "none fitted; feature history is calculated before partitioning",
    }

    # Four blocks use the complete training date universe, including eligible
    # dates with no labels.  This cannot move in response to equal-price targets.
    train_dates = date_periods["train"]
    quotient, remainder = divmod(len(train_dates), 4)
    blocks = []
    offset = 0
    for index in range(4):
        size = quotient + (index < remainder)
        blocks.append(train_dates[offset:offset + size])
        offset += size
    fold_outputs, fold_summaries = [], []
    for index in range(3):
        number = index + 1
        fold_train_dates = train_dates[:sum(len(block) for block in blocks[:number])]
        fold_validation_dates = blocks[number]
        fold_frames, fold_summary = {}, {"fold": number}
        for name, period_dates in (("train", fold_train_dates), ("validation", fold_validation_dates)):
            assigned = _period_rows(assigned_periods["train"], period_dates)
            kept, summary, audit = _purge(
                assigned, period_dates, f"fold_{number}/{name}", f"target_crosses_fold_{name}_boundary"
            )
            fold_frames[name] = kept
            fold_summary[name] = summary
            audits.append(audit)
        fold_outputs.append({"fold": number, **fold_frames})
        fold_summaries.append(fold_summary)
    fold_manifest = {
        "schema_version": 1,
        "fold_count": 3,
        "basis": "main training eligible feature-date universe before label and boundary exclusions",
        "block_rounding_rule": "four consecutive blocks; floor(N/4) dates each, with one extra date in each earliest remainder block",
        "blocks": [{"block": index + 1, **_date_summary(block)} for index, block in enumerate(blocks)],
        "folds": fold_summaries,
        "audit_counting": "each context is separate; an example may be excluded in both a main partition and a fold, so do not sum all audit rows as unique global exclusions",
    }
    audit = pd.concat(audits, ignore_index=True).reindex(columns=AUDIT_COLUMNS)
    audit = audit.sort_values(["Context", "Date", "Ticker", "RowId"], kind="stable").reset_index(drop=True)
    return SplitResult(partitions, split_manifest, fold_outputs, fold_manifest, audit)
