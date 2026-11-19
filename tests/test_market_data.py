"""Bursa Malaysia support: market rules, calendar corrections and faithful copies of frozen research code.

The research modules (validation, features, labels) stay byte-for-byte frozen.
The market-aware copies in ``src.market_data`` must give *identical* results
to them when given the same (US) calendar; only the calendar may differ.
"""

from datetime import date, datetime, timezone
import hashlib

import numpy as np
import pandas as pd
import pytest

from config.bursa_calendar import EXTRA_HOLIDAYS, EXTRA_SESSIONS
from config.datasets import PROJECT_ROOT
from src import features, labels, market_calendar, market_data, markets, validation


US_SESSIONS = market_calendar.expected_sessions


def synthetic_clean(count=120, ticker="AAPL", sessions=None, start=date(2023, 1, 3)):
    dates = (sessions or US_SESSIONS(start, date(2024, 12, 31)))[:count]
    rng = np.random.default_rng(7)
    closes = 100 * np.cumprod(1 + rng.normal(0, 0.015, len(dates)))
    return pd.DataFrame({"Date": pd.to_datetime(dates), "Ticker": ticker, "Open": closes * 0.998,
                         "High": closes * 1.01, "Low": closes * 0.99, "Close": closes,
                         "Volume": 1e6 + rng.integers(0, 1000, len(dates))})


def synthetic_raw(dates, ticker="AAPL"):
    clean = synthetic_clean(len(dates), ticker, sessions=list(dates))
    frame = clean.drop(columns=["Ticker"]).set_index("Date")
    frame.index.name = "Date"
    return pd.concat({ticker: frame}, axis=1).swaplevel(axis=1)


# --------------------------------------------------------------------------- symbols and markets

def test_internal_and_provider_symbols_round_trip():
    assert markets.provider_symbol("MY.1155") == "1155.KL"
    assert markets.internal_ticker("1155.KL") == "MY.1155"
    assert markets.provider_symbol("MY.5235SS") == "5235SS.KL"
    assert markets.provider_symbol("BRK-B") == "BRK-B" and markets.provider_symbol("aapl") == "AAPL"
    assert markets.market_for("MY.0166") is markets.MY and markets.market_for("AAPL") is markets.US
    assert markets.MY.money(9.93) == "RM9.93" and markets.US.money(-1234.5) == "-$1,234.50"


def test_bursa_calendar_applies_verified_corrections():
    sessions = set(markets.expected_sessions(markets.MY, date(2016, 1, 1), date(2026, 12, 31)))
    assert not sessions & set(EXTRA_HOLIDAYS)
    assert set(EXTRA_SESSIONS) <= sessions
    # Hari Raya Aidilfitri 2026 (20 and 23 March) and Christmas are closed; Malaysia trades on US holidays.
    assert date(2026, 3, 20) not in sessions and date(2026, 3, 23) not in sessions
    assert date(2026, 12, 25) not in sessions
    assert date(2026, 11, 26) in sessions          # US Thanksgiving: Bursa is open
    assert markets.next_session(markets.MY, date(2026, 12, 24)) == date(2026, 12, 28)


def test_bursa_sessions_complete_at_five_pm_malaysia_time():
    before_close = datetime(2026, 11, 19, 8, 59, tzinfo=timezone.utc)     # 4:59 pm MYT
    after_close = datetime(2026, 11, 19, 9, 0, tzinfo=timezone.utc)       # 5:00 pm MYT
    assert markets.latest_completed_session(markets.MY, before_close) == date(2026, 11, 18)
    assert markets.latest_completed_session(markets.MY, after_close) == date(2026, 11, 19)


def test_market_status_reports_bursa_lunch_break_and_hours():
    lunch = datetime(2026, 11, 19, 5, 0, tzinfo=timezone.utc)             # 1:00 pm MYT
    morning = datetime(2026, 11, 19, 2, 0, tzinfo=timezone.utc)           # 10:00 am MYT
    assert markets.market_status(markets.MY, lunch).startswith("Lunch break · reopens 2:30 pm")
    assert markets.market_status(markets.MY, morning) == "Open · closes 5:00 pm Kuala Lumpur time"


def test_us_calls_are_delegated_unchanged():
    assert markets.expected_sessions(markets.US, date(2026, 1, 1), date(2026, 1, 31)) == \
        market_calendar.expected_sessions(date(2026, 1, 1), date(2026, 1, 31))


# --------------------------------------------------------------------------- faithful copies

def test_validation_copy_matches_frozen_research_function():
    sessions = US_SESSIONS(date(2024, 6, 3), date(2024, 7, 31))
    raw = synthetic_raw(sessions[:-3] + [date(2024, 7, 4)])     # a holiday row and missing sessions
    raw.iloc[5, raw.columns.get_loc(("High", "AAPL"))] = 1.0     # an inconsistent OHLC row
    start, end, completed = date(2024, 6, 3), date(2024, 7, 31), date(2024, 7, 31)
    frozen = validation.clean_history(raw, "AAPL", start, end, latest_completed=completed)
    copy = market_data.clean_history_with_calendar(
        raw, "AAPL", start, end, completed, sessions=US_SESSIONS,
        completed_fn=market_calendar.latest_completed_session)
    pd.testing.assert_frame_equal(copy.clean, frozen.clean)
    pd.testing.assert_frame_equal(copy.quarantine, frozen.quarantine)
    assert copy.report == frozen.report
    assert frozen.report["unexpected_dates"] and frozen.report["missing_expected_sessions"]


def test_feature_copy_matches_frozen_research_function():
    clean = synthetic_clean(150).drop(index=[70])                # a missing session restarts indicators
    clean.loc[90, "Close"] = -1.0                                 # an invalid row
    frozen = features.compute_features(clean)
    copy = market_data.compute_features_with_calendar(clean, sessions=US_SESSIONS)
    pd.testing.assert_frame_equal(copy, frozen)
    assert market_data.compute_features(clean, "AAPL").equals(frozen)


def test_label_copy_matches_frozen_research_function():
    clean = synthetic_clean(90).drop(index=[40])
    frozen = labels.generate_labels(clean)
    copy = market_data.generate_labels_with_calendar(clean, sessions=US_SESSIONS)
    pd.testing.assert_frame_equal(copy, frozen)


# --------------------------------------------------------------------------- Bursa behaviour

def test_bursa_dates_stay_on_the_malaysian_trading_day():
    sessions = markets.expected_sessions(markets.MY, date(2026, 3, 2), date(2026, 3, 31))
    raw = synthetic_raw(sessions, ticker="MY.1155")
    raw.index = pd.DatetimeIndex(raw.index).tz_localize("Asia/Kuala_Lumpur")   # Yahoo: midnight +08:00
    result = market_data.clean_history(raw, "MY.1155", sessions[0], sessions[-1], latest_completed=sessions[-1])
    assert result.report["status"] == "usable"
    assert list(result.clean["Date"].dt.date) == sessions          # not shifted to the previous (New York) day
    assert result.report["calendar"] == "XKLS"


def test_bursa_features_continue_across_malaysian_holidays():
    sessions = markets.expected_sessions(markets.MY, date(2025, 11, 3), date(2026, 6, 30))
    clean = synthetic_clean(len(sessions), "MY.1155", sessions=sessions)
    calculated = market_data.compute_features(clean)
    assert not calculated["GapBefore"].any()                       # Bursa holidays are not "missing sessions"
    assert bool(calculated["FeatureEligible"].iloc[-1])
    assert calculated["SegmentId"].max() == 1
    # The frozen US-calendar function would wrongly see gaps and non-session dates here.
    assert features.compute_features(clean)["GapBefore"].any()


def test_frozen_research_modules_are_unchanged():
    """The Stage 3 manifest fingerprints these files; Bursa support must not edit them."""
    from src.prepare_research import VERSIONED_MODULES
    from config.features import RESEARCH_SNAPSHOT_ID  # noqa: F401 - imported to prove config still loads
    expected = {
        name: hashlib.sha256((PROJECT_ROOT / name).read_bytes()).hexdigest() for name in VERSIONED_MODULES
    }
    from src.train_models import STAGE3_DIRECTORY          # the Stage 3 run the saved model was trained on
    manifest = STAGE3_DIRECTORY / "manifest.json"
    if not manifest.exists():
        pytest.skip("No local Stage 3 manifest (data/ is not in the repository).")
    import json
    recorded = json.loads(manifest.read_text(encoding="utf-8"))["source_code_sha256"]
    assert {name: recorded[name] for name in VERSIONED_MODULES} == expected
