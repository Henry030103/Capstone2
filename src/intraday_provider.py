"""Replaceable, bounded Yahoo intraday adapter; no rendering or daily requests.

The public history API is used with 5m/5d and explicit unadjusted OHLC. One
logical history attempt may involve several Yahoo HTTP requests (cookies,
timezone lookup and chart data), so application limits are not HTTP quotas.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
import time

import pandas as pd
import yfinance as yf
from yfinance.exceptions import YFRateLimitError

from config.datasets import PROJECT_ROOT
from config import intraday as policy
from src import markets


@dataclass(frozen=True)
class ProviderResult:
    raw: pd.DataFrame
    retrieved_at: datetime
    metadata: dict
    attempt_count: int


class IntradayProviderError(RuntimeError):
    """Bounded provider failure; retained valid intraday data can be displayed."""


class IntradayRateLimitError(IntradayProviderError):
    """Do not retry immediately; shared coordinator imposes provider backoff."""

    rate_limited = True

    def __init__(self, message="Yahoo Finance rate-limited the intraday request.", *, retry_after_seconds=None):
        super().__init__(message)
        self.retry_after_seconds = policy.RATE_LIMIT_BACKOFF_SECONDS if retry_after_seconds is None else retry_after_seconds


REQUEST_SETTINGS = {
    "period": policy.LOOKBACK, "interval": policy.INTERVAL,
    "prepost": False, "actions": False, "auto_adjust": False,
    "back_adjust": False, "repair": False, "keepna": True,
    "rounding": False, "timeout": policy.TIMEOUT_SECONDS,
}


def fetch_intraday(ticker: str, *, attempts=policy.MAX_ATTEMPTS, sleep=time.sleep) -> ProviderResult:
    """Fetch only this ticker's bounded recent bars; never synthetic fallback.

    Generic failures retry at most twice with a two-second backoff. A rate-limit
    response raises immediately so all sessions can share a longer cooldown.
    No API key, account, paid subscription or public quote entitlement is used.
    """
    ticker = policy.checked_ticker(ticker)
    if not isinstance(attempts, int) or not 1 <= attempts <= policy.MAX_ATTEMPTS:
        raise ValueError(f"Intraday attempts must be between 1 and {policy.MAX_ATTEMPTS}.")
    # Reuse the existing project's yfinance tooling cache, not any daily dataset.
    cache = PROJECT_ROOT / ".logs" / "yfinance"
    cache.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache))
    failures = []
    for attempt in range(attempts):
        try:
            instrument = yf.Ticker(markets.provider_symbol(ticker))   # 'MY.1155' -> '1155.KL'; US unchanged
            raw = instrument.history(**REQUEST_SETTINGS)
            if not isinstance(raw, pd.DataFrame) or raw.empty:
                raise IntradayProviderError("The provider returned no intraday observations.")
            # The successful history call has already loaded these scalar fields;
            # do not request lazy tradingPeriods, quotes, info or daily history.
            try:
                history_metadata = instrument.history_metadata
                metadata = {key: history_metadata.get(key) for key in (
                    "currency", "exchangeName", "fullExchangeName", "exchangeTimezoneName",
                    "instrumentType", "dataGranularity", "range", "exchangeDataDelayedBy",
                ) if history_metadata.get(key) is not None}
            except Exception:
                metadata = {}
            metadata.update({
                "provider": policy.PROVIDER, "provider_label": policy.PROVIDER_LABEL,
                "ticker": ticker, "interval": policy.INTERVAL, "lookback": policy.LOOKBACK,
                "price_basis": policy.PRICE_BASIS, "auto_adjust": False,
                "prepost": False, "timestamp_semantics": "bar_start",
                "feed_delay": policy.FEED_DELAY,
                "coverage": "Yahoo Finance regular-session historical chart bars; feed consolidation and exact delay not verified",
                "bar_completeness_basis": "scheduled bar end compared with observation time; provider revisions remain possible",
            })
            return ProviderResult(raw, datetime.now(timezone.utc), metadata, attempt + 1)
        except YFRateLimitError as exc:
            raise IntradayRateLimitError() from exc
        except IntradayRateLimitError:
            raise
        except Exception as exc:
            failures.append(f"Attempt {attempt + 1}: {type(exc).__name__}: {str(exc)[:240]}")
            if attempt + 1 < attempts:
                sleep(policy.RETRY_BACKOFF_SECONDS)
    raise IntradayProviderError(f"{ticker} intraday request failed after {attempts} attempt(s). " + " | ".join(failures))
