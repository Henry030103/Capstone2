"""Synthetic-only tests of the header period tiles and the price-header markup."""

import pandas as pd
import pytest

from src.dashboard_periods import format_pct, period_changes
from src.dashboard_theme import hero_html, tiles_html


def history(start, count, step=1.0, first=100.0):
    dates = pd.bdate_range(start, periods=count)
    return pd.DataFrame({"Date": dates, "Ticker": "AAPL",
                         "Close": [first + step * i for i in range(count)],
                         "Volume": [1000] * count})


def tiles(frame, one_day=1.5):
    return {t["label"]: t["pct"] for t in period_changes(frame, one_day)}


def test_tile_order_and_labels():
    result = period_changes(history("2020-01-01", 2000), 1.0)
    assert [t["label"] for t in result] == ["1 day", "5 days", "1 month", "3 months", "6 months",
                                           "Year to date", "1 year", "5 years", "All time"]


def test_five_days_uses_the_close_five_sessions_back():
    frame = history("2026-01-05", 10)           # closes 100..109
    assert tiles(frame)["5 days"] == pytest.approx((109 / 104 - 1) * 100)


def test_all_time_uses_first_saved_close():
    frame = history("2026-01-05", 10)
    assert tiles(frame)["All time"] == pytest.approx(9.0)


def test_period_is_withheld_when_history_is_too_short():
    result = tiles(history("2026-01-05", 10))
    assert result["1 month"] is None and result["1 year"] is None and result["5 years"] is None


def test_one_day_comes_from_the_verified_session_change():
    assert tiles(history("2026-01-05", 10), one_day=None)["1 day"] is None
    assert tiles(history("2026-01-05", 10), one_day=-2.5)["1 day"] == -2.5


def test_year_to_date_starts_from_last_close_of_previous_year():
    frame = history("2025-12-01", 60)
    last = frame["Date"].iloc[-1]
    base = frame.loc[frame["Date"] <= pd.Timestamp(year=last.year - 1, month=12, day=31), "Close"].iloc[-1]
    assert tiles(frame)["Year to date"] == pytest.approx((frame["Close"].iloc[-1] / base - 1) * 100)


def test_gap_in_saved_data_withholds_five_day_tile():
    frame = history("2026-01-05", 10)
    frame.loc[frame.index[-5]:, "Date"] += pd.Timedelta(days=30)
    assert tiles(frame)["5 days"] is None


def test_input_frame_is_not_modified():
    frame = history("2026-01-05", 10)
    before = frame.copy(deep=True)
    period_changes(frame, 1.0)
    pd.testing.assert_frame_equal(frame, before)


def test_format_pct():
    assert format_pct(None) == "n/a"
    assert format_pct(4.8567) == "+4.86%"
    assert format_pct(-31.571) == "-31.57%"
    assert format_pct(6280.0) == "+6.28K%"


def test_hero_markup_escapes_every_dynamic_value():
    html = hero_html("<b>1</b>", "U<S>D", "<i>+1</i>", "+1%", "up", "<script>x</script>") + tiles_html(
        [("<l>", "<v>", "up")], [("<k>", "<f>")])
    for raw in ("<script>", "<i>", "<l>", "<v>", "<f>", "<k>", "<b>1</b>", "U<S>D"):
        assert raw not in html
    for escaped in ("&lt;script&gt;", "&lt;l&gt;", "&lt;f&gt;", "&lt;b&gt;1", "U&lt;S&gt;D"):
        assert escaped in html


def test_hero_shows_change_unavailable_without_a_verified_change():
    html = hero_html("10.00", "USD", None, None, "flat", "At close")
    assert "Change unavailable" in html
