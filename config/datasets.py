"""Stage 2 collection policy. Dates refer to exchange trading dates."""

from datetime import date
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = PROJECT_ROOT / "data"
RESEARCH_START = date(2016, 1, 1)
# yfinance's end is exclusive: this includes December 31, 2025.
RESEARCH_END_EXCLUSIVE = date(2026, 1, 1)
INTERVAL = "1d"
CALENDAR_NAME = "NASDAQ"
EXCHANGE_TIMEZONE = "America/New_York"
REFRESH_COOLDOWN_SECONDS = 300
DOWNLOAD_TIMEOUT_SECONDS = 30
DOWNLOAD_ATTEMPTS = 3
DATASET_SCHEMA_VERSION = 1
