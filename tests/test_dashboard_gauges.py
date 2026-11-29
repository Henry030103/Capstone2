"""Synthetic-only tests of the gauges and the technical summary tally."""

import base64

import pandas as pd
import pytest

from src import dashboard_gauges as g

CUTOFFS = (1.75, 3.5)


def features(**overrides):
    row = {"Date": "2026-01-05", "Close": 110.0, "SMA5": 108.0, "SMA20": 100.0, "rsi14": 55.0,
           "macd": 0.5, "momentum_5d": 0.02}
    row.update(overrides)
    return pd.DataFrame([row])


def test_risk_position_is_monotonic_and_stays_inside_each_zone():
    points = [g.risk_position(m, CUTOFFS) for m in (0, 0.5, 1.74, 1.75, 2.5, 3.49, 3.5, 5, 7, 20)]
    assert points == sorted(points)
    assert g.risk_position(1.0, CUTOFFS) < 1 / 3 <= g.risk_position(1.75, CUTOFFS)
    assert 1 / 3 <= g.risk_position(2.5, CUTOFFS) < 2 / 3 <= g.risk_position(3.5, CUTOFFS)
    assert g.risk_position(20, CUTOFFS) == pytest.approx(1.0)
    assert g.risk_position(-1, CUTOFFS) == 0.0


def test_direction_needle_never_scales_with_confidence():
    assert g.direction_gauge("Bullish") == g.direction_gauge("Bullish")
    bullish, bearish = g.direction_gauge("Bullish"), g.direction_gauge("Bearish")
    assert bullish != bearish
    assert "not confidence" in bullish and "not confidence" in bearish


def test_gauge_svg_has_one_arc_per_zone():
    assert g.gauge_svg(0.5, g.FIVE_ZONES, "Described").count("<path") == 5
    assert g.gauge_svg(0.5, g.RISK_ZONES, "Described").count("<path") == 3


def test_gauge_html_is_an_image_with_a_text_alternative_and_no_inline_svg():
    html = g.gauge_html(0.5, g.FIVE_ZONES, "Described")
    assert 'alt="Described"' in html and "<img " in html and "<svg" not in html
    encoded = html.split("base64,")[1].split('"')[0]
    assert "<svg" in base64.b64decode(encoded).decode("utf-8")


def test_gauge_escapes_every_dynamic_string():
    html = g.gauge_html(0.5, (("<z>", "red"),), '"><script>', label="<b>x</b>", sublabel="<i>y</i>")
    assert "<script>" not in html and "<b>x</b>" not in html and "<i>y</i>" not in html
    svg = g.gauge_svg(0.5, (("<z>", "red"),), '"><script>')
    assert "<script>" not in svg and "&lt;script&gt;" in svg


def test_position_is_clamped():
    assert "nan" not in g.gauge_svg(5, g.RISK_ZONES, "d").lower() and "nan" not in g.gauge_svg(-5, g.RISK_ZONES, "d").lower()


def test_all_bullish_readings_give_strongly_bullish():
    summary = g.technical_summary(features(rsi14=25.0))
    assert summary["label"] == "Strongly bullish" and summary["score"] == 1.0
    assert summary["counts"] == {"Bullish": 5, "Bearish": 0, "Neutral": 0}


def test_all_bearish_readings_give_strongly_bearish():
    summary = g.technical_summary(features(Close=90.0, SMA5=92.0, SMA20=100.0, rsi14=80.0, macd=-1.0,
                                            momentum_5d=-0.03))
    assert summary["label"] == "Strongly bearish" and summary["score"] == -1.0


def test_mixed_readings_give_neutral_and_counts():
    summary = g.technical_summary(features(Close=90.0, rsi14=50.0))   # one bearish, rsi neutral, three bullish
    assert summary["counts"]["Neutral"] == 1 and summary["counts"]["Bearish"] == 1
    assert summary["label"] == "Bullish"


def test_missing_indicator_values_are_skipped_not_zeroed():
    summary = g.technical_summary(features(rsi14=None, macd=None))
    assert len(summary["readings"]) == 3
    assert g.technical_summary(features(Close=None, SMA5=None, SMA20=None, rsi14=None, macd=None,
                                         momentum_5d=None)) is None
    assert g.technical_summary(pd.DataFrame()) is None


def test_summary_uses_the_latest_session_only():
    older = features(Date="2026-01-02", Close=90.0, SMA5=92.0, rsi14=80.0, macd=-1.0, momentum_5d=-0.03)
    frame = pd.concat([features(), older], ignore_index=True)       # newest row first on purpose
    assert g.technical_summary(frame)["as_of"] == "2026-01-05"
    assert g.technical_summary(frame)["label"] == "Strongly bullish"      # 4 bullish, 1 neutral = 0.8


def test_input_is_not_modified():
    frame = features()
    before = frame.copy(deep=True)
    g.technical_summary(frame)
    pd.testing.assert_frame_equal(frame, before)


def test_labels_never_use_buy_or_sell_words():
    html = g.technical_gauge(g.technical_summary(features())).lower()
    assert "buy" not in html and "sell" not in html
