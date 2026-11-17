"""Nasdaq daily sessions, with exchange holidays and actual closing times.

The schedule comes from pandas_market_calendars' NASDAQ calendar. Schedule
labels are trading dates; closing timestamps are timezone-aware UTC instants.
No weekday-only fallback is used when the calendar cannot be checked.
"""

from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
from zoneinfo import ZoneInfo

import pandas as pd
import pandas_market_calendars as mcal


MARKET_TIMEZONE = "America/New_York"
CALENDAR_NAME = "NASDAQ"


class MarketCalendarError(RuntimeError):
    """The exchange schedule could not safely determine valid sessions."""


@lru_cache(maxsize=64)
def _cached_schedule(start: date, end: date) -> pd.DataFrame:
    try:
        calendar = mcal.get_calendar(CALENDAR_NAME)
        schedule = calendar.schedule(
            start_date=start.isoformat(), end_date=end.isoformat(), tz="UTC"
        )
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
        raise MarketCalendarError(
            f"The {CALENDAR_NAME} calendar could not be checked: {exc}"
        ) from exc


def session_schedule(start: date, end: date) -> pd.DataFrame:
    """Return a copy of the inclusive schedule, preserving special closes."""
    if not isinstance(start, date) or not isinstance(end, date):
        raise MarketCalendarError("Calendar bounds must be dates.")
    if start > end:
        raise MarketCalendarError("Calendar start date is after its end date.")
    return _cached_schedule(start, end).copy()


def expected_sessions(start: date, end: date) -> list[date]:
    """Return exchange trading dates, inclusive; weekends/holidays are absent."""
    return [pd.Timestamp(label).date() for label in session_schedule(start, end).index]


def latest_completed_session(now: datetime | None = None) -> date:
    """Find the last session whose scheduled close is at or before ``now``.

    ``now`` must be timezone-aware when supplied. Comparing actual UTC closing
    instants handles New York daylight saving and 13:00 early closes. Thirty
    calendar days provide ample recent history; an empty result fails closed.
    """
    instant = datetime.now(timezone.utc) if now is None else now
    if not isinstance(instant, datetime) or instant.tzinfo is None or instant.utcoffset() is None:
        raise MarketCalendarError("The collection timestamp must include a timezone.")
    try:
        local_day = instant.astimezone(ZoneInfo(MARKET_TIMEZONE)).date()
        schedule = session_schedule(local_day - timedelta(days=30), local_day)
        completed = schedule.loc[schedule["market_close"] <= pd.Timestamp(instant)]
        if completed.empty:
            raise MarketCalendarError("No completed session was found in the recent exchange schedule.")
        return pd.Timestamp(completed.index[-1]).date()
    except MarketCalendarError:
        raise
    except Exception as exc:
        raise MarketCalendarError(f"The latest completed session could not be determined: {exc}") from exc
