"""Bounded, sequential Yahoo Finance daily downloads; never synthetic fallback data.

API reference checked: https://ranaroussi.github.io/yfinance/reference/api/yfinance.download.html
The end date is exclusive. ``auto_adjust`` adjusts OHLC, not our Volume values.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
import time

import pandas as pd
import yfinance as yf

from config.datasets import (
    PROJECT_ROOT, INTERVAL, DOWNLOAD_ATTEMPTS, DOWNLOAD_TIMEOUT_SECONDS,
)


class DownloadError(RuntimeError):
    """All bounded provider attempts failed or returned no observations."""


DOWNLOAD_SETTINGS = {
    "interval": INTERVAL,
    "auto_adjust": True,
    "back_adjust": False,
    "repair": False,
    "actions": False,
    "keepna": True,
    "rounding": False,
    "prepost": False,
    "ignore_tz": False,
    "threads": False,
    "progress": False,
    "multi_level_index": True,
    "timeout": DOWNLOAD_TIMEOUT_SECONDS,
}


def download_history(
    ticker: str,
    start: date,
    end: date,
    *,
    attempts: int = DOWNLOAD_ATTEMPTS,
    sleep=time.sleep,
) -> pd.DataFrame:
    """Return the provider frame unchanged, using at most three timed attempts.

    yfinance can make several HTTP calls per attempt. Its timeout bounds each
    HTTP response, rather than imposing a single total wall-clock deadline.
    Backoff is one then two seconds for the configured three attempts. Its
    internal timezone/cookie cache is local tooling, not application storage.
    """
    if attempts < 1 or attempts > DOWNLOAD_ATTEMPTS:
        raise ValueError(f"attempts must be between 1 and {DOWNLOAD_ATTEMPTS}")
    if start >= end:
        raise ValueError("The inclusive start must precede the exclusive end.")
    cache = Path(PROJECT_ROOT) / ".logs" / "yfinance"
    cache.mkdir(parents=True, exist_ok=True)
    yf.set_tz_cache_location(str(cache))
    errors = []
    for attempt in range(attempts):
        try:
            frame = yf.download(
                ticker, start=start.isoformat(), end=end.isoformat(),
                **DOWNLOAD_SETTINGS,
            )
            if not isinstance(frame, pd.DataFrame) or frame.empty:
                raise DownloadError("Yahoo Finance returned an empty response.")
            return frame
        except Exception as exc:
            errors.append(f"Attempt {attempt + 1}: {type(exc).__name__}: {exc}")
            if attempt + 1 < attempts:
                sleep(min(2 ** attempt, 4))
    raise DownloadError(f"{ticker} download failed after {attempts} attempts. " + " | ".join(errors))
