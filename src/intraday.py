"""Isolated, shared intraday cache and request coordinator; never daily inputs.

Only explicit refresh calls may contact the replaceable provider. One atomic
JSON envelope contains bars and metadata; one previous envelope is retained.
No function imports collection, features, prediction, model training or tests.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path

from filelock import FileLock, Timeout
import numpy as np
import pandas as pd

from config import intraday as policy
from src.intraday_calendar import aware_utc, session_context
from src.intraday_provider import fetch_intraday, IntradayProviderError, IntradayRateLimitError
from src import markets
from src.intraday_validation import COLUMNS, OHLCV, empty_bars, normalize_intraday, upsert_bars
from src.storage import atomic_write_json, json_bytes, read_json


SCHEMA_VERSION = 1


def _root(root=None) -> Path:
    return Path(policy.CACHE_ROOT if root is None else root).resolve()


def _configuration() -> dict:
    return {"provider": policy.PROVIDER, "interval": policy.INTERVAL,
            "lookback": policy.LOOKBACK, "price_basis": policy.PRICE_BASIS,
            "regular_sessions_only": True, "timestamp_semantics": "bar_start"}


def _fingerprint() -> str:
    return hashlib.sha256(json_bytes(_configuration())).hexdigest()


def _state(path: Path) -> dict:
    return read_json(path) if path.exists() else {}


def _serialize(frame: pd.DataFrame) -> list[dict]:
    rows = frame.to_dict("records")
    for row in rows:
        for name in ("Timestamp", "BarEnd", "RetrievedAt"):
            row[name] = aware_utc(row[name]).isoformat()
        row["IsComplete"] = bool(row["IsComplete"])
        for name in OHLCV:
            row[name] = float(row[name])
    return rows


def _decode(envelope: dict, ticker: str) -> tuple[pd.DataFrame, dict]:
    payload = envelope["payload"]
    if hashlib.sha256(json_bytes(payload)).hexdigest() != envelope.get("sha256"):
        raise ValueError("Intraday cache integrity checksum does not match.")
    if (payload.get("purpose") != "intraday_monitoring" or payload.get("schema_version") != SCHEMA_VERSION
            or payload.get("ticker") != ticker or payload.get("configuration_sha256") != _fingerprint()):
        raise ValueError("Intraday cache purpose, stock or configuration does not match.")
    frame = pd.DataFrame(payload["bars"], columns=COLUMNS)
    if frame.empty or list(frame.columns) != COLUMNS:
        raise ValueError("Intraday cache has no canonical bars.")
    for name in ("Timestamp", "BarEnd", "RetrievedAt"):
        values = pd.DatetimeIndex(frame[name])
        if values.tz is None or values.isna().any():
            raise ValueError("Intraday cache timestamps lack a timezone.")
        frame[name] = values.tz_convert("UTC").astype("datetime64[ns, UTC]")
    if (frame.duplicated(["Ticker", "Timestamp"]).any() or not frame["Timestamp"].is_monotonic_increasing
            or set(frame["Ticker"]) != {ticker} or set(frame["Provider"]) != {policy.PROVIDER}
            or set(frame["Interval"]) != {policy.INTERVAL} or set(frame["PriceBasis"]) != {policy.PRICE_BASIS}):
        raise ValueError("Intraday cache contains incompatible or duplicated bars.")
    numbers = frame[OHLCV].to_numpy(dtype=float)
    if not np.isfinite(numbers).all() or (numbers[:, :4] <= 0).any() or (numbers[:, 4] < 0).any():
        raise ValueError("Intraday cache OHLCV values are invalid.")
    if not frame["IsComplete"].isin([True, False]).all():
        raise ValueError("Intraday cache completeness flags are invalid.")
    frame["IsComplete"] = frame["IsComplete"].astype(bool)
    return frame, payload["metadata"]


def _read_cache(directory: Path, ticker: str) -> tuple[pd.DataFrame, dict, str | None]:
    errors = []
    for name in ("current.json", "previous.json"):
        path = directory / name
        if not path.exists():
            continue
        try:
            frame, metadata = _decode(read_json(path), ticker)
            warning = f"Recovered previous valid intraday cache; current cache could not be used: {'; '.join(errors)}" if errors else None
            return frame, metadata, warning
        except (OSError, ValueError, KeyError, TypeError) as exc:
            errors.append(f"{name}: {exc}")
    return empty_bars(), {}, "; ".join(errors) or None


def _publish(directory: Path, ticker: str, frame: pd.DataFrame, metadata: dict) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    payload = {"schema_version": SCHEMA_VERSION, "purpose": "intraday_monitoring", "ticker": ticker,
               "configuration_sha256": _fingerprint(), "configuration": _configuration(),
               "metadata": metadata, "bars": _serialize(frame)}
    envelope = {"payload": payload, "sha256": hashlib.sha256(json_bytes(payload)).hexdigest()}
    # Two fixed filenames only. Replacing these never accumulates snapshots or
    # deletes anything outside the separate intraday cache.
    current = directory / "current.json"
    if current.exists():
        try:
            previous = read_json(current)
            _decode(previous, ticker)
            atomic_write_json(directory / "previous.json", previous)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    atomic_write_json(current, envelope)


def freshness(frame: pd.DataFrame, session: dict, now=None) -> dict:
    instant = aware_utc(now)
    if frame.empty:
        return {"status": "unavailable", "message": "No valid cached intraday bars are available.", "provisional": False}
    latest = frame.iloc[-1]
    current_date = session["session_date"]
    if session.get("in_break") and latest["SessionDate"] == current_date:
        state, message = "break", ("Lunch break (12:30–2:30 pm Malaysia time): Bursa trading resumes at 2:30 pm. "
                                   "Showing this morning's bars.")
        return {"status": state, "message": message,
                "latest_bar_timestamp_utc": latest["Timestamp"].isoformat(),
                "latest_bar_end_utc": latest["BarEnd"].isoformat(),
                "provisional": not bool(latest["IsComplete"]), "feed_delay": policy.FEED_DELAY}
    if latest["SessionDate"] < current_date:
        elapsed = (instant - aware_utc(session["market_open_utc"])).total_seconds()
        if session["is_open"] and elapsed <= policy.STALE_AFTER_SECONDS:
            state, message = "waiting", "Current regular-session bars have not arrived yet; showing the previous available session."
        else:
            state, message = "stale", "The latest available session is older than the most recent expected regular session."
    elif not session["is_open"]:
        state, message = "historical", "Regular market closed. Showing the most recent available completed historical session."
    elif (instant - latest["BarEnd"]).total_seconds() > policy.STALE_AFTER_SECONDS:
        state, message = "stale", "Latest intraday bar is older than the open-session freshness policy; provider delay is not verified."
    else:
        state, message = "current", "Recent regular-session bars available; exact feed delay is not verified."
    return {"status": state, "message": message,
            "latest_bar_timestamp_utc": latest["Timestamp"].isoformat(),
            "latest_bar_end_utc": latest["BarEnd"].isoformat(),
            "provisional": not bool(latest["IsComplete"]), "feed_delay": policy.FEED_DELAY}


def previous_close_reference(frame: pd.DataFrame) -> dict:
    """Compare only a matching prior regular-session final bar, never daily data."""
    unavailable = {"available": False, "reason": "A compatible previous regular-session final five-minute bar close is unavailable."}
    if frame.empty:
        return unavailable
    latest = frame.iloc[-1]
    day = pd.Timestamp(latest["SessionDate"]).date()
    schedule = markets.session_schedule(markets.market_for(str(latest["Ticker"])), day - timedelta(days=14), day)
    earlier = schedule.loc[pd.to_datetime(schedule.index).date < day]
    if earlier.empty:
        return unavailable
    prior_day = pd.Timestamp(earlier.index[-1]).date().isoformat()
    rows = frame.loc[frame["SessionDate"].eq(prior_day)]
    if rows.empty:
        return unavailable
    reference = rows.iloc[-1]
    if (not bool(reference["IsComplete"]) or reference["BarEnd"] != earlier.iloc[-1]["market_close"]
            or any(reference[k] != latest[k] for k in ("Ticker", "Provider", "Interval", "PriceBasis"))):
        return unavailable
    change = float(latest["Close"] - reference["Close"])
    return {"available": True, "change": change, "percent": change / float(reference["Close"]) * 100,
            "session_date": prior_day, "reference_close": float(reference["Close"]),
            "reference_kind": "previous regular session's final five-minute bar close, not an official auction quote"}


def _next_time(state: dict, global_state: dict, metadata: dict, session: dict, instant) -> pd.Timestamp:
    times = [instant]
    if state.get("last_attempt_at_utc"):
        times.append(aware_utc(state["last_attempt_at_utc"]) + pd.Timedelta(seconds=policy.REFRESH_SECONDS))
    if metadata.get("retrieved_at_utc"):
        times.append(aware_utc(metadata["retrieved_at_utc"]) + pd.Timedelta(seconds=policy.CACHE_TTL_SECONDS))
    for key in ("retry_after_at_utc",):
        if state.get(key):
            times.append(aware_utc(state[key]))
    if global_state.get("next_request_at_utc"):
        times.append(aware_utc(global_state["next_request_at_utc"]))
    if not session["is_open"]:
        count = state.get("closed_requests", {}).get(session["session_date"], 0)
        maximum = getattr(policy, "CLOSED_MAX_REQUESTS_PER_SESSION", 2)
        if state.get("finalized_session") == session["session_date"] or count >= maximum:
            times.append(aware_utc(session["next_open_utc"]))
        elif count:
            times.append(aware_utc(session["market_close_utc"]) + pd.Timedelta(seconds=policy.FINAL_CLOSE_GRACE_SECONDS))
    return max(times)


def _result(ticker, directory, root, instant, *, status=None, message=None, requested=False) -> dict:
    frame, metadata, cache_error = _read_cache(directory, ticker)
    session = session_context(instant, markets.market_for(ticker))
    state, global_state = _state(directory / "state.json"), _state(root / "provider-state.json")
    fresh = freshness(frame, session, instant)
    eligible = _next_time(state, global_state, metadata, session, instant)
    if status is None:
        status = "cached" if not frame.empty else "unavailable"
    if message is None:
        message = fresh["message"]
    if state.get("last_error"):
        message += f" Last request failed: {state['last_error']} Retaining any previous valid cached bars."
        if status == "cached":
            status = "failed"
    if cache_error:
        message += " " + cache_error
    return {"ticker": ticker, "frame": frame, "metadata": metadata, "session": session,
            "status": status, "message": message, "requested": requested, "freshness": fresh,
            "next_eligible_refresh_at_utc": eligible.isoformat(),
            "last_attempt_at_utc": state.get("last_attempt_at_utc"),
            "previous_close": previous_close_reference(frame),
            "configuration": policy.configuration()}


def get_intraday(ticker: str, *, now=None, root=None) -> dict:
    """Cached read only. Loading a page or inactive view never downloads bars."""
    ticker = policy.checked_ticker(ticker)
    destination = _root(root)
    return _result(ticker, destination / ticker, destination, aware_utc(now))


def refresh_intraday(ticker: str, *, automatic=False, now=None, root=None, fetcher=None) -> dict:
    """One selected ticker, nonoverlapping process-shared limits and cache.

    Closed sessions receive at most two logical requests (initial/final) and no
    repeated successful final download before the next regular open. Rate-limit
    backoff is global. Generic failures retain data and use bounded backoff.
    """
    ticker = policy.checked_ticker(ticker)
    destination, instant = _root(root), aware_utc(now)
    directory = destination / ticker
    directory.mkdir(parents=True, exist_ok=True)
    fetcher = fetch_intraday if fetcher is None else fetcher
    try:
        with FileLock(str(destination / ".request.lock"), timeout=0):
            cached, metadata, _ = _read_cache(directory, ticker)
            session = session_context(instant, markets.market_for(ticker))
            state = _state(directory / "state.json")
            global_state = _state(destination / "provider-state.json")
            eligible = _next_time(state, global_state, metadata, session, instant)
            if eligible > instant:
                seconds = max(1, int(np.ceil((eligible - instant).total_seconds())))
                closed = not session["is_open"] and eligible >= aware_utc(session["next_open_utc"])
                return _result(ticker, directory, destination, instant, status="closed" if closed else "cooldown",
                               message=("Closed-session refresh completed or bounded request budget reached; cached bars retained until the next regular open."
                                        if closed else f"Intraday request cooldown/backoff active: next eligible in {seconds} seconds. Cached bars retained."))
            closed_requests = state.get("closed_requests", {})
            if not session["is_open"]:
                closed_requests = {session["session_date"]: closed_requests.get(session["session_date"], 0) + 1}
            state.update({"last_attempt_at_utc": instant.isoformat(), "closed_requests": closed_requests,
                          "automatic": bool(automatic), "last_error": None})
            atomic_write_json(directory / "state.json", state)
            atomic_write_json(destination / "provider-state.json", {
                "next_request_at_utc": (instant + pd.Timedelta(seconds=policy.GLOBAL_REQUEST_GAP_SECONDS)).isoformat(),
                "last_ticker": ticker, "last_attempt_at_utc": instant.isoformat()})
            try:
                response = fetcher(ticker)
                retrieved = aware_utc(response.retrieved_at)
                incoming, quality = normalize_intraday(response.raw, ticker, retrieved, now=max(instant, retrieved))
                merged, revisions = upsert_bars(cached, incoming)
                new_metadata = {**response.metadata, "ticker": ticker, "provider": policy.PROVIDER,
                                "provider_label": policy.PROVIDER_LABEL, "interval": policy.INTERVAL,
                                "lookback": policy.LOOKBACK, "price_basis": policy.PRICE_BASIS,
                                "feed_delay": policy.FEED_DELAY, "retrieved_at_utc": retrieved.isoformat(),
                                "quality": quality, "revisions": revisions, "attempt_count": response.attempt_count,
                                "retention": "five recent regular sessions, current and previous atomic envelopes only"}
                _publish(directory, ticker, merged, new_metadata)
                state.update({"last_error": None, "failure_count": 0, "retry_after_at_utc": None})
                if not session["is_open"] and retrieved >= aware_utc(session["market_close_utc"]) + pd.Timedelta(seconds=policy.FINAL_CLOSE_GRACE_SECONDS):
                    state["finalized_session"] = session["session_date"]
                atomic_write_json(directory / "state.json", state)
                return _result(ticker, directory, destination, max(instant, retrieved), status="updated",
                               message="Intraday bars retrieved and validated. This does not update completed daily model inputs.", requested=True)
            except (IntradayProviderError, OSError, ValueError, KeyError, TypeError) as exc:
                failures = int(state.get("failure_count", 0)) + 1
                seconds = min(policy.REFRESH_SECONDS * (2 ** min(failures - 1, 4)), policy.RATE_LIMIT_BACKOFF_SECONDS)
                if isinstance(exc, IntradayRateLimitError):
                    seconds = max(policy.RATE_LIMIT_BACKOFF_SECONDS, int(exc.retry_after_seconds or 0))
                    atomic_write_json(destination / "provider-state.json", {
                        "next_request_at_utc": (instant + pd.Timedelta(seconds=seconds)).isoformat(),
                        "last_ticker": ticker, "rate_limited": True})
                state.update({"last_error": str(exc)[:600], "failure_count": failures,
                              "retry_after_at_utc": (instant + pd.Timedelta(seconds=seconds)).isoformat()})
                atomic_write_json(directory / "state.json", state)
                return _result(ticker, directory, destination, instant, status="failed",
                               message="Intraday request failed. Any last valid cached bars are retained.", requested=True)
    except Timeout:
        return _result(ticker, directory, destination, instant, status="busy",
                       message="Another intraday request is already in progress. Showing the selected stock's cached bars.")
