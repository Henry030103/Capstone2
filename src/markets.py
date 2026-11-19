"""Markets the dashboard supports: calendars, time zones, currencies and symbols.

The research modules (``market_calendar``, ``validation`` and ``features``)
are frozen: their SHA-256 fingerprints are recorded in the Stage 3 research
manifest, so they stay byte-for-byte unchanged and US-only. This module adds
Bursa Malaysia beside them without touching that code:

* US calls are delegated to ``market_calendar`` unchanged;
* Bursa Malaysia uses the ``XKLS`` exchange calendar (holidays included).

Internal tickers
    US stocks keep their Yahoo symbol (``AAPL``, ``BRK-B``). Bursa stocks use
    ``MY.<code>`` (``MY.1155`` for Maybank) because the frozen storage rules
    require tickers to start with a letter. Yahoo's symbol (``1155.KL``) is
    used only when contacting the provider (see ``provider_symbol``). US
    internal tickers never contain ".", so the prefix is unambiguous.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

import pandas as pd
import pandas_market_calendars as mcal

from config.bursa_calendar import EXTRA_HOLIDAYS, EXTRA_SESSIONS
from src import market_calendar
from src.market_calendar import MarketCalendarError


@dataclass(frozen=True)
class Market:
    code: str
    label: str
    exchange_label: str
    currency: str
    currency_symbol: str
    timezone: str
    city: str
    calendar_name: str
    lunch_break: tuple[time, time] | None = None   # local times; no trading in between

    def money(self, value: float, decimals: int = 2) -> str:
        """'$1,234.50' or 'RM9.93' (sign-aware)."""
        sign = "-" if value < 0 else ""
        return f"{sign}{self.currency_symbol}{abs(value):,.{decimals}f}"


US = Market("US", "United States", "US exchanges", "USD", "$", "America/New_York", "New York",
            market_calendar.CALENDAR_NAME)
MY = Market("MY", "Malaysia", "Bursa Malaysia", "MYR", "RM", "Asia/Kuala_Lumpur", "Kuala Lumpur",
            "XKLS", lunch_break=(time(12, 30), time(14, 30)))
MARKETS = {US.code: US, MY.code: MY}

BURSA_PREFIX = "MY."
BURSA_SUFFIX = ".KL"


# --------------------------------------------------------------------------- symbols

def market_for(ticker: str) -> Market:
    return MY if str(ticker).strip().upper().startswith(BURSA_PREFIX) else US


def is_bursa(ticker: str) -> bool:
    return market_for(ticker) is MY


def provider_symbol(ticker: str) -> str:
    """Symbol sent to Yahoo Finance: 'MY.1155' -> '1155.KL'; US tickers unchanged."""
    value = str(ticker).strip().upper()
    if value.startswith(BURSA_PREFIX):
        return value[len(BURSA_PREFIX):] + BURSA_SUFFIX
    return value


def internal_ticker(yahoo_symbol: str) -> str:
    """'1155.KL' -> 'MY.1155'; other symbols unchanged."""
    value = str(yahoo_symbol).strip().upper()
    if value.endswith(BURSA_SUFFIX):
        return BURSA_PREFIX + value[: -len(BURSA_SUFFIX)]
    return value


def bursa_code(ticker: str) -> str:
    """'MY.1155' -> '1155'."""
    return str(ticker).strip().upper()[len(BURSA_PREFIX):]


# --------------------------------------------------------------------------- calendars

def _apply_bursa_corrections(schedule: pd.DataFrame, start: date, end: date) -> pd.DataFrame:
    """Remove verified extra holidays and add verified missing sessions (config/bursa_calendar.py)."""
    labels = [pd.Timestamp(label).date() for label in schedule.index]
    schedule = schedule.loc[[day not in EXTRA_HOLIDAYS for day in labels]]
    zone = ZoneInfo(MY.timezone)
    additions = []
    for day in EXTRA_SESSIONS:
        if start <= day <= end and pd.Timestamp(day) not in schedule.index:
            additions.append(pd.DataFrame(
                {"market_open": [pd.Timestamp(datetime.combine(day, time(9, 0), zone)).tz_convert("UTC")],
                 "market_close": [pd.Timestamp(datetime.combine(day, time(17, 0), zone)).tz_convert("UTC")]},
                index=[pd.Timestamp(day)]))
    if additions:
        schedule = pd.concat([schedule, *additions]).sort_index()
    return schedule


@lru_cache(maxsize=64)
def _cached_schedule(calendar_name: str, start: date, end: date) -> pd.DataFrame:
    """Same checks as the frozen US calendar module, for any other exchange."""
    try:
        schedule = mcal.get_calendar(calendar_name).schedule(
            start_date=start.isoformat(), end_date=end.isoformat(), tz="UTC")
        if calendar_name == MY.calendar_name:
            schedule = _apply_bursa_corrections(schedule, start, end)
        if "market_close" not in schedule.columns:
            raise ValueError("The calendar did not supply market_close timestamps.")
        if not schedule.empty:
            closes = pd.DatetimeIndex(schedule["market_close"])
            if closes.tz is None or closes.isna().any():
                raise ValueError("Closing timestamps are missing or have no timezone.")
            if schedule.index.has_duplicates or not schedule.index.is_monotonic_increasing:
                raise ValueError("The calendar returned duplicate or unordered sessions.")
        return schedule
    except Exception as exc:
        raise MarketCalendarError(f"The {calendar_name} calendar could not be checked: {exc}") from exc


def session_schedule(market: Market, start: date, end: date) -> pd.DataFrame:
    if market is US:
        return market_calendar.session_schedule(start, end)
    if not isinstance(start, date) or not isinstance(end, date):
        raise MarketCalendarError("Calendar bounds must be dates.")
    if start > end:
        raise MarketCalendarError("Calendar start date is after its end date.")
    return _cached_schedule(market.calendar_name, start, end).copy()


def expected_sessions(market: Market, start: date, end: date) -> list[date]:
    if market is US:
        return market_calendar.expected_sessions(start, end)
    return [pd.Timestamp(label).date() for label in session_schedule(market, start, end).index]


def latest_completed_session(market: Market, now: datetime | None = None) -> date:
    if market is US:
        return market_calendar.latest_completed_session() if now is None else market_calendar.latest_completed_session(now)
    instant = datetime.now(timezone.utc) if now is None else now
    if not isinstance(instant, datetime) or instant.tzinfo is None or instant.utcoffset() is None:
        raise MarketCalendarError("The collection timestamp must include a timezone.")
    try:
        local_day = instant.astimezone(ZoneInfo(market.timezone)).date()
        schedule = session_schedule(market, local_day - timedelta(days=30), local_day)
        completed = schedule.loc[schedule["market_close"] <= pd.Timestamp(instant)]
        if completed.empty:
            raise MarketCalendarError("No completed session was found in the recent exchange schedule.")
        return pd.Timestamp(completed.index[-1]).date()
    except MarketCalendarError:
        raise
    except Exception as exc:
        raise MarketCalendarError(f"The latest completed session could not be determined: {exc}") from exc


def next_session(market: Market, day: date) -> date | None:
    sessions = expected_sessions(market, day + timedelta(days=1), day + timedelta(days=30))
    return sessions[0] if sessions else None


def lunch_break_utc(market: Market, day: date) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    """The day's lunch break as UTC instants (Bursa: 12:30–14:30 Malaysia time)."""
    if market.lunch_break is None:
        return None
    zone = ZoneInfo(market.timezone)
    start, end = (pd.Timestamp(datetime.combine(day, moment, zone)).tz_convert("UTC") for moment in market.lunch_break)
    return start, end


def clock(stamp: pd.Timestamp) -> str:
    """'4:00 pm' (portable: Windows strftime has no %-I)."""
    return f"{stamp:%I:%M %p}".lstrip("0").replace("AM", "am").replace("PM", "pm")


def market_status(market: Market, now: datetime | None = None) -> str:
    """'Open · closes 5:00 pm Kuala Lumpur time' style status, lunch break included."""
    instant = pd.Timestamp(now or datetime.now(timezone.utc))
    try:
        zone = ZoneInfo(market.timezone)
        local = instant.tz_convert(zone)
        schedule = session_schedule(market, local.date(), local.date())
        if not schedule.empty:
            opens = pd.Timestamp(schedule.iloc[0]["market_open"]).tz_convert(zone)
            closes = pd.Timestamp(schedule.iloc[0]["market_close"]).tz_convert(zone)
            pause = lunch_break_utc(market, local.date())
            if pause and pause[0] <= instant < pause[1]:
                return f"Lunch break · reopens {clock(pause[1].tz_convert(zone))} {market.city} time"
            if opens <= instant < closes:
                return f"Open · closes {clock(closes)} {market.city} time"
            if instant < opens:
                return f"Closed · opens {clock(opens)} {market.city} time"
        upcoming = expected_sessions(market, local.date() + timedelta(days=1), local.date() + timedelta(days=10))
        return f"Closed · next session {upcoming[0]:%a %d %b}" if upcoming else "Closed"
    except Exception:  # noqa: BLE001 - status text is informational only
        return "Market status unavailable"
