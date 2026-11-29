"""Income-statement figures (annual and quarterly) from Yahoo Finance for the company charts.

Descriptive only; never an input to the forecasting models. Nothing is estimated: a line
Yahoo does not report stays missing, and the waterfall below only joins reported lines (its
connecting steps are differences between reported subtotals, so the chain always ends at the
reported net income). Cached on disk for 30 days; offline mode never uses the network.
"""

from __future__ import annotations

import json
import math
import os
import time
from pathlib import Path

from src import company_profile, markets

CACHE_DAYS = 30
CACHE_VERSION = 1
FAILURE_RETRY_SECONDS = 3600
MAX_ANNUAL, MAX_QUARTERLY = 5, 6

# our key -> Yahoo income statement row
ROWS = {
    "revenue": "Total Revenue", "cost": "Cost Of Revenue", "gross": "Gross Profit",
    "opex": "Operating Expense", "operating": "Operating Income", "pretax": "Pretax Income",
    "tax": "Tax Provision", "net": "Net Income Common Stockholders",
}
FALLBACK_NET = "Net Income"

_failures: dict[str, float] = {}


def _path(ticker: str) -> Path:
    base = company_profile._cache_path(ticker)
    return base.with_name(base.stem + ".financials.json")


def _read_cache(ticker: str) -> dict | None:
    path = _path(ticker)
    try:
        if time.time() - path.stat().st_mtime > CACHE_DAYS * 86400:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and data.get("_v") == CACHE_VERSION else None
    except (OSError, ValueError):
        return None


def _write_cache(ticker: str, data: dict) -> None:
    path = _path(ticker)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({**data, "_v": CACHE_VERSION}), encoding="utf-8")
    except OSError:
        pass


def _clean(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _periods(frame, limit: int) -> list[dict]:
    """Oldest-first list of {'date', revenue, cost, ...} from a Yahoo statement (columns = periods)."""
    if frame is None or getattr(frame, "empty", True):
        return []
    periods = []
    for column in sorted(frame.columns)[-limit:]:
        item = {"date": str(column)[:10]}
        for key, row in ROWS.items():
            series = frame[column]
            value = series.get(row) if row in series.index else None
            if key == "net" and _clean(value) is None and FALLBACK_NET in series.index:
                value = series.get(FALLBACK_NET)
            item[key] = _clean(value)
        if item["revenue"] is not None or item["net"] is not None:
            periods.append(item)
    return periods


def _fetch(ticker: str) -> dict:
    import yfinance as yf                      # lazy: the page works without it loaded

    stock = yf.Ticker(markets.provider_symbol(ticker))
    return {"annual": _periods(stock.income_stmt, MAX_ANNUAL),
            "quarterly": _periods(stock.quarterly_income_stmt, MAX_QUARTERLY)}


def financials(ticker: str) -> dict:
    """{'annual': [...], 'quarterly': [...]} or {} when unavailable. Never raises."""
    cached = _read_cache(ticker)
    if cached is not None:
        return {key: cached.get(key, []) for key in ("annual", "quarterly")}
    if os.environ.get(company_profile.OFFLINE_ENV) == "1":
        return {}
    if time.time() - _failures.get(ticker, 0.0) < FAILURE_RETRY_SECONDS:
        return {}
    try:
        data = _fetch(ticker)
    except Exception:                          # best-effort: any failure means "no financials"
        data = {}
    if data.get("annual") or data.get("quarterly"):
        _write_cache(ticker, data)
        return data
    _failures[ticker] = time.time()
    return {}


def net_margin_pct(period: dict) -> float | None:
    revenue, net = period.get("revenue"), period.get("net")
    if revenue is None or net is None or revenue <= 0:
        return None
    return net / revenue * 100.0


def waterfall_steps(period: dict) -> list[dict] | None:
    """Revenue -> ... -> net income as [{'label', 'kind': 'total'|'step', 'value'}], or None.

    Totals are reported subtotals; steps are differences between consecutive subtotals, so the
    chain reconciles exactly to the reported net income. Lines Yahoo does not report (for example
    gross profit for a bank) are simply left out.
    """
    revenue, net = period.get("revenue"), period.get("net")
    if revenue is None or net is None:
        return None
    cost, gross, opex = period.get("cost"), period.get("gross"), period.get("opex")
    operating, pretax = period.get("operating"), period.get("pretax")

    if gross is None and cost is not None:
        gross = revenue - cost
    steps: list[dict] = [{"label": "Revenue", "kind": "total", "value": revenue}]
    level = revenue

    def move(label: str, new_level: float) -> None:
        nonlocal level
        steps.append({"label": label, "kind": "step", "value": new_level - level})
        level = new_level

    def total(label: str, value: float) -> None:
        nonlocal level
        steps.append({"label": label, "kind": "total", "value": value})
        level = value

    if gross is not None:
        move("COGS", gross)
        total("Gross profit", gross)
    implied = operating is None and opex is not None
    if implied:
        operating = level - opex                       # subtotal implied by the reported lines
    if operating is not None:
        move("Operating expenses", operating)
        total("Operating income (implied)" if implied else "Operating income", operating)
    if pretax is not None:
        move("Non-op income / expenses", pretax)
        move("Taxes and other", net)
    else:
        move("Other items and taxes", net)
    total("Net income", net)
    return steps
