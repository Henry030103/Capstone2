"""Stage 7 prediction history: append-only forecasts and later outcomes.

Every forecast is stored once in a local SQLite database and is never edited or
deleted (database triggers enforce this). Outcomes live in a separate table and
are attached only after the target exchange session has closed and the saved
daily data contains it. Two kinds of rows are kept strictly apart:

``recorded``
    Saved before the target session *opened*, using the forecast that the
    dashboard (or the ``record`` command) actually produced at that time.
``retrospective``
    Calculated afterwards from saved history, only for input dates after the
    locked research period and only for targets that have already completed.

All database access goes through this module so the storage backend can be
replaced later (for example by an external database for deployment).
"""

from __future__ import annotations

import argparse
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
import json
import math
import os
from pathlib import Path
import sqlite3
import warnings

import numpy as np
import pandas as pd

from config.datasets import DATA_ROOT, PROJECT_ROOT
from config.stocks import RESEARCH_STOCKS
from src import market_calendar


HISTORY_SCHEMA_VERSION = 1
DATABASE_ENV = "CAPSTONE_HISTORY_DB"
DEFAULT_DATABASE = DATA_ROOT / "history" / "predictions.sqlite3"
# Stage 11: a hosted copy starts with no saved data. On its first start it copies this committed
# snapshot of the laptop's history (python -m src.history snapshot). An existing database is never replaced.
SNAPSHOT_PATH = PROJECT_ROOT / "deploy" / "history_snapshot.sqlite3"
BUSY_TIMEOUT_SECONDS = 10
RECORDED, RETROSPECTIVE = "recorded", "retrospective"
KINDS = (RECORDED, RETROSPECTIVE)
STATUSES = ("pending", "correct", "incorrect", "unresolvable")
DIRECTIONS = {0: "Bearish", 1: "Bullish"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_info (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS predictions (
    prediction_id INTEGER PRIMARY KEY,
    kind TEXT NOT NULL CHECK (kind IN ('recorded', 'retrospective')),
    ticker TEXT NOT NULL,
    input_date TEXT NOT NULL,
    target_date TEXT NOT NULL,
    label INTEGER NOT NULL CHECK (label IN (0, 1)),
    direction TEXT NOT NULL CHECK (direction IN ('Bearish', 'Bullish')),
    probability_bullish REAL NOT NULL CHECK (probability_bullish BETWEEN 0 AND 1),
    probability_bearish REAL NOT NULL CHECK (probability_bearish BETWEEN 0 AND 1),
    model_version TEXT NOT NULL,
    model_revision TEXT NOT NULL,
    monitoring_revision TEXT NOT NULL,
    features_json TEXT NOT NULL,
    generated_at_utc TEXT NOT NULL,
    recorded_at_utc TEXT NOT NULL,
    target_open_utc TEXT NOT NULL,
    target_close_utc TEXT NOT NULL,
    CHECK (target_date > input_date),
    UNIQUE (ticker, input_date, target_date, model_version, kind)
);
CREATE TABLE IF NOT EXISTS outcomes (
    prediction_id INTEGER PRIMARY KEY REFERENCES predictions (prediction_id),
    status TEXT NOT NULL CHECK (status IN ('correct', 'incorrect', 'unresolvable')),
    reason TEXT NOT NULL,
    input_close REAL,
    target_close REAL,
    actual_label INTEGER CHECK (actual_label IS NULL OR actual_label IN (0, 1)),
    resolved_at_utc TEXT NOT NULL,
    resolving_monitoring_revision TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS predictions_ticker_dates ON predictions (ticker, target_date);
CREATE TRIGGER IF NOT EXISTS predictions_no_update BEFORE UPDATE ON predictions
BEGIN SELECT RAISE(ABORT, 'predictions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS predictions_no_delete BEFORE DELETE ON predictions
BEGIN SELECT RAISE(ABORT, 'predictions are append-only'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_update BEFORE UPDATE ON outcomes
BEGIN SELECT RAISE(ABORT, 'outcomes are final once resolved'); END;
CREATE TRIGGER IF NOT EXISTS outcomes_no_delete BEFORE DELETE ON outcomes
BEGIN SELECT RAISE(ABORT, 'outcomes are final once resolved'); END;
"""


class HistoryError(RuntimeError):
    """A forecast cannot be stored or the history database cannot be used safely."""


# --------------------------------------------------------------------------- database

def database_path(path: Path | str | None = None) -> Path:
    if path is not None:
        return Path(path)
    override = os.environ.get(DATABASE_ENV)
    return Path(override) if override else DEFAULT_DATABASE


def _seed_from_snapshot(target: Path) -> None:
    """Default database only: start a new (hosted) copy from the committed history snapshot."""
    if target.exists() or not SNAPSHOT_PATH.exists():
        return
    target.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(f"file:{SNAPSHOT_PATH.as_posix()}?mode=ro", uri=True)) as source, \
            closing(sqlite3.connect(target)) as destination:
        source.backup(destination)


def connect(path: Path | str | None = None) -> sqlite3.Connection:
    """Open (creating if needed) the history database and check its schema version."""
    target = database_path(path)
    try:
        if path is None and not os.environ.get(DATABASE_ENV):
            _seed_from_snapshot(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(target, timeout=BUSY_TIMEOUT_SECONDS)
    except (OSError, sqlite3.Error) as error:
        raise HistoryError(f"The prediction history database could not be opened: {error}") from error
    try:
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {BUSY_TIMEOUT_SECONDS * 1000}")
        connection.executescript(SCHEMA)
        with connection:
            connection.execute("INSERT OR IGNORE INTO schema_info (key, value) VALUES ('schema_version', ?)",
                               (str(HISTORY_SCHEMA_VERSION),))
        version = connection.execute("SELECT value FROM schema_info WHERE key = 'schema_version'").fetchone()[0]
        if version != str(HISTORY_SCHEMA_VERSION):
            raise HistoryError(f"Unsupported prediction history schema version {version}.")
        return connection
    except sqlite3.Error as error:
        connection.close()
        raise HistoryError(f"The prediction history database is unusable: {error}") from error
    except HistoryError:
        connection.close()
        raise


# --------------------------------------------------------------------------- helpers

def _utc(value: datetime | str, name: str) -> datetime:
    instant = datetime.fromisoformat(value) if isinstance(value, str) else value
    if not isinstance(instant, datetime) or instant.tzinfo is None or instant.utcoffset() is None:
        raise HistoryError(f"{name} must be a timezone-aware time.")
    return instant.astimezone(timezone.utc)


def _now(now: datetime | None) -> datetime:
    return _utc(datetime.now(timezone.utc) if now is None else now, "The current time")


def _date(value, name: str) -> date:
    try:
        return value if isinstance(value, date) and not isinstance(value, datetime) else date.fromisoformat(str(value))
    except ValueError as error:
        raise HistoryError(f"{name} is not a valid date.") from error


def session_times(day: date) -> tuple[datetime, datetime]:
    """Official UTC open and close of one exchange session (early closes included)."""
    schedule = market_calendar.session_schedule(day, day)
    if schedule.empty:
        raise HistoryError(f"{day.isoformat()} is not an exchange trading session.")
    row = schedule.iloc[0]
    return (pd.Timestamp(row["market_open"]).to_pydatetime().astimezone(timezone.utc),
            pd.Timestamp(row["market_close"]).to_pydatetime().astimezone(timezone.utc))


def following_session(day: date) -> date:
    sessions = market_calendar.expected_sessions(day + timedelta(days=1), day + timedelta(days=30))
    if not sessions:
        raise HistoryError(f"No exchange session follows {day.isoformat()}.")
    return sessions[0]


def research_end(metadata: dict) -> date:
    """Last research target date; retrospective inputs must come strictly after it."""
    try:
        coverage = metadata["test_coverage"]
        return max(date.fromisoformat(coverage["target_end"]), date.fromisoformat(coverage["feature_end"]))
    except (KeyError, TypeError, ValueError) as error:
        raise HistoryError("The model metadata does not state where the research period ended.") from error


def _features_json(features: dict, ticker: str) -> str:
    if not isinstance(features, dict) or not features:
        raise HistoryError("The forecast's input feature values are missing.")
    clean: dict = {}
    for key, value in features.items():
        if key == "Ticker":
            if str(value) != ticker:
                raise HistoryError("The stored inputs belong to a different stock.")
            clean[key] = ticker
            continue
        number = float(value)
        if not math.isfinite(number):
            raise HistoryError(f"Input feature {key} is not finite.")
        clean[str(key)] = number
    return json.dumps(clean, sort_keys=True, allow_nan=False)


def _text(result: dict, key: str) -> str:
    value = result.get(key)
    if not isinstance(value, str) or not value.strip():
        raise HistoryError(f"The forecast is missing {key}.")
    return value


# --------------------------------------------------------------------------- recording

def record_prediction(
    result: dict, kind: str = RECORDED, *, now: datetime | None = None,
    path: Path | str | None = None, research_end_date: date | None = None,
) -> dict:
    """Store one forecast once. Returns ``{"status": "saved" | "already_saved", ...}``.

    ``recorded`` rows must be saved before the target session opens.
    ``retrospective`` rows require a completed target and an input date strictly
    after ``research_end_date``.
    """
    if kind not in KINDS:
        raise HistoryError(f"Unknown history kind {kind!r}.")
    if not isinstance(result, dict):
        raise HistoryError("No forecast was supplied.")
    instant = _now(now)
    ticker = str(result.get("ticker", "")).strip().upper()
    if ticker not in RESEARCH_STOCKS:
        raise HistoryError("Only forecasts for the five evaluated stocks are stored.")
    input_day = _date(result.get("input_date"), "The input date")
    target_day = _date(result.get("target_date"), "The target date")
    if target_day != following_session(input_day):
        raise HistoryError("The target date is not the exchange session after the input date.")
    try:
        bullish = float(result["probabilities"]["Bullish"])
        bearish = float(result["probabilities"]["Bearish"])
    except (KeyError, TypeError, ValueError) as error:
        raise HistoryError("The forecast probabilities are missing.") from error
    if not all(math.isfinite(p) and 0 <= p <= 1 for p in (bullish, bearish)) or not math.isclose(bullish + bearish, 1.0, abs_tol=1e-9):
        raise HistoryError("The forecast probabilities are invalid.")
    label = int(bullish >= 0.50)
    if result.get("direction") != DIRECTIONS[label]:
        raise HistoryError("The forecast direction does not match its probabilities.")
    generated = _utc(_text(result, "generated_at_utc"), "The generation time")
    _, input_close = session_times(input_day)
    target_open, target_close = session_times(target_day)
    if generated < input_close:
        raise HistoryError("The forecast was generated before its input session closed.")
    if generated > instant + timedelta(minutes=1):
        raise HistoryError("The forecast generation time is in the future.")
    if kind == RECORDED and instant >= target_open:
        raise HistoryError(
            "The target session has already opened, so this would not be a genuine advance record."
        )
    if kind == RETROSPECTIVE:
        if research_end_date is None or input_day <= research_end_date:
            raise HistoryError("Retrospective forecasts are only stored after the locked research period.")
        if target_close > instant:
            raise HistoryError("Retrospective forecasts require a completed target session.")
    row = (
        kind, ticker, input_day.isoformat(), target_day.isoformat(), label, DIRECTIONS[label],
        bullish, bearish, _text(result, "model_version"), _text(result, "model_revision"),
        _text(result, "monitoring_revision"), _features_json(result.get("explanation_input"), ticker),
        generated.isoformat(), instant.isoformat(), target_open.isoformat(), target_close.isoformat(),
    )
    try:
        with closing(connect(path)) as connection, connection:
            cursor = connection.execute(
                """INSERT OR IGNORE INTO predictions (
                       kind, ticker, input_date, target_date, label, direction,
                       probability_bullish, probability_bearish, model_version, model_revision,
                       monitoring_revision, features_json, generated_at_utc, recorded_at_utc,
                       target_open_utc, target_close_utc)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", row)
            saved = cursor.rowcount == 1
            prediction_id = connection.execute(
                """SELECT prediction_id FROM predictions WHERE ticker = ? AND input_date = ?
                   AND target_date = ? AND model_version = ? AND kind = ?""",
                (ticker, row[2], row[3], row[8], kind)).fetchone()[0]
    except sqlite3.Error as error:
        raise HistoryError(f"The forecast could not be saved: {error}") from error
    return {"status": "saved" if saved else "already_saved", "prediction_id": prediction_id, "kind": kind}


def retrospective_results(
    frame: pd.DataFrame, ticker: str, pipeline: object, metadata: dict,
    monitoring_revision: str, model_revision: str, *, now: datetime | None = None,
) -> list[dict]:
    """Forecasts for every eligible post-research input whose target has completed."""
    from src import prediction
    from src.features import compute_features

    instant = _now(now)
    ticker = prediction.checked_ticker(ticker)
    prediction.validate_model_metadata(metadata)
    boundary = research_end(metadata)
    if frame.empty or set(frame["Ticker"].astype(str)) != {ticker}:
        raise HistoryError("The monitoring history does not belong exclusively to the selected stock.")
    calculated = compute_features(frame)
    completed = market_calendar.latest_completed_session(instant)
    first, last = calculated["Date"].min().date(), calculated["Date"].max().date()
    sessions = market_calendar.expected_sessions(first, last + timedelta(days=30))
    following = {day: sessions[position + 1] for position, day in enumerate(sessions[:-1])}
    generated = instant.isoformat()
    results: list[dict] = []
    for index in calculated.index:
        record = calculated.loc[index]
        day = record["Date"].date()
        if day <= boundary or not bool(record["FeatureEligible"]) or day not in following:
            continue
        target = following[day]
        if target > completed:
            continue
        row = calculated.loc[[index], metadata["input_columns"]].reset_index(drop=True)
        if not np.isfinite(row[metadata["selected_features"]].to_numpy(dtype=float)).all():
            continue
        inference = prediction.infer_from_row(pipeline, row)
        results.append({**inference, "ticker": ticker, "input_date": day.isoformat(),
                        "target_date": target.isoformat(), "explanation_input": row.iloc[0].to_dict(),
                        "model_version": metadata["model_version"], "model_revision": model_revision,
                        "monitoring_revision": monitoring_revision, "generated_at_utc": generated})
    return results


# --------------------------------------------------------------------------- outcomes

def _close_lookup(frame: pd.DataFrame, ticker: str) -> dict[date, float]:
    if frame.empty or "Date" not in frame or "Close" not in frame:
        raise HistoryError("No saved daily prices are available to resolve outcomes.")
    if set(frame["Ticker"].astype(str)) != {ticker}:
        raise HistoryError("The daily prices do not belong exclusively to the selected stock.")
    dates = pd.to_datetime(frame["Date"]).dt.date
    return dict(zip(dates, frame["Close"].astype(float)))


def outcome_for(label: int, input_close: float | None, target_close: float | None) -> tuple[str, str, int | None]:
    """Apply the Stage 3 label rule: target close above input close is Bullish."""
    if input_close is None or not math.isfinite(input_close) or input_close <= 0:
        return "unresolvable", "invalid_or_missing_input_close", None
    if target_close is None or not math.isfinite(target_close) or target_close <= 0:
        return "unresolvable", "invalid_or_missing_target_close", None
    if target_close == input_close:
        return "unresolvable", "equal_close", None
    actual = int(target_close > input_close)
    return ("correct" if actual == label else "incorrect"), "compared_closes", actual


def resolve_pending(
    ticker: str, frame: pd.DataFrame, monitoring_revision: str, *,
    now: datetime | None = None, path: Path | str | None = None,
) -> dict:
    """Attach final outcomes to this stock's pending forecasts whose target has closed.

    Both closes come from the same saved data generation, so later dividend
    adjustments rescale them together. A target missing from data that already
    extends past it is unresolvable; otherwise the forecast stays pending.
    """
    instant = _now(now)
    ticker = str(ticker).strip().upper()
    closes = _close_lookup(frame, ticker)
    latest_saved = max(closes)
    completed = market_calendar.latest_completed_session(instant)
    counts = {"resolved": 0, "still_pending": 0}
    try:
        with closing(connect(path)) as connection, connection:
            pending = connection.execute(
                """SELECT p.prediction_id, p.input_date, p.target_date, p.label FROM predictions p
                   LEFT JOIN outcomes o ON o.prediction_id = p.prediction_id
                   WHERE o.prediction_id IS NULL AND p.ticker = ?""", (ticker,)).fetchall()
            for item in pending:
                input_day, target_day = date.fromisoformat(item["input_date"]), date.fromisoformat(item["target_date"])
                if target_day > completed or (target_day not in closes and latest_saved <= target_day):
                    counts["still_pending"] += 1
                    continue
                status, reason, actual = outcome_for(int(item["label"]), closes.get(input_day), closes.get(target_day))
                if target_day not in closes:
                    reason = "missing_target_session"
                connection.execute(
                    """INSERT OR IGNORE INTO outcomes (prediction_id, status, reason, input_close, target_close,
                           actual_label, resolved_at_utc, resolving_monitoring_revision)
                       VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (item["prediction_id"], status, reason, closes.get(input_day), closes.get(target_day),
                     actual, instant.isoformat(), monitoring_revision))
                counts["resolved"] += 1
    except sqlite3.Error as error:
        raise HistoryError(f"Outcomes could not be saved: {error}") from error
    return counts


# --------------------------------------------------------------------------- reading

HISTORY_COLUMNS = [
    "prediction_id", "kind", "ticker", "input_date", "target_date", "label", "direction",
    "probability_bullish", "probability_bearish", "model_version", "monitoring_revision",
    "generated_at_utc", "recorded_at_utc", "status", "reason", "input_close", "target_close",
    "actual_label", "resolved_at_utc", "return_1d",
]


def load_history(
    *, ticker: str | None = None, kind: str | None = None, path: Path | str | None = None,
) -> pd.DataFrame:
    query = """SELECT p.*, o.status AS outcome_status, o.reason, o.input_close, o.target_close,
                      o.actual_label, o.resolved_at_utc
               FROM predictions p LEFT JOIN outcomes o ON o.prediction_id = p.prediction_id WHERE 1 = 1"""
    parameters: list = []
    if ticker:
        query += " AND p.ticker = ?"
        parameters.append(str(ticker).upper())
    if kind:
        if kind not in KINDS:
            raise HistoryError(f"Unknown history kind {kind!r}.")
        query += " AND p.kind = ?"
        parameters.append(kind)
    query += " ORDER BY p.target_date DESC, p.ticker"
    try:
        with closing(connect(path)) as connection:
            rows = [dict(row) for row in connection.execute(query, parameters).fetchall()]
    except sqlite3.Error as error:
        raise HistoryError(f"The prediction history could not be read: {error}") from error
    frame = pd.DataFrame(rows)
    if frame.empty:
        return pd.DataFrame(columns=HISTORY_COLUMNS)
    frame["status"] = frame["outcome_status"].fillna("pending")
    frame["return_1d"] = [json.loads(text).get("return_1d") for text in frame["features_json"]]
    return frame[HISTORY_COLUMNS]


def summarize(frame: pd.DataFrame) -> dict:
    """Counts and scores for ONE kind only; mixing recorded and retrospective is refused."""
    from src.modeling import classification_metrics

    kinds = set(frame["kind"]) if not frame.empty else set()
    if len(kinds) > 1:
        raise HistoryError("Recorded and retrospective forecasts must be summarised separately.")
    counts = {status: int((frame["status"] == status).sum()) if not frame.empty else 0 for status in STATUSES}
    summary = {"kind": next(iter(kinds), None), "total": int(len(frame)), **counts,
               "scored": counts["correct"] + counts["incorrect"], "model": None, "baseline": None}
    scored = frame[frame["status"].isin(["correct", "incorrect"])] if not frame.empty else frame
    if summary["scored"]:
        truth = scored["actual_label"].astype(int).to_numpy()
        predicted = scored["label"].astype(int).to_numpy()
        baseline = (scored["return_1d"].astype(float).to_numpy() >= 0).astype(int)
        for name, values in (("model", predicted), ("baseline", baseline)):
            with warnings.catch_warnings():
                # Small live samples can contain one actual class only; the scores stay defined.
                warnings.simplefilter("ignore", UserWarning)
                metrics = classification_metrics(truth, values)
            summary[name] = {"accuracy": float((values == truth).mean()), "macro_f1": metrics["macro_f1"],
                             "balanced_accuracy": metrics["balanced_accuracy"]}
    return summary


# --------------------------------------------------------------------------- command line

def _load(ticker: str):
    from src import storage
    revision = storage.monitoring_revision(ticker)
    frame, metadata = storage.load_monitoring(ticker)
    return frame, metadata, revision


def command_record(tickers: list[str], path=None) -> dict:
    from src import prediction
    report = {}
    for ticker in tickers:
        try:
            frame, metadata, revision = _load(ticker)
            result = prediction.predict_monitoring(frame, ticker, revision, metadata.get("quality_report"))
            if result["status"] != "available":
                report[ticker] = {"status": "not_saved", "reason": result.get("reason") or result.get("freshness")}
                continue
            report[ticker] = {**record_prediction(result, RECORDED, path=path),
                              "input_date": result["input_date"], "target_date": result["target_date"]}
        except Exception as error:
            report[ticker] = {"status": "failed", "reason": f"{type(error).__name__}: {error}"}
    return report


def command_resolve(tickers: list[str], path=None) -> dict:
    report = {}
    for ticker in tickers:
        try:
            frame, _, revision = _load(ticker)
            report[ticker] = resolve_pending(ticker, frame, revision, path=path)
        except Exception as error:
            report[ticker] = {"status": "failed", "reason": f"{type(error).__name__}: {error}"}
    return report


def command_backfill(tickers: list[str], path=None) -> dict:
    from src import prediction
    pipeline, metadata, revision = prediction.load_active_model()
    boundary = research_end(metadata)
    report = {}
    for ticker in tickers:
        try:
            frame, _, monitoring_rev = _load(ticker)
            saved = already = 0
            for result in retrospective_results(frame, ticker, pipeline, metadata, monitoring_rev, revision):
                outcome = record_prediction(result, RETROSPECTIVE, path=path, research_end_date=boundary)
                saved += outcome["status"] == "saved"
                already += outcome["status"] == "already_saved"
            report[ticker] = {"saved": saved, "already_saved": already, "research_end": boundary.isoformat()}
        except Exception as error:
            report[ticker] = {"status": "failed", "reason": f"{type(error).__name__}: {error}"}
    return report


def command_snapshot(path=None, target: Path | None = None) -> dict:
    """Copy the history into deploy/ so the next deployment starts from it (then commit and push)."""
    target = Path(target or SNAPSHOT_PATH)
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_suffix(".tmp")
    with closing(connect(path)) as source, closing(sqlite3.connect(temporary)) as destination:
        source.backup(destination)
    temporary.replace(target)
    rows = load_history(path=target)
    return {"snapshot": str(target), "forecasts": len(rows),
            "recorded": int((rows["kind"] == RECORDED).sum()) if len(rows) else 0}


def command_summary(path=None) -> dict:
    return {kind: summarize(load_history(kind=kind, path=path)) for kind in KINDS}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Stage 7 prediction history commands.")
    parser.add_argument("command", choices=["record", "resolve", "backfill", "summary", "snapshot"])
    parser.add_argument("--ticker", action="append", help="Limit to one evaluated stock (repeatable).")
    arguments = parser.parse_args(argv)
    tickers = [t.upper() for t in arguments.ticker] if arguments.ticker else list(RESEARCH_STOCKS)
    unknown = [t for t in tickers if t not in RESEARCH_STOCKS]
    if unknown:
        parser.error(f"History supports only {', '.join(RESEARCH_STOCKS)}; not {', '.join(unknown)}.")
    commands = {"record": lambda: command_record(tickers), "resolve": lambda: command_resolve(tickers),
                "backfill": lambda: command_backfill(tickers), "summary": command_summary,
                "snapshot": command_snapshot}
    report = commands[arguments.command]()
    print(json.dumps({"database": str(database_path()), arguments.command: report}, indent=2, default=str))
    failed = any(isinstance(v, dict) and v.get("status") == "failed" for v in report.values())
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
