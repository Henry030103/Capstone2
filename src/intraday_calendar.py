"""Regular Nasdaq session context; no weekday-only or local-time fallback."""

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd

from config.intraday import EXCHANGE_TIMEZONE
from src.market_calendar import MarketCalendarError, session_schedule


def aware_utc(value: datetime | pd.Timestamp | None = None) -> pd.Timestamp:
    instant = pd.Timestamp(datetime.now(timezone.utc) if value is None else value)
    if pd.isna(instant) or instant.tzinfo is None:
        raise ValueError("Intraday timestamps must include a timezone.")
    return instant.tz_convert("UTC")


def session_context(now: datetime | pd.Timestamp | None = None) -> dict:
    """Report current regular session or most recent completed regular session.

    Open is inclusive and close is exclusive; weekends, holidays, DST and early
    closes come from the same Nasdaq schedule used by completed daily inputs.
    """
    instant = aware_utc(now)
    local_day = instant.tz_convert(ZoneInfo(EXCHANGE_TIMEZONE)).date()
    schedule = session_schedule(local_day - timedelta(days=35), local_day + timedelta(days=35))
    if schedule.empty:
        raise MarketCalendarError("No regular exchange sessions were available.")
    active = schedule.loc[(schedule["market_open"] <= instant) & (schedule["market_close"] > instant)]
    completed = schedule.loc[schedule["market_close"] <= instant]
    upcoming = schedule.loc[schedule["market_open"] > instant]
    if completed.empty or upcoming.empty:
        raise MarketCalendarError("The exchange calendar could not establish recent and next sessions.")
    current = active.iloc[-1] if not active.empty else completed.iloc[-1]
    label = active.index[-1] if not active.empty else completed.index[-1]
    return {
        "is_open": not active.empty,
        "status": "open" if not active.empty else "closed",
        "session_date": pd.Timestamp(label).date().isoformat(),
        "market_open_utc": pd.Timestamp(current["market_open"]).tz_convert("UTC").isoformat(),
        "market_close_utc": pd.Timestamp(current["market_close"]).tz_convert("UTC").isoformat(),
        "next_open_utc": pd.Timestamp(upcoming.iloc[0]["market_open"]).tz_convert("UTC").isoformat(),
        "latest_completed_session": pd.Timestamp(completed.index[-1]).date().isoformat(),
        "exchange_timezone": EXCHANGE_TIMEZONE,
        "regular_session_scope": "regular only",
    }
