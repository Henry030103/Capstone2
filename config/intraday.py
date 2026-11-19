"""Explicit Stage 5 policy; independent of daily collection and model coverage.

These conservative application limits are not a Yahoo quota or service promise.
"""

from config.datasets import DATA_ROOT

PROVIDER = "yahoo_yfinance"
PROVIDER_LABEL = "Yahoo Finance via yfinance"
INTERVAL = "5m"
BAR_MINUTES = 5
LOOKBACK = "5d"
REFRESH_SECONDS = 120
GLOBAL_REQUEST_GAP_SECONDS = 15
TIMEOUT_SECONDS = 15
MAX_ATTEMPTS = 2
RETRY_BACKOFF_SECONDS = 2
CACHE_TTL_SECONDS = 120
STALE_AFTER_SECONDS = 900
RETAIN_SESSIONS = 5
FINAL_CLOSE_GRACE_SECONDS = 600
CLOSED_MAX_REQUESTS_PER_SESSION = 2
RATE_LIMIT_BACKOFF_SECONDS = 600
FUTURE_TOLERANCE_SECONDS = 5
PRICE_BASIS = "provider_unadjusted"
FEED_DELAY = "Delay not verified"
EXCHANGE_TIMEZONE = "America/New_York"
DISPLAY_TIMEZONES = ("America/New_York", "Asia/Kuala_Lumpur", "UTC")
CACHE_ROOT = DATA_ROOT / "intraday"

# Core intraday stocks; since Stage 9 any listed US or Bursa Malaysia stock is also accepted (see checked_ticker).
SUPPORTED_STOCKS = {
    "AAPL": "Apple", "MSFT": "Microsoft", "AMZN": "Amazon",
    "GOOGL": "Alphabet", "NVDA": "NVIDIA",
}


def checked_ticker(ticker: str) -> str:
    value = str(ticker).strip().upper()
    if value in SUPPORTED_STOCKS:
        return value
    # Stage 9: any stock in the US or Bursa Malaysia directory; each uses its own exchange's regular session.
    from src import universe
    if universe.is_listed(value):
        return value
    raise ValueError(f"Intraday monitoring supports listed US and Bursa Malaysia stocks only; "
                     f"{value or 'this symbol'} is not listed.")


def configuration() -> dict:
    return {
        "provider": PROVIDER, "interval": INTERVAL, "lookback": LOOKBACK,
        "refresh_seconds": REFRESH_SECONDS, "global_request_gap_seconds": GLOBAL_REQUEST_GAP_SECONDS,
        "timeout_seconds": TIMEOUT_SECONDS, "max_attempts": MAX_ATTEMPTS,
        "retry_backoff_seconds": RETRY_BACKOFF_SECONDS, "cache_ttl_seconds": CACHE_TTL_SECONDS,
        "stale_after_seconds": STALE_AFTER_SECONDS, "retain_sessions": RETAIN_SESSIONS,
        "final_close_grace_seconds": FINAL_CLOSE_GRACE_SECONDS,
        "closed_max_requests_per_session": CLOSED_MAX_REQUESTS_PER_SESSION,
        "rate_limit_backoff_seconds": RATE_LIMIT_BACKOFF_SECONDS,
        "price_basis": PRICE_BASIS, "feed_delay": FEED_DELAY,
        "regular_sessions_only": True, "timestamp_semantics": "bar_start",
        "supported_tickers": list(SUPPORTED_STOCKS),
    }
