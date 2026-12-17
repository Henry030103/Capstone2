"""Past-price calculations: checked against cases worked out by hand (no network, no saved data)."""

from datetime import date

import numpy as np
import pandas as pd
import pytest

from src import whatif


def frame(closes, start="2020-01-01"):
    dates = pd.bdate_range(start, periods=len(closes))
    return pd.DataFrame({"Date": dates, "Close": closes})


def test_simple_gain_and_no_dip():
    result = whatif.simulate(frame([10, 11, 12, 15]), date(2020, 1, 1), 1000)
    assert result["final_value"] == pytest.approx(1500) and result["change_pct"] == pytest.approx(0.5)
    assert not result["ever_below"] and result["low_value"] == pytest.approx(1000)


def test_dip_and_recovery_are_measured_from_the_first_day_below():
    closes = [100, 90, 80, 85, 95, 100, 110]            # below 100 on days 2-5, back at 100 on day 6
    result = whatif.simulate(frame(closes), date(2020, 1, 1), 5000)
    assert result["low_value"] == pytest.approx(4000) and result["low_pct"] == pytest.approx(-0.2)
    assert result["low_date"] == pd.Timestamp("2020-01-03")
    assert result["ever_below"] and not result["longest_ongoing"]
    assert result["longest_days"] == (pd.Timestamp("2020-01-08") - pd.Timestamp("2020-01-02")).days


def test_still_below_at_the_end_is_flagged_as_ongoing():
    result = whatif.simulate(frame([100, 90, 85, 88]), date(2020, 1, 1), 1000)
    assert result["longest_ongoing"] and result["final_value"] < 1000


def test_buying_on_a_weekend_uses_the_next_trading_day():
    result = whatif.simulate(frame([10, 11, 12, 13, 14, 15, 16]), date(2020, 1, 4), 100)   # a Saturday
    assert result["start_date"] == pd.Timestamp("2020-01-06")
    assert result["start_price"] == 13


def test_unusable_inputs_are_refused():
    with pytest.raises(ValueError):
        whatif.simulate(frame([10, 11]), date(2020, 1, 1), 0)
    with pytest.raises(ValueError):
        whatif.simulate(frame([10, 11]), date(2030, 1, 1), 100)
    with pytest.raises(ValueError):
        whatif.simulate(frame([10, 11]), date(2020, 1, 1), float("nan"))


def test_pain_test_finds_the_worst_fall_and_recovery():
    rising = list(np.linspace(100, 200, 300))
    fall = list(np.linspace(200, 120, 100))              # -40% from the 200 peak
    back = list(np.linspace(120, 210, 200))
    result = whatif.pain_test(frame(rising + fall + back))
    assert result["worst_pct"] == pytest.approx(-0.4, abs=1e-6)
    assert result["invested_low"] == pytest.approx(600, abs=1e-3)
    assert result["peak_date"] < result["trough_date"]
    assert result["recovery_days"] is not None and result["recovery_days"] > 0


def test_pain_test_reports_no_recovery_yet_when_the_peak_was_never_regained():
    result = whatif.pain_test(frame(list(np.linspace(100, 200, 300)) + list(np.linspace(200, 150, 100))))
    assert result["recovery_days"] is None and result["worst_pct"] == pytest.approx(-0.25, abs=1e-6)


def test_pain_test_needs_about_a_year_of_prices():
    assert whatif.pain_test(frame(list(range(1, 200)))) is None


def test_pain_test_ignores_prices_older_than_five_years():
    old_crash = [100] * 50 + [10] * 50                    # a crash far outside the window
    recent = list(np.linspace(10, 20, 1400))
    result = whatif.pain_test(frame(old_crash + recent, start="2012-01-02"))
    assert result["worst_pct"] > -0.2


def test_text_helpers():
    assert whatif.duration_text(10) == "under a month"
    assert whatif.duration_text(335) == "11 months"
    assert whatif.duration_text(31) == "1 month"
    assert whatif.duration_text(1000) == "2.7 years"
    assert whatif.period_text(pd.Timestamp("2022-03-10"), pd.Timestamp("2022-10-20")) == "Mar to Oct 2022"
    assert whatif.period_text(pd.Timestamp("2021-11-10"), pd.Timestamp("2022-03-20")) == "Nov 2021 to Mar 2022"
    assert whatif.period_text(pd.Timestamp("2022-03-01"), pd.Timestamp("2022-03-20")) == "Mar 2022"


# --- what the screens say ---------------------------------------------------------

from src import dashboard_whatif, markets  # noqa: E402


def test_pain_card_text_uses_the_market_currency_and_is_escaped():
    result = whatif.pain_test(frame(list(np.linspace(100, 200, 300)) + list(np.linspace(200, 120, 100)) + list(np.linspace(120, 210, 200))))
    my = dashboard_whatif.pain_html(result, markets.MY)
    us = dashboard_whatif.pain_html(result, markets.US)
    assert "For every RM1,000 invested" in my and "RM600" in my and "-40%" in my
    assert "For every $1,000 invested" in us and "$600" in us
    assert "<script" not in my


def test_pain_card_says_not_yet_when_the_peak_was_never_regained():
    result = whatif.pain_test(frame(list(np.linspace(100, 200, 300)) + list(np.linspace(200, 150, 100))))
    assert "Not yet" in dashboard_whatif.pain_html(result, markets.US)


def test_whatif_metrics_cover_gain_dip_and_ongoing_loss():
    gain = whatif.simulate(frame([10, 11, 12]), date(2020, 1, 1), 1000)
    text = dashboard_whatif.metrics_html(gain, markets.US)
    assert "$1,200" in text and "+20% since you bought" in text and "No dip" in text and "None" in text
    loss = whatif.simulate(frame([100, 90, 80, 85]), date(2020, 1, 1), 5000)
    text = dashboard_whatif.metrics_html(loss, markets.MY)
    assert "RM4,250" in text and "-15% since you bought" in text and "Not yet" in text and "still below RM5,000" in text


def test_whatif_chart_has_the_start_line_and_marks_the_lowest_point():
    result = whatif.simulate(frame([100, 90, 80, 85, 120]), date(2020, 1, 1), 1000)
    figure = dashboard_whatif.whatif_figure(result, markets.US, "AAPL")
    texts = [t for trace in figure.data for t in (trace.text or [])]
    assert any(t.startswith("lowest:") for t in texts) and any(t.startswith("today:") for t in texts)
