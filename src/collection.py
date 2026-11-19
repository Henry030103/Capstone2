"""Stage 2 collection commands and guarded, full-history monitoring refreshes.

Run ``python -m src.collection --help``. Ordinary dashboard reruns only read
saved monitoring files; this module contacts Yahoo only through an explicit
collection command or refresh button.
"""

from __future__ import annotations

import argparse
from datetime import date, datetime, timedelta, timezone
import importlib.metadata
import json
from pathlib import Path
import sys

from filelock import FileLock, Timeout
import pandas as pd

from config.datasets import (
    RESEARCH_START, RESEARCH_END_EXCLUSIVE, INTERVAL,
    REFRESH_COOLDOWN_SECONDS,
)
from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS
from src import market_data, markets
from src.market_calendar import latest_completed_session, expected_sessions
from src.provider import DOWNLOAD_SETTINGS, download_history
from src.storage import (
    SCHEMA_VERSION, SERIALIZATION, atomic_write_json, checked_ticker,
    file_record, load_monitoring, make_id, publish_monitoring, read_json,
    root_path, save_original_frame, ticker_directory, utc_iso, verify_research_snapshot, write_json,
)
from src.validation import clean_history, normalize_yfinance


ADJUSTMENT_SETTINGS = {
    "auto_adjust": True, "back_adjust": False, "repair": False,
    "rounding": False,
    "volume_interpretation": (
        "Volume is exactly as returned by Yahoo Finance/yfinance. No manual "
        "adjustment is applied; Yahoo's own historical split conventions may "
        "affect returned volume. It is daily reported share volume, not USD."
    ),
}


def _now(now: datetime | None) -> datetime:
    result = now if now is not None else datetime.now(timezone.utc)
    if result.tzinfo is None:
        raise ValueError("Collection time must be timezone-aware.")
    return result.astimezone(timezone.utc)


def package_versions() -> dict:
    result = {"python": sys.version.split()[0]}
    for name in ("yfinance", "pandas", "numpy", "pyarrow", "pandas_market_calendars", "filelock"):
        result[name] = importlib.metadata.version(name)
    return result


def _tickers(selected, configured) -> list[str]:
    values = list(configured) if selected is None else ([selected] if isinstance(selected, str) else list(selected))
    result = list(dict.fromkeys(checked_ticker(value) for value in values))
    if not result or any(value not in configured for value in result):
        raise ValueError("Only explicitly configured stocks may be collected.")
    return result


def monitoring_ticker(ticker: str) -> str:
    """Configured dashboard stocks and any stock in the US or Bursa Malaysia directory may be monitored."""
    value = checked_ticker(ticker)
    if value in DASHBOARD_STOCKS:
        return value
    from src import universe
    if universe.is_listed(value):
        return value
    raise ValueError(f"{value} is not in the US or Bursa Malaysia stock directory; only listed stocks may be collected.")


def coverage_start(raw: pd.DataFrame, ticker: str) -> date:
    """Where monitoring coverage begins.

    The five evaluated research stocks always require history from
    RESEARCH_START. Other stocks that listed later start at their first
    returned exchange session, so pre-listing dates are not reported missing.
    """
    if ticker in RESEARCH_STOCKS:
        return RESEARCH_START
    market = markets.market_for(ticker)
    try:
        local = market_data.local_dates(raw, market) if market is not markets.US else raw
        dates = pd.to_datetime(normalize_yfinance(local, ticker)["Date"]).dt.date
        earliest = min(day for day in dates if day >= RESEARCH_START)
    except Exception:  # noqa: BLE001 - malformed responses are rejected later by validation
        return RESEARCH_START
    sessions = markets.expected_sessions(market, RESEARCH_START, earliest)
    if not sessions or earliest <= sessions[0]:
        return RESEARCH_START
    following = markets.expected_sessions(market, earliest, earliest + timedelta(days=10))
    return following[0] if following else earliest


def _request(tickers: list[str], end_exclusive: date) -> dict:
    return {
        "tickers": tickers, "start": RESEARCH_START.isoformat(),
        "end_exclusive": end_exclusive.isoformat(),
        "interval": INTERVAL, "download_settings": dict(DOWNLOAD_SETTINGS),
        "adjustment_settings": dict(ADJUSTMENT_SETTINGS),
    }


def _date_keys(frame: pd.DataFrame) -> set[date]:
    return set(pd.to_datetime(frame["Date"]).dt.date)


def _accept_coverage(clean: pd.DataFrame, start: date, end: date, previous=None, *, research=False,
                     market: markets.Market = markets.US) -> None:
    if clean.empty:
        raise ValueError("No valid observations remain after validation.")
    expected = markets.expected_sessions(market, start, end)
    if not expected:
        raise ValueError("The exchange calendar supplied no expected sessions.")
    actual = _date_keys(clean)
    if min(actual) != expected[0]:
        raise ValueError("The history is truncated at the start of the requested coverage.")
    # A grossly truncated initial response is a blocking failure. Smaller gaps
    # are retained as explicit quality warnings, never filled with prices.
    if len(actual) < 0.95 * len(expected):
        raise ValueError("The response contains less than 95% of requested completed sessions; history appears truncated.")
    if research and max(actual) != expected[-1]:
        raise ValueError("Research history does not include the final expected December 2025 session.")
    if previous is not None:
        previous_dates = _date_keys(previous)
        if max(actual) < max(previous_dates):
            raise ValueError("The response ends earlier than the previous valid dataset.")
        if not previous_dates.issubset(actual):
            raise ValueError("The response omits dates from the previous valid dataset; active history was retained.")


def _download_one(ticker: str, end_exclusive: date, root: Path, downloader):
    # At most one provider request sequence is active across commands/UI
    # sessions in this checkout, even when different tickers are selected.
    symbol = markets.provider_symbol(ticker)
    with FileLock(str(root / ".provider-download.lock"), timeout=0):
        raw = downloader(symbol, RESEARCH_START, end_exclusive)
    if symbol != ticker and isinstance(raw, pd.DataFrame) and isinstance(raw.columns, pd.MultiIndex):
        # Bursa: Yahoo labels columns '1155.KL'; the saved data uses the internal ticker 'MY.1155'.
        raw = raw.rename(columns={symbol: ticker})
    return raw


def _failure_audit(directory: Path, attempt_id: str, request: dict, message: str, now: datetime, raw=None, report=None) -> None:
    destination = directory / "attempts" / attempt_id
    destination.mkdir(parents=True, exist_ok=False)
    record = {"status": "failed", "attempt_id": attempt_id, "retrieved_at_utc": utc_iso(now), "request": request, "message": message}
    if isinstance(raw, pd.DataFrame):
        record["serialization_details"] = save_original_frame(raw, destination / "raw.parquet")
        record["raw_sha256"] = file_record(destination / "raw.parquet", directory.parent.parent)["sha256"]
        record["serialization"] = SERIALIZATION
    if report is not None:
        write_json(destination / "quality.json", report)
    write_json(destination / "attempt.json", record)


def refresh_monitoring(
    ticker: str, data_root: Path | None = None, now: datetime | None = None,
    *, downloader=None,
) -> dict:
    """Refresh one stock; preserve old data on all blocking failures.

    The persistent five-minute cooldown covers unsuccessful attempts as well
    as successes. Full adjusted history is downloaded again to handle provider
    revisions following corporate actions. Locks are non-blocking.
    """
    ticker = monitoring_ticker(ticker)
    root = root_path(data_root)
    directory = ticker_directory(ticker, root)
    directory.mkdir(parents=True, exist_ok=True)
    current_time = _now(now)
    downloader = download_history if downloader is None else downloader
    lock = FileLock(str(directory / ".update.lock"), timeout=0)
    try:
        with lock:
            state_path = directory / "refresh-state.json"
            if state_path.exists():
                state = read_json(state_path)
                previous_attempt = datetime.fromisoformat(state["last_attempt_at_utc"])
                elapsed = (current_time - previous_attempt).total_seconds()
                if elapsed < REFRESH_COOLDOWN_SECONDS:
                    remaining = max(1, int(REFRESH_COOLDOWN_SECONDS - elapsed + 0.999))
                    return {"status": "cooldown", "ticker": ticker, "message": f"Please wait {remaining} seconds before refreshing {ticker} again.", "retry_after_seconds": remaining}
            # Fail closed before any provider request when calendar checks fail.
            market = markets.market_for(ticker)
            expected = markets.latest_completed_session(market, current_time)
            end_exclusive = expected + timedelta(days=1)
            request = _request([ticker], end_exclusive)
            attempt_id = make_id("monitoring", current_time)
            atomic_write_json(state_path, {"last_attempt_at_utc": utc_iso(current_time), "attempt_id": attempt_id, "status": "started"})
            raw = None
            report = None
            try:
                previous = None
                try:
                    previous, _ = load_monitoring(ticker, root)
                except FileNotFoundError:
                    # Missing active pointer means first collection. A broken
                    # existing generation is not silently treated as absent.
                    if (directory / "active.json").exists():
                        raise
                raw = _download_one(ticker, end_exclusive, root, downloader)
                if not isinstance(raw, pd.DataFrame) or raw.empty:
                    raise ValueError("The provider returned an empty response.")
                start = coverage_start(raw, ticker)
                validation = market_data.clean_history(raw, ticker, start, expected, latest_completed=expected)
                report = validation.report
                if report.get("status") == "failed" or report.get("blocking_issues"):
                    raise ValueError("Blocking validation failure: " + "; ".join(map(str, report.get("blocking_issues", []))))
                _accept_coverage(validation.clean, start, expected, previous, market=market)
                dates = pd.to_datetime(validation.clean["Date"])
                latest_available = dates.max().date()
                warnings = list(report.get("warnings", []))
                if latest_available < expected:
                    warnings.append(f"Provider delay: latest valid session {latest_available}; exchange calendar expects {expected}. No unfinished daily bar was accepted.")
                retrieved_at = _now(now)
                metadata = {
                    "schema_version": SCHEMA_VERSION,
                    "purpose": "monitoring", "ticker": ticker,
                    "version_id": attempt_id, "provider": "Yahoo Finance via yfinance",
                    "retrieved_at_utc": utc_iso(retrieved_at), "timestamp_timezone": "UTC",
                    "exchange_timezone": market.timezone, "calendar": market.calendar_name,
                    "market": market.code, "currency": market.currency,
                    "provider_symbol": markets.provider_symbol(ticker),
                    "request": request, "adjustment_settings": ADJUSTMENT_SETTINGS,
                    "package_versions": package_versions(), "first_date": dates.min().date().isoformat(),
                    "last_date": latest_available.isoformat(), "latest_available_session": latest_available.isoformat(),
                    "latest_expected_session": expected.isoformat(), "row_count": len(validation.clean),
                    "quality_status": report["status"], "warnings": warnings,
                    "coverage_start": start.isoformat(),
                    "listed_after_coverage_start": start > RESEARCH_START,
                }
                added = len(_date_keys(validation.clean) - _date_keys(previous)) if previous is not None else len(validation.clean)
                status = "updated" if added else "unchanged"
                if added and previous is not None and latest_available == max(_date_keys(previous)):
                    message = f"{ticker}: no newer market session was available. Restored {added:,} previously missing historical observations; latest valid session remains {latest_available}. Full adjusted history and retrieval metadata were refreshed."
                elif added:
                    message = f"{ticker}: saved {len(validation.clean):,} valid daily observations through {latest_available}; {added:,} observations added."
                else:
                    message = f"{ticker}: no newer market session was available. Full adjusted history and retrieval metadata were refreshed; latest valid session remains {latest_available}."
                if latest_available < expected:
                    message += f" Provider data is delayed; the expected completed session is {expected}."
                published = publish_monitoring(ticker, raw, validation.clean, validation.quarantine, report, metadata, root)
                # The active pointer has now changed successfully. A failure in
                # optional completion bookkeeping must not claim the old data
                # was retained. The durable 'started' timestamp already keeps
                # the cooldown in force even if this final state write fails.
                try:
                    atomic_write_json(state_path, {"last_attempt_at_utc": utc_iso(current_time), "attempt_id": attempt_id, "status": status})
                except Exception as exc:
                    message += f" Data publication succeeded, but refresh completion bookkeeping could not be saved ({type(exc).__name__}: {exc}). The original attempt timestamp still enforces the cooldown."
                return {"status": status, "ticker": ticker, "message": message, "metadata": published, "observations_added": added}
            except Exception as exc:
                retention = "previous valid monitoring data was retained" if previous is not None else "no new active monitoring dataset was published"
                message = f"{ticker}: refresh failed; {retention}. {type(exc).__name__}: {exc}"
                _failure_audit(directory, attempt_id, request, message, current_time, raw, report)
                atomic_write_json(state_path, {"last_attempt_at_utc": utc_iso(current_time), "attempt_id": attempt_id, "status": "failed", "message": message})
                return {"status": "failed", "ticker": ticker, "message": message}
    except Timeout:
        return {"status": "busy", "ticker": ticker, "message": f"An update for {ticker} is already in progress. Try again after it finishes."}
    except Exception as exc:
        return {"status": "failed", "ticker": ticker, "message": f"{ticker}: collection stopped safely before publication. {type(exc).__name__}: {exc}"}


def collect_monitoring(tickers=None, data_root: Path | None = None, now: datetime | None = None, *, downloader=None) -> dict:
    if tickers is None:
        selected = _tickers(None, DASHBOARD_STOCKS)
    else:
        values = [tickers] if isinstance(tickers, str) else list(tickers)
        selected = list(dict.fromkeys(monitoring_ticker(value) for value in values))
        if not selected:
            raise ValueError("Only explicitly configured or listed stocks may be collected.")
    results = {ticker: refresh_monitoring(ticker, data_root, now, downloader=downloader) for ticker in selected}
    success = all(value["status"] in {"updated", "unchanged"} for value in results.values())
    return {"purpose": "monitoring", "status": "complete" if success else "partial", "results": results}


def collect_research(
    new_snapshot: bool = False, tickers=None, data_root: Path | None = None,
    now: datetime | None = None, *, downloader=None,
) -> dict:
    """Reuse verified compatible research snapshots unless creation is explicit."""
    root = root_path(data_root)
    root.mkdir(parents=True, exist_ok=True)
    selected = _tickers(tickers, RESEARCH_STOCKS)
    current_time = _now(now)
    request = _request(selected, RESEARCH_END_EXCLUSIVE)
    downloader = download_history if downloader is None else downloader
    try:
        with FileLock(str(root / ".research.lock"), timeout=0):
            snapshot_directories = sorted((root / "raw").glob("research_*"), reverse=True)
            existing = [path / "manifest.json" for path in snapshot_directories if path.is_dir() and (path / "manifest.json").is_file()]
            if not new_snapshot and snapshot_directories:
                ignored_candidates = [f"Ignored unfinished snapshot without a manifest: {path.name}" for path in snapshot_directories if path.is_dir() and not (path / "manifest.json").is_file()]
                for path in existing:
                    try:
                        candidate = read_json(path)
                        if candidate.get("snapshot_id") != path.parent.name:
                            raise ValueError("Snapshot identifier does not match its folder.")
                        if candidate.get("request") != request or candidate.get("schema_version") != SCHEMA_VERSION:
                            ignored_candidates.append(f"Ignored incompatible snapshot: {path.parent.name}")
                            continue
                        manifest = verify_research_snapshot(candidate["snapshot_id"], root)
                        return {"status": "reused", "purpose": "research", "snapshot_id": manifest["snapshot_id"], "manifest_path": str(path), "results": manifest["results"], "warnings": ignored_candidates, "message": "Existing complete research snapshot reused after checksum verification; no downloads or file changes."}
                    except (ValueError, KeyError, OSError, TypeError) as exc:
                        ignored_candidates.append(f"Ignored unusable snapshot {path.parent.name}: {type(exc).__name__}: {exc}")
                raise ValueError("Research snapshots already exist but no complete, intact compatible snapshot can be reused. Use --new-snapshot to explicitly create another frozen snapshot. " + " | ".join(ignored_candidates))
            latest = latest_completed_session(current_time)
            research_end = RESEARCH_END_EXCLUSIVE - timedelta(days=1)
            if latest < expected_sessions(RESEARCH_START, research_end)[-1]:
                raise ValueError("The final requested research session has not completed yet.")
            snapshot_id = make_id("research", current_time)
            raw_directory = root / "raw" / snapshot_id
            clean_directory = root / "processed" / snapshot_id
            raw_directory.mkdir(parents=True, exist_ok=False)
            clean_directory.mkdir(parents=True, exist_ok=False)
            results = {}
            for ticker in selected:
                raw = None
                report = None
                files = {}
                try:
                    raw = _download_one(ticker, RESEARCH_END_EXCLUSIVE, root, downloader)
                    if not isinstance(raw, pd.DataFrame) or raw.empty:
                        raise ValueError("The provider returned an empty response.")
                    # Preserve the actual returned frame before any cleaning.
                    raw_file = raw_directory / f"{ticker}.parquet"
                    original_structure = save_original_frame(raw, raw_file)
                    files["raw"] = file_record(raw_file, root)
                    validation = clean_history(raw, ticker, RESEARCH_START, research_end, latest_completed=latest)
                    report = validation.report
                    report_file = clean_directory / f"{ticker}.quality.json"
                    write_json(report_file, report)
                    files["quality"] = file_record(report_file, root)
                    quarantine_file = clean_directory / f"{ticker}.quarantine.parquet"
                    validation.quarantine.to_parquet(quarantine_file, engine="pyarrow", index=False)
                    files["quarantine"] = file_record(quarantine_file, root)
                    if report.get("status") == "failed" or report.get("blocking_issues"):
                        raise ValueError("Blocking validation failure: " + "; ".join(map(str, report.get("blocking_issues", []))))
                    _accept_coverage(validation.clean, RESEARCH_START, research_end, research=True)
                    cleaned_file = clean_directory / f"{ticker}.parquet"
                    validation.clean.to_parquet(cleaned_file, engine="pyarrow", index=False)
                    files["clean"] = file_record(cleaned_file, root)
                    dates = pd.to_datetime(validation.clean["Date"])
                    results[ticker] = {
                        "status": "success", "ticker": ticker, "row_count": len(validation.clean),
                        "original_row_count": len(raw), "first_date": dates.min().date().isoformat(),
                        "last_date": dates.max().date().isoformat(), "files": files,
                        "quality_status": report["status"], "warnings": report.get("warnings", []),
                        "serialization_details": original_structure,
                    }
                except Exception as exc:
                    results[ticker] = {"status": "failed", "ticker": ticker, "message": f"{type(exc).__name__}: {exc}", "files": files, "warnings": report.get("warnings", []) if report else []}
            complete = all(entry["status"] == "success" for entry in results.values())
            manifest = {
                "schema_version": SCHEMA_VERSION, "snapshot_id": snapshot_id,
                "purpose": "research", "status": "complete" if complete else "partial",
                "collected_at_utc": utc_iso(current_time), "timestamp_timezone": "UTC",
                "provider": "Yahoo Finance via yfinance", "exchange_timezone": "America/New_York",
                "calendar": "NASDAQ", "requested_tickers": selected, "request": request,
                "adjustment_settings": ADJUSTMENT_SETTINGS, "serialization": SERIALIZATION,
                "package_versions": package_versions(), "results": results,
                "warnings": ["Frozen provider snapshot: later corporate actions can revise subsequently downloaded adjusted history."],
            }
            write_json(raw_directory / "manifest.json", manifest)
            if complete:
                verify_research_snapshot(snapshot_id, root)
            return {"status": manifest["status"], "purpose": "research", "snapshot_id": snapshot_id, "manifest_path": str(raw_directory / "manifest.json"), "results": results}
    except Timeout:
        return {"status": "busy", "purpose": "research", "message": "Research collection is already in progress."}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    research = commands.add_parser("research", help="Reuse an intact snapshot or collect the first frozen snapshot.")
    research.add_argument("--new-snapshot", action="store_true", help="Explicitly create another frozen snapshot; never overwrite an old one.")
    research.add_argument("--ticker", action="append", dest="tickers", help="Restrict to configured research stocks; repeat for several stocks.")
    monitoring = commands.add_parser("monitoring", help="Collect monitoring history sequentially for configured dashboard stocks.")
    monitoring.add_argument("--ticker", action="append", dest="tickers")
    refresh = commands.add_parser("refresh", help="Refresh one configured dashboard stock; honors the cooldown.")
    refresh.add_argument("ticker")
    args = parser.parse_args(argv)
    try:
        if args.command == "research":
            result = collect_research(new_snapshot=args.new_snapshot, tickers=args.tickers)
        elif args.command == "monitoring":
            result = collect_monitoring(tickers=args.tickers)
        else:
            result = refresh_monitoring(args.ticker)
        print(json.dumps(result, indent=2, allow_nan=False))
        return 0 if result["status"] in {"complete", "reused", "updated", "unchanged"} else 1
    except Exception as exc:
        print(json.dumps({"status": "failed", "message": f"{type(exc).__name__}: {exc}"}, indent=2))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
