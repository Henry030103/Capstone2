"""US stock directory built from the official Nasdaq Trader symbol files.

Two public files list every security on US exchanges:

* ``nasdaqlisted.txt`` – securities listed on Nasdaq;
* ``otherlisted.txt``  – securities listed on NYSE, NYSE American, NYSE Arca,
  Cboe and other US exchanges.

Only operating-company shares are kept: test issues, ETFs, NextShares,
warrants, rights, units, preferred shares, notes and similar instruments are
removed. The directory supplies names and exchanges for search; it never
contains prices. Market data for a listed stock is downloaded separately and
only when someone opens that stock.

The directory refreshes at most once a day. If the download fails, the last
saved copy is used, and a snapshot committed in ``reference/`` guarantees the
dashboard works on a first run or offline.
"""

from __future__ import annotations

import csv
from datetime import datetime, timedelta, timezone
import io
import json
import os
from pathlib import Path
import re
import urllib.request

import pandas as pd

from config.datasets import DATA_ROOT, PROJECT_ROOT
from config.stocks import DASHBOARD_STOCKS, RESEARCH_STOCKS


SOURCES = {
    "nasdaq": "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
    "other": "https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt",
}
SOURCE_LABEL = "Nasdaq Trader symbol directory (nasdaqlisted.txt and otherlisted.txt)"
SNAPSHOT = PROJECT_ROOT / "reference" / "us_stocks.csv"
OFFLINE_ENV = "CAPSTONE_UNIVERSE_OFFLINE"
CACHE_DIR_ENV = "CAPSTONE_UNIVERSE_DIR"
MAX_AGE = timedelta(hours=24)
TIMEOUT_SECONDS = 20
USER_AGENT = "MarketDesk/1.0 (university decision-support project)"
MINIMUM_ROWS = 3000          # a much smaller download is treated as incomplete
COLUMNS = ["ticker", "symbol", "name", "exchange"]

MARKET_LABEL = "United States"
EXCHANGES = ("Nasdaq", "NYSE", "NYSE American", "Other US exchanges")
OTHER_EXCHANGE_CODES = {"N": "NYSE", "A": "NYSE American"}   # every other code is grouped as "Other US exchanges"

EXCLUDED_NAME = re.compile(
    # Ordinary ADRs (e.g. "American Depositary Shares each representing ... Ordinary Shares") are kept;
    # preferred depositary shares are still removed by "preferred" or "%".
    r"\b(warrants?|rights?|units?|preferred|preference|notes?|debentures?|subordinated|"
    r"perpetual|fixed[- ]rate|floating[- ]rate|trust preferred|contingent value|when issued|"
    r"baby bond|senior)\b|%",
    re.IGNORECASE,
)
SHARE_SUFFIX = re.compile(
    r"\s*[-,]?\s*(?P<class>class\s+[a-z0-9]+\s+)?"
    r"(common stock|common shares|ordinary shares?|capital stock|common units|"
    r"shares of beneficial interest|american deposit[ao]ry shares?|american deposit[ao]ry receipts?|"
    r"new york registry shares|ads|adr)"
    r"\b.*$",
    re.IGNORECASE,
)


class UniverseError(RuntimeError):
    """The stock directory could not be built or read."""


# --------------------------------------------------------------------------- parsing

def clean_name(raw: str) -> str:
    """'Alphabet Inc. - Class A Common Stock' -> 'Alphabet Inc. (Class A)'."""
    name = " ".join(str(raw).split())
    match = SHARE_SUFFIX.search(name)
    share_class = None
    if match:
        share_class = (match.group("class") or "").strip().title() or None
        name = name[: match.start()].strip(" -,")
    if not name:
        name = " ".join(str(raw).split())
    return f"{name} ({share_class})" if share_class else name


def yahoo_symbol(symbol: str) -> str:
    """Exchange symbols use '.' for share classes; Yahoo Finance uses '-' (BRK.B -> BRK-B)."""
    return symbol.strip().upper().replace(".", "-")


def _rows(text: str) -> list[dict]:
    lines = [line for line in text.splitlines() if line.strip() and not line.startswith("File Creation Time")]
    if len(lines) < 2:
        raise UniverseError("The symbol file is empty.")
    return list(csv.DictReader(io.StringIO("\n".join(lines)), delimiter="|"))


def _keep(name: str, symbol: str, etf: str, test_issue: str) -> bool:
    if etf.strip().upper() == "Y" or test_issue.strip().upper() == "Y":
        return False
    if not re.fullmatch(r"[A-Z][A-Z0-9.]{0,9}", symbol):
        return False
    return not EXCLUDED_NAME.search(name)


def parse_nasdaq(text: str) -> pd.DataFrame:
    records = []
    for row in _rows(text):
        symbol, name = row.get("Symbol", "").strip().upper(), row.get("Security Name", "")
        if row.get("NextShares", "N").strip().upper() == "Y":
            continue
        if _keep(name, symbol, row.get("ETF", "N"), row.get("Test Issue", "N")):
            records.append({"ticker": yahoo_symbol(symbol), "symbol": symbol, "name": clean_name(name),
                            "exchange": "Nasdaq"})
    return pd.DataFrame(records, columns=COLUMNS)


def parse_other(text: str) -> pd.DataFrame:
    records = []
    for row in _rows(text):
        symbol, name = row.get("ACT Symbol", "").strip().upper(), row.get("Security Name", "")
        if _keep(name, symbol, row.get("ETF", "N"), row.get("Test Issue", "N")):
            exchange = OTHER_EXCHANGE_CODES.get(row.get("Exchange", "").strip().upper(), "Other US exchanges")
            records.append({"ticker": yahoo_symbol(symbol), "symbol": symbol, "name": clean_name(name),
                            "exchange": exchange})
    return pd.DataFrame(records, columns=COLUMNS)


def build(nasdaq_text: str, other_text: str) -> pd.DataFrame:
    frame = pd.concat([parse_nasdaq(nasdaq_text), parse_other(other_text)], ignore_index=True)
    frame = frame.drop_duplicates(subset="ticker", keep="first").sort_values("ticker").reset_index(drop=True)
    missing = [ticker for ticker in RESEARCH_STOCKS if ticker not in set(frame["ticker"])]
    if len(frame) < MINIMUM_ROWS or missing:
        raise UniverseError(f"The symbol directory looks incomplete ({len(frame)} stocks; missing {missing}).")
    return frame


# --------------------------------------------------------------------------- storage

def cache_dir() -> Path:
    override = os.environ.get(CACHE_DIR_ENV)
    return Path(override) if override else DATA_ROOT / "universe"


def _write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp")
    temporary.write_text(text, encoding="utf-8")
    os.replace(temporary, path)


def _fetch(url: str) -> str:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:   # noqa: S310 - fixed official URLs
        return response.read().decode("utf-8", "replace")


def refresh(now: datetime | None = None, *, fetch=_fetch) -> dict:
    """Download both official files and replace the cached directory atomically."""
    instant = now or datetime.now(timezone.utc)
    frame = build(fetch(SOURCES["nasdaq"]), fetch(SOURCES["other"]))
    folder = cache_dir()
    _write_atomic(folder / "us_stocks.csv", frame.to_csv(index=False))
    info = {"source": SOURCE_LABEL, "urls": SOURCES, "fetched_at_utc": instant.isoformat(), "rows": len(frame)}
    _write_atomic(folder / "us_stocks.json", json.dumps(info, indent=2))
    return info


def _read(path: Path) -> pd.DataFrame:
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    if list(frame.columns) != COLUMNS or len(frame) < MINIMUM_ROWS:
        raise UniverseError(f"{path.name} is not a valid stock directory.")
    return frame


def load(now: datetime | None = None, *, fetch=_fetch, allow_refresh: bool = True) -> tuple[pd.DataFrame, dict]:
    """Fresh cache → refresh (once a day) → stale cache → committed snapshot."""
    instant = now or datetime.now(timezone.utc)
    folder = cache_dir()
    cached, info_path = folder / "us_stocks.csv", folder / "us_stocks.json"
    info = {}
    try:
        info = json.loads(info_path.read_text(encoding="utf-8"))
        fetched = datetime.fromisoformat(info["fetched_at_utc"])
    except (OSError, ValueError, KeyError):
        fetched = None
    offline = os.environ.get(OFFLINE_ENV) == "1"
    if allow_refresh and not offline and (fetched is None or instant - fetched > MAX_AGE):
        try:
            info = refresh(instant, fetch=fetch)
        except Exception as error:  # noqa: BLE001 - network problems fall back to saved copies
            info = {**info, "refresh_error": f"{type(error).__name__}: {error}"}
    for path, label in ((cached, "saved daily copy"), (SNAPSHOT, "committed snapshot")):
        try:
            frame = _read(path)
            return frame, {**info, "copy": label, "rows": len(frame)}
        except (OSError, UniverseError, ValueError):
            continue
    raise UniverseError("No US stock directory is available (no saved copy or snapshot).")


# --------------------------------------------------------------------------- lookups

_FRAME: pd.DataFrame | None = None
_INFO: dict = {}
_INDEX: dict[str, dict] = {}


def directory(force: bool = False) -> tuple[pd.DataFrame, dict]:
    """Process-wide cached directory (reloaded when forced or after a day)."""
    global _FRAME, _INFO, _INDEX
    stale = _INFO.get("loaded_at") is None or datetime.now(timezone.utc) - _INFO["loaded_at"] > MAX_AGE
    if force or _FRAME is None or stale:
        frame, info = load()
        _FRAME, _INFO = frame, {**info, "loaded_at": datetime.now(timezone.utc)}
        _INDEX = {row["ticker"]: row for row in frame.to_dict("records")}
    return _FRAME, _INFO


def reset_cache() -> None:
    global _FRAME, _INFO, _INDEX
    _FRAME, _INFO, _INDEX = None, {}, {}


def lookup(ticker: str) -> dict | None:
    value = str(ticker).strip().upper()
    try:
        directory()
    except UniverseError:
        pass
    if value in _INDEX:
        return _INDEX[value]
    if value in DASHBOARD_STOCKS:
        return {"ticker": value, "symbol": value, "name": DASHBOARD_STOCKS[value], "exchange": "Nasdaq"}
    return None


def is_listed(ticker: str) -> bool:
    return lookup(ticker) is not None


def company_name(ticker: str) -> str:
    row = lookup(ticker)
    return row["name"] if row else str(ticker)


def display_symbol(ticker: str) -> str:
    row = lookup(ticker)
    return row["symbol"] if row else str(ticker)


def is_evaluated(ticker: str) -> bool:
    return str(ticker).upper() in RESEARCH_STOCKS


def stock_options(exchange: str | None = None) -> list[str]:
    """Internal tickers for the selector: evaluated stocks first, then A–Z."""
    frame, _ = directory()
    if exchange and exchange in EXCHANGES:
        frame = frame[frame["exchange"] == exchange]
    tickers = list(frame["ticker"])
    first = [t for t in RESEARCH_STOCKS if t in set(tickers)]
    return first + [t for t in tickers if t not in RESEARCH_STOCKS]


def option_label(ticker: str) -> str:
    row = lookup(ticker) or {"symbol": ticker, "name": ticker, "exchange": ""}
    badge = "⭐ Prediction available" if is_evaluated(ticker) else "Monitoring only"
    return f"{row['symbol']} — {row['name']} · {row['exchange']} · {badge}"


def main() -> int:
    info = refresh()
    print(json.dumps(info, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
