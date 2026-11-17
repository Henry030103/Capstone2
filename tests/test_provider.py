"""Synthetic provider fixtures only; these tests never contact Yahoo Finance."""

from datetime import date

import pandas as pd
import pytest

from src import provider


def _isolate_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(provider, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(provider.yf, "set_tz_cache_location", lambda path: None)


def test_explicit_settings_and_preservation_of_original_response(monkeypatch, tmp_path):
    _isolate_cache(monkeypatch, tmp_path)
    original = pd.DataFrame(
        {("Close", "AAPL"): [123.45678901234567], ("Volume", "AAPL"): [12345]},
        index=pd.DatetimeIndex(["2025-12-31"], tz="America/New_York", name="Date"),
    )
    before = original.copy(deep=True)
    calls = []

    def fake_download(ticker, **kwargs):
        calls.append((ticker, kwargs))
        return original

    monkeypatch.setattr(provider.yf, "download", fake_download)
    result = provider.download_history("AAPL", date(2016, 1, 1), date(2026, 1, 1))
    assert result is original
    pd.testing.assert_frame_equal(result, before)
    ticker, settings = calls[0]
    assert ticker == "AAPL"
    assert settings["start"] == "2016-01-01"
    assert settings["end"] == "2026-01-01"
    assert settings["interval"] == "1d"
    assert settings["auto_adjust"] is True
    for setting in ("back_adjust", "repair", "rounding", "threads", "prepost"):
        assert settings[setting] is False
    assert settings["keepna"] is True
    assert settings["ignore_tz"] is False
    assert settings["timeout"] == 30


def test_empty_and_failed_attempts_have_bounded_backoff(monkeypatch, tmp_path):
    _isolate_cache(monkeypatch, tmp_path)
    calls, sleeps = [], []

    def failing_download(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            return pd.DataFrame()
        raise TimeoutError("Synthetic network timeout")

    monkeypatch.setattr(provider.yf, "download", failing_download)
    with pytest.raises(provider.DownloadError, match="after 3 attempts"):
        provider.download_history(
            "AAPL", date(2016, 1, 1), date(2026, 1, 1), sleep=sleeps.append
        )
    assert len(calls) == 3
    assert sleeps == [1, 2]


def test_retry_count_cannot_be_unbounded():
    with pytest.raises(ValueError):
        provider.download_history("AAPL", date(2016, 1, 1), date(2026, 1, 1), attempts=20)
