"""Risk outlook: estimator, labels, evaluation alignment and evidence (no network)."""

from datetime import date
import json

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from config import risk_model
from config.datasets import PROJECT_ROOT
from src import risk
from src.market_calendar import expected_sessions


def prices(daily_moves, start=100.0):
    days = expected_sessions(date(2024, 1, 2), date(2026, 12, 31))[:len(daily_moves) + 1]
    close = start * np.cumprod(np.r_[1.0, 1 + np.asarray(daily_moves)])
    return pd.DataFrame({"Date": pd.to_datetime(days), "Ticker": "TSLA", "Close": close})


def alternating(size, count):
    return np.tile([size, -size], count // 2)


def test_expected_move_level_and_comparison():
    calm_year = alternating(0.01, 240)                 # ±1% a day for a year
    wild_month = alternating(0.05, 20)                 # then ±5% a day
    outlook = risk.risk_outlook(prices(np.r_[calm_year, wild_month]))
    assert outlook["level"] == "High"
    assert outlook["expected_daily_move_pct"] == pytest.approx(5.13, abs=0.1)
    assert outlook["compared_with_usual"] == "higher than usual"
    assert outlook["horizon_sessions"] == 20
    calm = risk.risk_outlook(prices(alternating(0.01, 260)))
    assert calm["level"] == "Low" and calm["compared_with_usual"] == "about usual"


def test_levels_use_frozen_cutoffs():
    assert risk_model.LEVEL_CUTOFFS == (1.75, 3.5)
    assert risk.level_for(1.0) == "Low" and risk.level_for(2.5) == "Medium" and risk.level_for(4.0) == "High"
    assert risk.comparison_for(0.5) == "lower than usual" and risk.comparison_for(None) is None


def test_short_or_invalid_history_is_unavailable():
    with pytest.raises(risk.RiskUnavailable, match="At least 21"):
        risk.risk_outlook(prices(alternating(0.01, 10)))
    bad = prices(alternating(0.01, 40))
    bad.loc[5, "Close"] = 0
    with pytest.raises(risk.RiskUnavailable, match="non-positive"):
        risk.risk_outlook(bad)
    short_usual = risk.risk_outlook(prices(alternating(0.02, 40)))
    assert short_usual["usual_daily_move_pct"] is None and short_usual["compared_with_usual"] is None


def test_rolling_future_window_uses_only_the_next_20_returns():
    moves = np.r_[alternating(0.01, 40), alternating(0.05, 20), alternating(0.01, 40)]
    frame = risk.rolling_estimates(prices(moves))
    returns = prices(moves)["Close"].pct_change()
    position = 40                                          # the next 20 returns are exactly the wild ones
    assert frame.loc[position, "realised"] == pytest.approx(returns.iloc[41:61].std(ddof=1) * 100)
    assert frame.loc[position, "expected"] == pytest.approx(returns.iloc[21:41].std(ddof=1) * 100)
    assert np.isnan(frame["realised"].iloc[-1])            # no future data, no target


def test_evidence_matches_saved_report_and_rules():
    report = json.loads((PROJECT_ROOT / risk_model.EVIDENCE["report"]).read_text(encoding="utf-8"))
    main = report["results"]["holdout_50"]["test_2024_07_to_2025_12"]
    assert report["cutoffs"] == list(risk_model.LEVEL_CUTOFFS)
    assert main["correlation_log"] == risk_model.EVIDENCE["correlation"]
    assert main["level_accuracy"] == risk_model.EVIDENCE["level_accuracy"]
    assert report["reliability_main_test"] == "Good" == risk_model.reliability_for(False)
    five = report["results"]["evaluated_5"]["test_2024_07_to_2025_12"]
    assert five["level_accuracy"] == risk_model.EVIDENCE["evaluated_five_level_accuracy"]
    assert risk_model.reliability_for(True) == "Moderate"
    assert report["protected_files"]["unchanged"] is True


def test_risk_panel_renders_level_move_and_reliability():
    app = AppTest.from_string("""
import numpy as np, pandas as pd
from datetime import date
from src.market_calendar import expected_sessions
from src.dashboard_risk import render_risk_outlook
days = expected_sessions(date(2024, 1, 2), date(2026, 12, 31))[:281]
close = 100 * np.cumprod(np.r_[1.0, 1 + np.tile([0.04, -0.04], 140)])
render_risk_outlook(pd.DataFrame({"Date": pd.to_datetime(days), "Ticker": "TSLA", "Close": close}), "TSLA")
""", default_timeout=30).run()
    assert not app.exception
    text = " ".join(e.value for e in list(app.markdown) + list(app.caption))
    assert 'md-value">High<' in text and 'md-value">4.1%<' in text and 'md-value">Good<' in text
    assert "Correct 67 of 100 times" not in text and "±" not in text
    assert [s.value for s in app.subheader] == ["Risk Outlook — Next 20 Trading Days"]
    assert "does not predict direction" in app.subheader[0].proto.help
