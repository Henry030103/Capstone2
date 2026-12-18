"""Company profile (website, sector, industry, description ...) from Yahoo Finance.

Used for the stock-page logo and, later, the company-information block. Profile data is
descriptive only; it never feeds the forecasting models. Results are cached on disk for
30 days; failures are remembered in memory for five minutes so a slow or blocked network does
not delay every page view. The home stocks also have a built-in website address, so their logos
still show when Yahoo does not answer. Offline mode (``CAPSTONE_UNIVERSE_OFFLINE=1``, also set by the
tests) never touches the network.
"""

from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path
from urllib.parse import urlparse

from config.datasets import DATA_ROOT
from src import markets

CACHE_DAYS = 30
FAILURE_RETRY_SECONDS = 300
OFFLINE_ENV = "CAPSTONE_UNIVERSE_OFFLINE"
CACHE_DIR_ENV = "CAPSTONE_UNIVERSE_DIR"
FIELDS = ("longName", "shortName", "website", "sector", "industry", "city", "state", "country",
          "fullTimeEmployees", "longBusinessSummary", "marketCap", "trailingPE", "trailingEps",
          "dividendYield", "beta", "floatShares", "sharesOutstanding", "totalRevenue",
          "netIncomeToCommon", "currency", "financialCurrency")
CACHE_VERSION = 3          # raise when FIELDS change so older saved copies are fetched again
LOGO_SERVICE = "https://www.google.com/s2/favicons?domain={domain}&sz=128"
# Website of each home stock, used for the logo only when Yahoo returns no profile. Yahoo's own
# website value, when present, always wins. Other stocks still depend on Yahoo for their logo.
KNOWN_WEBSITES = {"AAPL": "apple.com", "MSFT": "microsoft.com", "AMZN": "amazon.com",
                  "GOOGL": "abc.xyz", "NVDA": "nvidia.com", "MY.1155": "maybank.com"}

_failures: dict[str, float] = {}


def _cache_path(ticker: str) -> Path:
    override = os.environ.get(CACHE_DIR_ENV)
    root = Path(override) if override else DATA_ROOT / "universe"
    safe = "".join(ch for ch in ticker if ch.isalnum() or ch in "._-")
    return root / "company" / f"{safe}.json"


def _read_cache(ticker: str) -> dict | None:
    path = _cache_path(ticker)
    try:
        if time.time() - path.stat().st_mtime > CACHE_DAYS * 86400:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or data.pop("_v", None) != CACHE_VERSION:
            return None
        return data
    except (OSError, ValueError):
        return None


def _write_cache(ticker: str, data: dict) -> None:
    path = _cache_path(ticker)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**data, "_v": CACHE_VERSION}, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass                                   # the profile still works for this view


def _tidy_name(name) -> str | None:
    """Collapse stray spaces and drop a leading Mr./Ms./Mrs./Mdm. as Yahoo writes names."""
    words = str(name or "").split()
    if words and words[0].lower().rstrip(".") in {"mr", "ms", "mrs", "mdm", "miss"}:
        words = words[1:]
    return " ".join(words) or None


def _officer(info: dict) -> str | None:
    for officer in info.get("companyOfficers") or []:
        title = str(officer.get("title", "")).lower()
        if "chief executive" in title or "ceo" in re.split("[^a-z]+", title):
            return _tidy_name(officer.get("name"))
    return None


def _fetch(ticker: str) -> dict:
    import yfinance as yf                      # imported lazily: the page works without it loaded

    info = yf.Ticker(markets.provider_symbol(ticker)).get_info() or {}
    data = {key: info[key] for key in FIELDS if info.get(key) not in (None, "")}
    ceo = _officer(info)
    if ceo:
        data["ceo"] = ceo
    return data


def profile(ticker: str) -> dict:
    """Descriptive profile for one stock, or {} when unavailable. Never raises."""
    cached = _read_cache(ticker)
    if cached is not None:
        return cached
    if os.environ.get(OFFLINE_ENV) == "1":
        return {}
    if time.time() - _failures.get(ticker, 0.0) < FAILURE_RETRY_SECONDS:
        return {}
    data = {}
    for _attempt in range(2):                  # Yahoo sometimes refuses one request and accepts the next
        try:
            data = _fetch(ticker)
        except Exception:                      # Yahoo is best-effort here: any failure means "no profile"
            data = {}
        if data:
            break
    if data:
        _write_cache(ticker, data)
    else:
        _failures[ticker] = time.time()
    return data


def website_domain(data: dict) -> str | None:
    """Bare domain of the company website ('apple.com'), or None."""
    url = str(data.get("website") or "").strip()
    if not url:
        return None
    host = urlparse(url if "//" in url else f"https://{url}").hostname or ""
    host = host.lower().removeprefix("www.")
    ok = host and "." in host and all(ch.isalnum() or ch in ".-" for ch in host)
    return host if ok else None


def logo_url(data: dict, ticker: str | None = None) -> str | None:
    """Logo link from the profile's website, or from the built-in address of a home stock."""
    domain = website_domain(data) or KNOWN_WEBSITES.get(str(ticker or "").upper())
    return LOGO_SERVICE.format(domain=domain) if domain else None
