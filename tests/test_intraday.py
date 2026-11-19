"""Synthetic isolated coordinator/cache checks; no real provider or model fit."""

import hashlib
import json
from pathlib import Path

from filelock import FileLock
import pandas as pd
import pytest

from config import intraday as policy
from src import intraday
from src.intraday_calendar import session_context
from src.intraday_provider import IntradayProviderError, IntradayRateLimitError, ProviderResult
from src.intraday_validation import empty_bars, normalize_intraday
from src.storage import json_bytes, read_json


OPEN = pd.Timestamp("2026-03-09T14:00:00Z")


def raw_bars(times=None, close=101.0):
    times = times or ["2026-03-09T13:30:00Z"]
    return pd.DataFrame({"Open": [100.] * len(times), "High": [110.] * len(times),
                         "Low": [90.] * len(times), "Close": [close] * len(times),
                         "Volume": [1000.] * len(times)}, index=pd.DatetimeIndex(times))


def fetcher_at(stamp=OPEN, *, times=None, close=101., calls=None):
    def fetch(ticker):
        if calls is not None:
            calls.append(ticker)
        return ProviderResult(raw_bars(times, close), pd.Timestamp(stamp).to_pydatetime(),
                              {"ticker": ticker, "synthetic": True}, 1)
    return fetch


def normalized(times=None, *, ticker="AAPL", now=OPEN, close=101.):
    return normalize_intraday(raw_bars(times, close), ticker, now, now=now)[0]


def test_cached_read_does_not_fetch_or_create_storage(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("A cached read must never contact the provider")
    monkeypatch.setattr(intraday, "fetch_intraday", forbidden)
    result = intraday.get_intraday("AAPL", now=OPEN, root=tmp_path / "intraday")
    assert result["status"] == "unavailable" and result["frame"].empty
    assert result["requested"] is False
    assert not (tmp_path / "intraday").exists()


def test_success_is_selected_ticker_and_atomic_checked_cache(tmp_path):
    calls = []
    result = intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path,
                                       fetcher=fetcher_at(calls=calls))
    assert result["status"] == "updated" and result["requested"] is True
    assert calls == ["AAPL"] and set(result["frame"]["Ticker"]) == {"AAPL"}
    envelope = read_json(tmp_path / "AAPL/current.json")
    payload = envelope["payload"]
    assert hashlib.sha256(json_bytes(payload)).hexdigest() == envelope["sha256"]
    assert payload["purpose"] == "intraday_monitoring"
    assert payload["metadata"]["ticker"] == payload["bars"][0]["Ticker"] == "AAPL"
    replay = intraday.get_intraday("AAPL", now=OPEN, root=tmp_path)
    pd.testing.assert_frame_equal(replay["frame"], result["frame"])
    assert replay["metadata"]["feed_delay"] == "Delay not verified"
    assert replay["metadata"]["price_basis"] == policy.PRICE_BASIS


def test_same_ticker_cooldown_and_shared_cross_session_cache(tmp_path):
    calls = []
    intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path, fetcher=fetcher_at(calls=calls))
    denied = intraday.refresh_intraday("AAPL", now=OPEN + pd.Timedelta(seconds=119), root=tmp_path,
                                      fetcher=fetcher_at(calls=calls))
    assert denied["status"] == "cooldown" and not denied["requested"]
    assert len(denied["frame"]) == 1 and calls == ["AAPL"]
    allowed = intraday.refresh_intraday("AAPL", now=OPEN + pd.Timedelta(seconds=120), root=tmp_path,
                                        fetcher=fetcher_at(OPEN + pd.Timedelta(seconds=120), calls=calls))
    assert allowed["requested"] and calls == ["AAPL", "AAPL"]


def test_global_gap_applies_to_another_selected_stock(tmp_path):
    calls = []
    intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path, fetcher=fetcher_at(calls=calls))
    denied = intraday.refresh_intraday("MSFT", now=OPEN + pd.Timedelta(seconds=14), root=tmp_path,
                                      fetcher=fetcher_at(calls=calls))
    assert denied["status"] == "cooldown" and denied["frame"].empty and not denied["requested"]
    allowed = intraday.refresh_intraday("MSFT", now=OPEN + pd.Timedelta(seconds=15), root=tmp_path,
                                        fetcher=fetcher_at(OPEN + pd.Timedelta(seconds=15), calls=calls))
    assert allowed["requested"] and calls == ["AAPL", "MSFT"]
    assert set(allowed["frame"]["Ticker"]) == {"MSFT"}


def test_overlapping_request_returns_only_cached_selected_stock(tmp_path):
    intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path, fetcher=fetcher_at())
    with FileLock(str(tmp_path / ".request.lock"), timeout=0):
        result = intraday.refresh_intraday("AAPL", now=OPEN + pd.Timedelta(minutes=3), root=tmp_path,
                                           fetcher=lambda ticker: pytest.fail("Overlap must not fetch"))
    assert result["status"] == "busy" and not result["requested"]
    assert len(result["frame"]) == 1 and set(result["frame"]["Ticker"]) == {"AAPL"}


def test_generic_failure_retains_last_valid_cache_and_increases_backoff(tmp_path):
    intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path, fetcher=fetcher_at())
    cache = (tmp_path / "AAPL/current.json").read_bytes()
    def fail(ticker):
        raise IntradayProviderError("Synthetic provider failure")
    failed_at = OPEN + pd.Timedelta(minutes=2)
    result = intraday.refresh_intraday("AAPL", now=failed_at, root=tmp_path, fetcher=fail)
    assert result["status"] == "failed" and result["requested"] and len(result["frame"]) == 1
    assert "Synthetic provider failure" in result["message"]
    assert (tmp_path / "AAPL/current.json").read_bytes() == cache
    second_at = failed_at + pd.Timedelta(seconds=120)
    intraday.refresh_intraday("AAPL", now=second_at, root=tmp_path, fetcher=fail)
    state = read_json(tmp_path / "AAPL/state.json")
    assert state["failure_count"] == 2
    assert pd.Timestamp(state["retry_after_at_utc"]) == second_at + pd.Timedelta(seconds=240)
    replay = intraday.get_intraday("AAPL", now=second_at, root=tmp_path)
    assert replay["status"] == "failed" and len(replay["frame"]) == 1


def test_rate_limit_backoff_is_global_and_respects_longer_retry_after(tmp_path):
    calls = []
    def limited(ticker):
        calls.append(ticker)
        raise IntradayRateLimitError(retry_after_seconds=900)
    result = intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path, fetcher=limited)
    assert result["status"] == "failed" and result["requested"]
    state = read_json(tmp_path / "provider-state.json")
    assert state["rate_limited"] and pd.Timestamp(state["next_request_at_utc"]) == OPEN + pd.Timedelta(seconds=900)
    denied = intraday.refresh_intraday("MSFT", now=OPEN + pd.Timedelta(seconds=601), root=tmp_path,
                                      fetcher=fetcher_at(calls=calls))
    assert not denied["requested"] and denied["status"] == "cooldown" and calls == ["AAPL"]


def test_closed_initial_then_one_final_refresh_and_suppression_until_open(tmp_path):
    first = pd.Timestamp("2026-03-09T20:02:00Z")
    final = pd.Timestamp("2026-03-09T20:10:00Z")
    times = ["2026-03-09T19:55:00Z"]
    calls = []
    initial = intraday.refresh_intraday("AAPL", now=first, root=tmp_path, fetcher=fetcher_at(first, times=times, calls=calls))
    assert initial["requested"] and initial["freshness"]["status"] == "historical"
    denied = intraday.refresh_intraday("AAPL", now=first + pd.Timedelta(minutes=3), root=tmp_path,
                                      fetcher=fetcher_at(calls=calls))
    assert denied["status"] == "cooldown" and not denied["requested"]
    done = intraday.refresh_intraday("AAPL", now=final, root=tmp_path, fetcher=fetcher_at(final, times=times, calls=calls))
    assert done["requested"]
    later = intraday.refresh_intraday("AAPL", now=final + pd.Timedelta(hours=2), root=tmp_path,
                                       fetcher=fetcher_at(calls=calls))
    assert later["status"] == "closed" and not later["requested"] and calls == ["AAPL", "AAPL"]
    assert pd.Timestamp(later["next_eligible_refresh_at_utc"]) == pd.Timestamp("2026-03-10T13:30:00Z")


def test_closed_success_after_grace_needs_only_one_request(tmp_path):
    stamp = pd.Timestamp("2026-03-09T20:20:00Z")
    calls = []
    intraday.refresh_intraday("AAPL", now=stamp, root=tmp_path,
                              fetcher=fetcher_at(stamp, times=["2026-03-09T19:55:00Z"], calls=calls))
    result = intraday.refresh_intraday("AAPL", now=stamp + pd.Timedelta(minutes=3), root=tmp_path,
                                       fetcher=fetcher_at(calls=calls))
    assert not result["requested"] and result["status"] == "closed" and calls == ["AAPL"]


def test_closed_failure_budget_is_bounded_at_two_logical_requests(tmp_path):
    calls = []
    def fail(ticker):
        calls.append(ticker)
        raise IntradayProviderError("Synthetic closed-session failure")
    stamp = pd.Timestamp("2026-03-09T20:12:00Z")
    assert intraday.refresh_intraday("AAPL", now=stamp, root=tmp_path, fetcher=fail)["requested"]
    assert intraday.refresh_intraday("AAPL", now=stamp + pd.Timedelta(minutes=2), root=tmp_path, fetcher=fail)["requested"]
    result = intraday.refresh_intraday("AAPL", now=stamp + pd.Timedelta(hours=1), root=tmp_path, fetcher=fail)
    assert not result["requested"] and result["status"] == "closed" and calls == ["AAPL", "AAPL"]


def test_revision_replaces_same_candle_and_keeps_only_two_envelopes(tmp_path):
    for index in range(3):
        stamp = OPEN + pd.Timedelta(minutes=2 * index)
        result = intraday.refresh_intraday("AAPL", now=stamp, root=tmp_path, fetcher=fetcher_at(stamp, close=101 + index))
        assert len(result["frame"]) == 1
    assert result["frame"].iloc[-1]["Close"] == 103
    assert result["metadata"]["revisions"]["revised_ohlcv_bars"] == 1
    assert {p.name for p in (tmp_path / "AAPL").iterdir()} == {"current.json", "previous.json", "state.json"}
    previous, _ = intraday._decode(read_json(tmp_path / "AAPL/previous.json"), "AAPL")
    assert previous.iloc[-1]["Close"] == 102


def test_cache_is_bounded_to_five_available_regular_sessions(tmp_path):
    times = [f"2026-03-{day:02}T13:30:00Z" for day in (9, 10, 11, 12, 13, 16)]
    stamp = pd.Timestamp("2026-03-16T14:00:00Z")
    result = intraday.refresh_intraday("AAPL", now=stamp, root=tmp_path, fetcher=fetcher_at(stamp, times=times))
    assert result["frame"]["SessionDate"].nunique() == 5
    assert "2026-03-09" not in set(result["frame"]["SessionDate"])


def test_corrupt_current_cache_recovers_previous_without_mutating_either(tmp_path):
    intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path, fetcher=fetcher_at())
    intraday.refresh_intraday("AAPL", now=OPEN + pd.Timedelta(minutes=2), root=tmp_path,
                              fetcher=fetcher_at(OPEN + pd.Timedelta(minutes=2), close=102))
    current = tmp_path / "AAPL/current.json"
    envelope = read_json(current)
    envelope["payload"]["bars"][0]["Close"] = 109
    current.write_text(json.dumps(envelope), encoding="utf-8")
    current_before = current.read_bytes()
    previous = (tmp_path / "AAPL/previous.json").read_bytes()
    result = intraday.get_intraday("AAPL", now=OPEN + pd.Timedelta(minutes=3), root=tmp_path)
    assert result["frame"].iloc[-1]["Close"] == 101
    assert "Recovered previous valid" in result["message"]
    assert current.read_bytes() == current_before and (tmp_path / "AAPL/previous.json").read_bytes() == previous


@pytest.mark.parametrize("ticker", ["ZZZZQ", "../AAPL", "", None])
def test_unsupported_ticker_is_rejected_before_any_write(tmp_path, ticker):
    # Since Stage 9 any listed US stock is accepted; unlisted or malformed symbols are still refused.
    with pytest.raises(ValueError, match="listed US and Bursa Malaysia stocks only"):
        intraday.refresh_intraday(ticker, now=OPEN, root=tmp_path, fetcher=lambda t: pytest.fail("Must not fetch"))
    assert not list(tmp_path.iterdir())


def test_stock_read_does_not_borrow_another_ticker_cache(tmp_path):
    intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path, fetcher=fetcher_at())
    result = intraday.get_intraday("MSFT", now=OPEN, root=tmp_path)
    assert result["frame"].empty and result["ticker"] == "MSFT"


def test_atomic_publication_failure_keeps_old_current_cache(tmp_path, monkeypatch):
    intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path, fetcher=fetcher_at())
    current = tmp_path / "AAPL/current.json"
    before = current.read_bytes()
    original = intraday.atomic_write_json
    def fail_current(path, value):
        if path.name == "current.json":
            raise OSError("Synthetic atomic publication failure")
        return original(path, value)
    monkeypatch.setattr(intraday, "atomic_write_json", fail_current)
    result = intraday.refresh_intraday("AAPL", now=OPEN + pd.Timedelta(minutes=2), root=tmp_path,
                                       fetcher=fetcher_at(OPEN + pd.Timedelta(minutes=2), close=102))
    assert result["status"] == "failed" and result["frame"].iloc[-1]["Close"] == 101
    assert current.read_bytes() == before


def test_compatible_previous_close_requires_prior_session_final_bar(tmp_path):
    times = ["2026-03-06T20:55:00Z", "2026-03-09T13:30:00Z"]
    frame = normalized(times, close=101.)
    frame.loc[frame.index[-1], "Close"] = 103.
    reference = intraday.previous_close_reference(frame)
    assert reference["available"] and reference["session_date"] == "2026-03-06"
    assert reference["change"] == 2 and reference["percent"] == pytest.approx(2 / 101 * 100)
    assert "not an official auction" in reference["reference_kind"]


@pytest.mark.parametrize("failure", ["missing_prior", "missing_terminal", "wrong_basis", "wrong_provider", "provisional"])
def test_incompatible_previous_close_is_unavailable(failure):
    frame = normalized(["2026-03-06T20:55:00Z", "2026-03-09T13:30:00Z"])
    if failure == "missing_prior":
        frame = frame.iloc[-1:].copy()
    elif failure == "missing_terminal":
        frame.loc[0, "BarEnd"] -= pd.Timedelta(minutes=5)
    elif failure == "wrong_basis":
        frame.loc[0, "PriceBasis"] = "adjusted"
    elif failure == "wrong_provider":
        frame.loc[0, "Provider"] = "another-provider"
    else:
        frame.loc[0, "IsComplete"] = False
    assert not intraday.previous_close_reference(frame)["available"]


def test_weekend_closure_is_historical_not_wallclock_stale():
    frame = normalized(["2026-03-06T20:55:00Z"], now=pd.Timestamp("2026-03-06T21:01:00Z"))
    saturday = pd.Timestamp("2026-03-07T18:00:00Z")
    result = intraday.freshness(frame, session_context(saturday), saturday)
    assert result["status"] == "historical" and result["feed_delay"] == "Delay not verified"


def test_open_session_stale_policy_and_previous_session_waiting():
    frame = normalized()
    stamp = pd.Timestamp("2026-03-09T14:00:01Z")
    assert intraday.freshness(frame, session_context(stamp), stamp)["status"] == "stale"
    previous = normalized(["2026-03-06T20:55:00Z"])
    opening = pd.Timestamp("2026-03-09T13:35:00Z")
    assert intraday.freshness(previous, session_context(opening), opening)["status"] == "waiting"


def test_provisional_flag_keeps_retrieval_snapshot_meaning():
    stamp = pd.Timestamp("2026-03-09T13:32:00Z")
    frame = normalized(now=stamp)
    result = intraday.freshness(frame, session_context(stamp), stamp)
    assert result["status"] == "current" and result["provisional"]


def test_intraday_only_operations_never_modify_sibling_protected_files(tmp_path):
    protected = tmp_path / "monitoring" / "frozen-daily.bin"
    protected.parent.mkdir()
    protected.write_bytes(b"SYNTHETIC PROTECTED DAILY INPUT")
    before = protected.read_bytes()
    intraday.refresh_intraday("AAPL", now=OPEN, root=tmp_path / "intraday", fetcher=fetcher_at())
    assert protected.read_bytes() == before
    assert set(p.name for p in tmp_path.iterdir()) == {"intraday", "monitoring"}
