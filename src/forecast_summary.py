"""Saved one-line forecast summaries, so the Watchlist and My desk open in a second or two.

Working out one stock's next-session forecast takes about 2-3 seconds, because the
frozen feature code (``src/features.py``) checks every day of the stock's history,
one row at a time. A watchlist of five stocks therefore took 15-50 seconds.

The forecast only changes when the stock's saved data or the active model changes,
so this module saves a small summary (direction, out-of-range flag, dates) on disk,
labelled with both of those versions. A saved summary is used only while both
versions still match; otherwise the forecast is worked out again and saved.

* The Watchlist and My desk read and write summaries.
* The Stock page saves the summary of the forecast it has just shown.
* The daily job saves them for the five evaluated stocks after each refresh.

Only the summary is stored. The full forecast (inputs for the explanation, the
history record) is always worked out by ``prediction.predict_monitoring`` itself.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

from config.datasets import DATA_ROOT


CACHE_ENV = "CAPSTONE_FORECAST_SUMMARY_DIR"
SCHEMA = 1


def cache_dir() -> Path:
    override = os.environ.get(CACHE_ENV)
    return Path(override) if override else DATA_ROOT / "cache" / "forecast_summaries"


def _path(ticker: str) -> Path:
    from src.prediction import checked_ticker
    return cache_dir() / f"{checked_ticker(ticker)}.json"


def summarise(result: dict) -> dict | None:
    """The part of a forecast that the Watchlist and My desk show; None when it is unavailable."""
    if not isinstance(result, dict) or result.get("status") in (None, "unavailable") or "direction" not in result:
        return None
    return {"direction": result["direction"],
            "out_of_range": bool((result.get("input_range") or {}).get("extreme")),
            "input_date": result.get("input_date"), "target_date": result.get("target_date")}


def load(ticker: str, monitoring_revision: str, model_revision: str) -> dict | None:
    try:
        saved = json.loads(_path(ticker).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if (not isinstance(saved, dict) or saved.get("schema") != SCHEMA
            or saved.get("monitoring_revision") != monitoring_revision
            or saved.get("model_revision") != model_revision or not isinstance(saved.get("summary"), dict)):
        return None
    return saved["summary"]


def save(ticker: str, monitoring_revision: str, model_revision: str, result: dict) -> None:
    """Save a forecast's summary. Never raises: a failed save only means it is worked out again."""
    summary = summarise(result)
    if summary is None or not monitoring_revision or monitoring_revision == "missing":
        return
    try:
        path = _path(ticker)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        temporary.write_text(json.dumps({"schema": SCHEMA, "monitoring_revision": monitoring_revision,
                                         "model_revision": model_revision, "summary": summary}),
                             encoding="utf-8")
        os.replace(temporary, path)
    except (OSError, ValueError):
        pass


def remember(ticker: str, monitoring_revision: str, result: dict) -> None:
    """Save the summary of a forecast that was just worked out elsewhere (the Stock page)."""
    try:
        from src import prediction
        save(ticker, monitoring_revision, prediction.model_revision(), result)
    except Exception:  # noqa: BLE001 - saving a summary must never break the page that showed the forecast
        pass


def direction_summary(frame, ticker: str, monitoring_revision: str, quality_report: dict | None) -> dict:
    """The saved summary if it is still current, otherwise a freshly worked-out one.

    Returns the summary dict, or ``{"status": "unavailable", "reason": ...}``.
    """
    from src import prediction
    try:
        model_revision = prediction.model_revision()
    except Exception as error:  # noqa: BLE001 - reported like any other unavailable forecast
        return {"status": "unavailable", "reason": f"{type(error).__name__}: {error}"}
    saved = load(ticker, monitoring_revision, model_revision)
    if saved is not None:
        return saved
    result = prediction.predict_monitoring(frame, ticker, monitoring_revision, quality_report)
    summary = summarise(result)
    if summary is None:
        return {"status": "unavailable", "reason": result.get("reason", "Prediction unavailable.")}
    save(ticker, monitoring_revision, model_revision, result)
    return summary


def warm(tickers) -> dict:
    """Save current summaries for these stocks (used by the daily job). Returns ticker -> outcome."""
    from src import storage
    outcome = {}
    for ticker in tickers:
        try:
            revision = storage.monitoring_revision(ticker)
            frame, metadata = storage.load_monitoring(ticker)
            summary = direction_summary(frame, ticker, revision, metadata.get("quality_report"))
            outcome[ticker] = "unavailable" if summary.get("status") == "unavailable" else "saved"
        except Exception as error:  # noqa: BLE001 - one stock's failure must not stop the others
            outcome[ticker] = f"failed: {type(error).__name__}"
    return outcome
