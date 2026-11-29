"""Synthetic-only tests of the key facts sentences and the card markup."""

import numpy as np
import pandas as pd
import pytest

from src import dashboard_facts as facts


def history(count=300, start="2025-01-02", step=0.2, first=100.0, volume=1_000_000):
    dates = pd.bdate_range(start, periods=count)
    return pd.DataFrame({"Date": dates, "Ticker": "AAPL",
                         "Close": [first + step * i for i in range(count)],
                         "Volume": [volume] * count})


def make(frame, **kw):
    return facts.key_facts(frame, "AAPL", "USD", **kw)


def test_full_history_gives_all_six_facts_in_order():
    result = make(history())
    assert len(result) == 6
    assert result[0].startswith("AAPL closed at 159.80 USD on ") and "up 0.13% from the previous session" in result[0]
    assert "52-week closing high" in result[1]
    assert result[2].startswith("Daily price moves averaged")
    assert result[3].startswith("Reported volume was 1.00M shares, 1.0 times")
    assert result[4].endswith("consecutive higher closes.") or "of the last 5 sessions" in result[4]
    assert "20-day average" in result[5] and "200-day average" in result[5]


def test_latest_close_at_the_high_is_described_as_at_the_high():
    assert any("at its 52-week closing high" in f for f in make(history()))


def test_falling_stock_reads_down_and_below_high():
    result = make(history(step=-0.1, first=200.0))
    assert "down" in result[0] and "from the previous session" in result[0]
    assert "below its 52-week closing high" in result[1]
    assert any("consecutive lower closes" in f for f in result)
    assert any("below its 20-day average" in f for f in result)


def test_money_formatter_is_used_for_prices():
    result = make(history(), money=lambda value: f"RM{value:,.2f}")
    assert "closed at RM159.80" in result[0]


def test_short_history_drops_facts_it_cannot_support():
    result = make(history(count=8))
    assert all("average" not in f and "52-week" not in f and "Reported volume" not in f for f in result)
    assert result and result[0].startswith("AAPL closed at")


def test_under_a_year_is_described_by_months_not_52_weeks():
    result = make(history(count=120))
    assert any("-month closing high" in f or "-month closing low" in f for f in result)
    assert not any("52-week" in f for f in result)


def test_unusable_history_gives_no_facts():
    assert make(pd.DataFrame()) == []
    assert make(history(count=1)) == []
    bad = history()
    bad.loc[bad.index[-1], "Close"] = -1.0
    assert make(bad) == []
    assert make(history().drop(columns=["Volume"])) == []


def test_a_missing_session_withholds_streak_and_volatility_facts():
    frame = history()
    frame.loc[frame.index[-3]:, "Date"] += pd.Timedelta(days=20)        # gap inside the last sessions
    result = make(frame)
    assert not any(f.startswith("Daily price moves") or "consecutive" in f or "last 5 sessions" in f for f in result)


def test_flat_stock_has_no_range_fact_and_no_division_by_zero():
    result = make(history(step=0.0))
    assert not any("closing high" in f for f in result)
    assert any("unchanged" in f for f in result)


def test_zero_average_volume_is_skipped():
    assert not any("Reported volume" in f for f in make(history(volume=0)))


def test_input_is_not_modified():
    frame = history()
    before = frame.copy(deep=True)
    make(frame)
    pd.testing.assert_frame_equal(frame, before)


def test_card_markup_marks_the_current_dot_and_escapes_text():
    html = facts.card_html("<b>fact</b>", 1, 3, "2026-01-05")
    assert html.count('<span class="md-dot') == 3 and html.count('md-dot on') == 1
    assert "<b>fact</b>" not in html and "&lt;b&gt;fact&lt;/b&gt;" in html
    assert 'aria-label="Fact 2 of 3"' in html and "not news, not advice" in html


@pytest.mark.parametrize("word", ["buy", "sell", "should", "recommend"])
def test_facts_never_use_advice_words(word):
    assert not any(word in f.lower() for f in make(history()) + make(history(step=-0.1, first=200.0)))


def test_compact_units():
    assert facts._compact(22_680_000) == "22.68M" and facts._compact(1_500_000_000) == "1.50B"
    assert facts._compact(2_500) == "2.50K" and facts._compact(12) == "12"
    assert np.isfinite(float(facts._compact(12).replace(",", "")))
