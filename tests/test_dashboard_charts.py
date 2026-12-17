"""Synthetic-only checks of themed, aligned daily price/volume figures."""

import numpy as np
import pandas as pd
import pytest

from src.dashboard_charts import market_figure, price_figure, volume_figure
from src.dashboard_theme import PALETTE


def synthetic_ohlcv():
    return pd.DataFrame({
        "Date": pd.to_datetime(["2026-01-02", "2026-01-05", "2026-01-06"]),
        "Ticker": ["AAPL"] * 3,
        "Open": [100.123456789, 102.123456789, 99.123456789],
        "High": [103.123456789, 103.123456789, 101.123456789],
        "Low": [99.123456789, 98.123456789, 98.123456789],
        "Close": [102.123456789, 99.123456789, 100.123456789],
        "Volume": [1_234_567, 2_345_678, 3_456_789],
    })


def test_line_and_volume_use_exact_same_filtered_observations():
    selected = synthetic_ohlcv().iloc[1:].copy()
    before = selected.copy(deep=True)
    figure = market_figure(selected, "AAPL")
    assert len(figure.data) == 2
    assert figure.data[0].type == "scatter" and figure.data[1].type == "bar"
    np.testing.assert_array_equal(figure.data[0].y, selected["Close"].to_numpy())
    np.testing.assert_array_equal(figure.data[1].y, selected["Volume"].to_numpy())
    np.testing.assert_array_equal(figure.data[0].x, figure.data[1].x)
    assert figure.layout.xaxis.matches == "x2"
    assert tuple(figure.layout.xaxis.range) == tuple(figure.layout.xaxis2.range)
    pd.testing.assert_frame_equal(selected, before)


def test_candles_preserve_adjusted_ohlc_and_have_explicit_hover_labels():
    frame = synthetic_ohlcv()
    figure = market_figure(frame, "AAPL", "Candlestick")
    candle = figure.data[0]
    assert candle.type == "candlestick"
    for field in ("open", "high", "low", "close"):
        np.testing.assert_array_equal(getattr(candle, field), frame[field.title()].to_numpy())
    assert "Adjusted OHLC (USD)" in figure.layout.yaxis.title.text
    assert "AAPL" in candle.hovertext[0]
    assert "2026-01-02" in candle.hovertext[0]
    assert "Adjusted open" in candle.hovertext[0]
    assert "Close vs open: +" in candle.hovertext[0]
    assert "below open" in candle.hovertext[1]
    assert candle.increasing.line.color == PALETTE["positive"]
    assert candle.decreasing.line.color == PALETTE["negative"]


def test_theme_units_and_axis_defaults_are_readable_and_not_misleading():
    figure = market_figure(synthetic_ohlcv(), "AAPL")
    assert figure.layout.paper_bgcolor == PALETTE["chart"]
    assert figure.layout.plot_bgcolor == PALETTE["chart"]
    assert figure.layout.font.color == PALETTE["text"]
    assert figure.layout.hoverlabel.bgcolor == PALETTE["panel"]
    assert figure.layout.showlegend is False
    assert figure.layout.yaxis.tickprefix == "$"
    assert figure.layout.yaxis.rangemode != "tozero"
    assert figure.layout.yaxis2.rangemode == "tozero"
    assert figure.layout.yaxis2.tickformat == ".3s"
    assert not figure.layout.xaxis.rangeslider.visible
    assert "AAPL" in figure.data[0].hovertemplate
    assert "USD" in figure.data[0].hovertemplate
    assert "shares" in figure.data[1].hovertemplate


def test_zoom_revision_is_stable_across_views_but_changes_with_stock_or_period():
    frame = synthetic_ohlcv()
    line = market_figure(frame, "AAPL")
    candle = market_figure(frame, "AAPL", "Candlestick")
    shorter = market_figure(frame.iloc[1:], "AAPL")
    another = market_figure(frame.assign(Ticker="MSFT"), "MSFT")
    assert line.layout.uirevision == candle.layout.uirevision
    assert line.layout.uirevision != shorter.layout.uirevision
    assert line.layout.uirevision != another.layout.uirevision


def test_single_session_view_keeps_a_visible_time_span():
    frame = synthetic_ohlcv().iloc[[-1]]
    figure = market_figure(frame, "AAPL", "Candlestick")
    assert figure.layout.xaxis.range[0] < frame.iloc[0]["Date"] < figure.layout.xaxis.range[1]


def test_zooming_out_stops_at_the_first_and_last_date_of_the_data():
    frame = synthetic_ohlcv()
    first, last = pd.Timestamp(frame["Date"].min()), pd.Timestamp(frame["Date"].max())
    for figure in (market_figure(frame, "AAPL"), market_figure(frame, "AAPL", "Candlestick"),
                   price_figure(frame, "AAPL"), volume_figure(frame, "AAPL")):
        for axis in (a for name, a in figure.layout.to_plotly_json().items() if name.startswith("xaxis")):
            assert pd.Timestamp(axis["minallowed"]) <= first and first - pd.Timestamp(axis["minallowed"]) <= pd.Timedelta(days=1)
            assert pd.Timestamp(axis["maxallowed"]) >= last and pd.Timestamp(axis["maxallowed"]) - last <= pd.Timedelta(days=1)
            assert tuple(axis["range"]) == (axis["minallowed"], axis["maxallowed"])   # opens fully zoomed out, never beyond


def test_zooming_out_vertically_stops_at_the_view_that_fits_the_data():
    frame = synthetic_ohlcv()
    for figure in (market_figure(frame, "AAPL"), market_figure(frame, "AAPL", "Candlestick"),
                   price_figure(frame, "AAPL"), volume_figure(frame, "AAPL")):
        axes = [a for name, a in figure.layout.to_plotly_json().items() if name.startswith("yaxis")]
        assert axes
        for axis in axes:
            low, high = axis["range"]
            assert axis["minallowed"] == low and axis["maxallowed"] == high   # start view is the zoom-out limit
    price = market_figure(frame, "AAPL").layout.yaxis
    assert price.minallowed < float(frame["Close"].min()) and price.maxallowed > float(frame["Close"].max())
    assert price.minallowed > 0   # never stretched down to zero, so the line cannot be flattened
    candles = market_figure(frame, "AAPL", "Candlestick").layout.yaxis
    assert candles.minallowed < float(frame["Low"].min()) and candles.maxallowed > float(frame["High"].max())
    volume = market_figure(frame, "AAPL").layout.yaxis2
    assert volume.minallowed == 0 and volume.maxallowed > float(frame["Volume"].max())


def test_standalone_helpers_keep_reusable_units_and_saved_precision():
    frame = synthetic_ohlcv()
    price, volume = price_figure(frame, "AAPL"), volume_figure(frame, "AAPL")
    np.testing.assert_array_equal(price.data[0].y, frame["Close"].to_numpy())
    np.testing.assert_array_equal(volume.data[0].y, frame["Volume"].to_numpy())
    assert price.layout.yaxis.title.text == "Adjusted close (USD)"
    assert volume.layout.yaxis.title.text == "Volume (provider-reported shares)"


def test_empty_wrong_stock_and_unknown_view_do_not_render_other_data():
    with pytest.raises(ValueError, match="No saved"):
        market_figure(pd.DataFrame(), "AAPL")
    with pytest.raises(ValueError, match="selected stock"):
        market_figure(synthetic_ohlcv().assign(Ticker="MSFT"), "AAPL")
    with pytest.raises(ValueError, match="Line or Candlestick"):
        market_figure(synthetic_ohlcv(), "AAPL", "Intraday")
