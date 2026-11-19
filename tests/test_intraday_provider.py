"""Mocked provider traffic only; no Yahoo calls or daily data changes."""

from datetime import datetime, timezone

import pandas as pd
import pytest
from yfinance.exceptions import YFRateLimitError

from config import intraday as policy
from src import intraday_provider as provider


@pytest.fixture
def provider_backend(monkeypatch, tmp_path):
    state = {"settings": [], "tickers": [], "responses": [], "sleeps": [], "cache": []}
    class Instrument:
        history_metadata = {"currency": "USD", "exchangeTimezoneName": "America/New_York", "exchangeName": "NMS"}
        def history(self, **kwargs):
            state["settings"].append(kwargs)
            response = state["responses"].pop(0)
            if isinstance(response, Exception):
                raise response
            return response
    def ticker(value):
        state["tickers"].append(value)
        return Instrument()
    monkeypatch.setattr(provider, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(provider.yf, "Ticker", ticker)
    monkeypatch.setattr(provider.yf, "set_tz_cache_location", lambda value: state["cache"].append(value))
    return state


def raw_bars():
    return pd.DataFrame({"Open": [100.], "High": [102.], "Low": [99.], "Close": [101.], "Volume": [1000.]},
                        index=pd.DatetimeIndex(["2026-03-09T13:30:00Z"]))


def test_adapter_requests_selected_ticker_recent_regular_unadjusted_bars_only(provider_backend):
    state = provider_backend
    raw = raw_bars()
    state["responses"] = [raw]
    result = provider.fetch_intraday("aapl", sleep=state["sleeps"].append)
    assert state["tickers"] == ["AAPL"]
    assert result.raw is raw and result.attempt_count == 1
    assert result.retrieved_at.tzinfo is not None
    assert state["settings"] == [provider.REQUEST_SETTINGS]
    settings = state["settings"][0]
    assert settings["period"] == "5d" and settings["interval"] == "5m"
    assert settings["prepost"] is settings["auto_adjust"] is settings["back_adjust"] is False
    assert settings["repair"] is settings["actions"] is settings["rounding"] is False
    assert settings["keepna"] is True and settings["timeout"] == 15
    assert "raise_errors" not in settings and "start" not in settings
    assert result.metadata["feed_delay"] == "Delay not verified"
    assert result.metadata["price_basis"] == policy.PRICE_BASIS
    assert result.metadata["exchangeName"] == "NMS"
    assert state["sleeps"] == []


def test_generic_failure_retries_only_with_bounded_backoff(provider_backend):
    state = provider_backend
    state["responses"] = [TimeoutError("synthetic timeout"), raw_bars()]
    result = provider.fetch_intraday("MSFT", sleep=state["sleeps"].append)
    assert result.attempt_count == 2 and len(state["settings"]) == 2
    assert state["sleeps"] == [policy.RETRY_BACKOFF_SECONDS]


def test_rate_limit_is_immediate_and_never_retried(provider_backend):
    state = provider_backend
    state["responses"] = [YFRateLimitError(), raw_bars()]
    with pytest.raises(provider.IntradayRateLimitError) as error:
        provider.fetch_intraday("NVDA", sleep=state["sleeps"].append)
    assert error.value.retry_after_seconds == 600
    assert len(state["settings"]) == 1 and state["sleeps"] == []


def test_empty_response_is_failure_not_fabricated_prices(provider_backend):
    state = provider_backend
    state["responses"] = [pd.DataFrame(), pd.DataFrame()]
    with pytest.raises(provider.IntradayProviderError, match="no intraday observations"):
        provider.fetch_intraday("AMZN", sleep=state["sleeps"].append)
    assert len(state["settings"]) == 2


@pytest.mark.parametrize("attempts", [0, 3, 1.5])
def test_attempt_limits_checked_before_request(provider_backend, attempts):
    with pytest.raises(ValueError, match="attempts"):
        provider.fetch_intraday("GOOGL", attempts=attempts)
    assert not provider_backend["settings"]


def test_unsupported_ticker_rejected_before_request(provider_backend):
    with pytest.raises(ValueError, match="listed US and Bursa Malaysia stocks only"):
        provider.fetch_intraday("ZZZZQ")
    assert not provider_backend["tickers"]
