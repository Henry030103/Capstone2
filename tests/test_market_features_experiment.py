"""Checks for the market-wide inputs experiment (no look-ahead, decision rule, resampling)."""

import numpy as np
import pandas as pd

from src import market_features_experiment as m


def _closes(n=12):
    dates = pd.bdate_range("2026-01-05", periods=n)
    return pd.DataFrame({"Date": dates, "sp500": np.linspace(100, 111, n),
                         "vix": np.linspace(20, 15, n), "yield10": np.linspace(4.0, 4.5, n)})


def test_market_inputs_use_only_the_current_and_earlier_closes():
    closes = _closes()
    base = m.market_inputs(closes)
    changed = closes.copy()
    changed.loc[changed.index[-1], ["sp500", "vix", "yield10"]] = [500, 90, 9]     # alter only the last day
    other = m.market_inputs(changed)
    pd.testing.assert_frame_equal(base.iloc[:-1], other.iloc[:-1])                  # earlier rows unaffected


def test_market_inputs_match_their_definitions():
    out = m.market_inputs(_closes()).set_index("Date")
    closes = _closes().set_index("Date")
    day = closes.index[6]
    assert np.isclose(out.loc[day, "mkt_return_1d"], closes["sp500"].iloc[6] / closes["sp500"].iloc[5] - 1)
    assert np.isclose(out.loc[day, "mkt_return_5d"], closes["sp500"].iloc[6] / closes["sp500"].iloc[1] - 1)
    assert np.isclose(out.loc[day, "yield_change_1d"], closes["yield10"].iloc[6] - closes["yield10"].iloc[5])
    assert np.isclose(out.loc[day, "vix_level"], closes["vix"].iloc[6])


def test_relative_return_is_stock_minus_market():
    rows = pd.DataFrame({"Date": [pd.Timestamp("2026-01-12")], "return_1d": [0.03], "Ticker": ["X"]})
    out = m.add_market(rows, m.market_inputs(_closes()))
    assert np.isclose(out.loc[0, "rel_return_1d"], 0.03 - out.loc[0, "mkt_return_1d"])


def test_decision_requires_both_the_gain_and_an_interval_above_zero():
    def result(gain, low):
        return {"difference_vs_control": {"D_market": {"difference": gain, "ci95_low": low, "ci95_high": gain + 0.02}}}
    assert m.decision(result(0.015, 0.002))["improvement"] is True
    assert m.decision(result(0.015, -0.002))["improvement"] is False      # gain not reliable
    assert m.decision(result(0.005, 0.001))["improvement"] is False       # reliable but too small
    assert m.decision(result(-0.017, -0.036))["improvement"] is False


def test_date_bootstrap_difference_and_interval_are_consistent():
    dates = np.repeat(pd.bdate_range("2026-01-05", periods=40).date, 5)
    test = pd.DataFrame({"InputDate": dates})
    control = np.zeros(len(test), dtype=int)
    better = np.ones(len(test), dtype=int)
    result = m.date_bootstrap(test, control, better)
    assert result["dates"] == 40 and np.isclose(result["difference"], 1.0)
    assert result["ci95_low"] <= result["difference"] <= result["ci95_high"]


def test_control_and_market_models_share_the_same_pipeline_settings():
    control = m.make_pipeline(m.BASE).named_steps["classifier"]
    market = m.make_pipeline(m.BASE + m.MARKET).named_steps["classifier"]
    assert control.get_params() == market.get_params()
    assert control.C == 0.01 and control.class_weight == "balanced"
