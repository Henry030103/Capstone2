"""Reusable dark Plotly views of saved, adjusted daily OHLCV observations.

The combined figure links price and volume x-axes so zoom/pan applies to both.
API references: https://plotly.com/python/subplots/ and
https://plotly.com/python/reference/candlestick/ (Plotly 7.1).
"""

from __future__ import annotations

from html import escape

import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src import markets
from src.dashboard_theme import PALETTE


def _name(ticker: str) -> str:
    """Display symbol: 'AAPL', or 'MAYBANK' for the internal Bursa ticker 'MY.1155'."""
    from src import universe
    return universe.display_symbol(ticker) if markets.is_bursa(ticker) else ticker


def _chart_history(frame: pd.DataFrame, ticker: str) -> pd.DataFrame:
    required = {"Date", "Open", "High", "Low", "Close", "Volume"}
    if not isinstance(frame, pd.DataFrame) or frame.empty:
        raise ValueError("No saved observations are available for this chart period.")
    if not required.issubset(frame.columns):
        raise ValueError("The chart data lacks the required adjusted OHLCV columns.")
    if "Ticker" in frame and (frame["Ticker"].isna().any() or not frame["Ticker"].eq(ticker).all()):
        raise ValueError("The chart data does not belong to the selected stock.")
    history = frame.copy()
    history["Date"] = pd.to_datetime(history["Date"], errors="raise")
    if history["Date"].isna().any():
        raise ValueError("The chart data contains a missing trading date.")
    return history.sort_values("Date", kind="stable").reset_index(drop=True)


def _rgba(hex_colour: str, alpha: float) -> str:
    red, green, blue = (int(hex_colour.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({red},{green},{blue},{alpha})"


def _line_trace(frame: pd.DataFrame, ticker: str) -> go.Scatter:
    """Close line coloured by the period's direction (green up, red down) with a soft area fill.

    The fill runs to the bottom of the plot area; the caller fixes the price axis range so
    zero is not forced into view (see _fit_price_axis).
    """
    market = markets.market_for(ticker)
    closes = frame["Close"].astype(float)
    rising = closes.iloc[-1] >= closes.iloc[0]
    colour = PALETTE["bar_up"] if rising else PALETTE["bar_down"]
    return go.Scatter(
        x=frame["Date"], y=frame["Close"], mode="lines", fill="tozeroy", fillcolor=_rgba(colour, 0.12),
        name=f"{_name(ticker)} adjusted close", line=dict(color=colour, width=2),
        connectgaps=False, customdata=frame[["Volume"]].to_numpy(),
        hovertemplate=(
            f"<b>{escape(_name(ticker))}</b> · %{{x|%Y-%m-%d}}"
            f"<br>Adjusted close: {market.currency_symbol}%{{y:,.4f}} {market.currency}"
            "<br>Reported volume: %{customdata[0]:,.0f} shares<extra></extra>"
        ),
    )


def _lock_axis(figure: go.Figure, low: float, high: float, **position) -> None:
    """Fix a vertical axis to the data (padded) and stop zooming out past that view.

    The padded range is both the starting view and the limit, so the fully zoomed-out chart is the
    one that fits the data and the line can never be flattened by zooming out further."""
    pad = (high - low) * 0.08 or max(abs(high) * 0.02, 0.01)
    low, high = low - pad, high + pad
    figure.update_yaxes(range=[low, high], minallowed=low, maxallowed=high, **position)


def _fit_price_axis(figure: go.Figure, frame: pd.DataFrame, *, low_column: str = "Close",
                    high_column: str = "Close", **position) -> None:
    """Fix the price axis to the data so the area fill does not stretch the axis to zero."""
    _lock_axis(figure, float(frame[low_column].min()), float(frame[high_column].max()), **position)


def _lock_volume_axis(figure: go.Figure, frame: pd.DataFrame, **position) -> None:
    """Volume starts at zero and stops zooming out at the tallest bar (plus a little headroom)."""
    top = float(frame["Volume"].max())
    top = top * 1.08 if top > 0 else 1.0
    figure.update_yaxes(range=[0, top], minallowed=0, maxallowed=top, **position)


def _candle_trace(frame: pd.DataFrame, ticker: str) -> go.Candlestick:
    hover = []
    market = markets.market_for(ticker)
    sym, cur = market.currency_symbol, market.currency
    for row in frame.itertuples(index=False):
        body = float(row.Close) - float(row.Open)
        direction = "above open" if body > 0 else "below open" if body < 0 else "unchanged from open"
        hover.append(
            f"<b>{escape(_name(ticker))}</b> · {pd.Timestamp(row.Date).strftime('%Y-%m-%d')}"
            f"<br>Adjusted open: {sym}{row.Open:,.4f} {cur}"
            f"<br>Adjusted high: {sym}{row.High:,.4f} {cur}"
            f"<br>Adjusted low: {sym}{row.Low:,.4f} {cur}"
            f"<br>Adjusted close: {sym}{row.Close:,.4f} {cur}"
            f"<br>Close vs open: {body:+,.4f} {cur} ({direction})"
            f"<br>Reported volume: {row.Volume:,.0f} shares"
        )
    return go.Candlestick(
        x=frame["Date"], open=frame["Open"], high=frame["High"],
        low=frame["Low"], close=frame["Close"], name=f"{ticker} adjusted OHLC",
        increasing=dict(line=dict(color=PALETTE["positive"], width=1), fillcolor=PALETTE["positive"]),
        decreasing=dict(line=dict(color=PALETTE["negative"], width=1), fillcolor=PALETTE["negative"]),
        hovertext=hover, hoverinfo="text", whiskerwidth=0.4,
    )


def _volume_trace(frame: pd.DataFrame, ticker: str) -> go.Bar:
    return go.Bar(
        x=frame["Date"], y=frame["Volume"], name=f"{_name(ticker)} reported volume",
        marker=dict(color=PALETTE["muted"], opacity=0.35, line=dict(width=0)),
        hovertemplate=(
            f"<b>{escape(_name(ticker))}</b> · %{{x|%Y-%m-%d}}"
            "<br>Provider-reported volume: %{y:,.0f} shares<extra></extra>"
        ),
    )


def _style_figure(figure: go.Figure, frame: pd.DataFrame, ticker: str, *, height: int) -> go.Figure:
    first, last = pd.Timestamp(frame["Date"].min()), pd.Timestamp(frame["Date"].max())
    # Half a day of padding keeps endpoint candles and single-session views visible.
    bounds = [first - pd.Timedelta(hours=12), last + pd.Timedelta(hours=12)]
    figure.update_layout(
        template="plotly_white", paper_bgcolor=PALETTE["chart"], plot_bgcolor=PALETTE["chart"],
        font=dict(family="Arial, sans-serif", size=12, color=PALETTE["text"]),
        height=height, margin=dict(l=12, r=16, t=40, b=35),
        showlegend=False, hovermode="x", dragmode="zoom",
        hoverlabel=dict(bgcolor=PALETTE["panel"], bordercolor=PALETTE["border"],
                        font=dict(color=PALETTE["text"], size=12), align="left"),
        modebar=dict(bgcolor=PALETTE["chart"], color=PALETTE["muted"], activecolor=PALETTE["accent"]),
        uirevision=f"{ticker}:{first.date().isoformat()}:{last.date().isoformat()}",
        bargap=0.18,
    )
    figure.update_xaxes(
        type="date", range=bounds, minallowed=bounds[0], maxallowed=bounds[1],   # zooming out stops at the data
        rangeslider_visible=False, showgrid=False,
        zeroline=False, showline=True, linecolor=PALETTE["border"],
        tickfont=dict(color=PALETTE["muted"]), ticks="outside", tickcolor=PALETTE["border"],
        tickformat="%d %b\n%Y", nticks=7, automargin=True,
        showspikes=True, spikecolor=PALETTE["muted"], spikethickness=1, spikedash="dot",
    )
    figure.update_yaxes(
        side="right", gridcolor=PALETTE["border"], gridwidth=0.5,
        zeroline=False, showline=False, tickfont=dict(color=PALETTE["muted"]),
        title_font=dict(color=PALETTE["muted"], size=12), nticks=5, automargin=True,
    )
    return figure


def market_figure(frame: pd.DataFrame, ticker: str, view: str = "Line") -> go.Figure:
    """One synchronized adjusted-price/volume figure for the selected period."""
    if view not in {"Line", "Candlestick"}:
        raise ValueError("Choose Line or Candlestick for the chart view.")
    history = _chart_history(frame, ticker)
    figure = make_subplots(rows=2, cols=1, shared_xaxes=True,
                          vertical_spacing=0.055, row_heights=[0.77, 0.23])
    figure.add_trace(_line_trace(history, ticker) if view == "Line" else _candle_trace(history, ticker), row=1, col=1)
    figure.add_trace(_volume_trace(history, ticker), row=2, col=1)
    _style_figure(figure, history, ticker, height=580)
    market = markets.market_for(ticker)
    price_label = (f"Adjusted close ({market.currency})" if view == "Line"
                   else f"Adjusted OHLC ({market.currency})")
    figure.update_layout(title=dict(text=f"{escape(_name(ticker))} · {price_label}", font=dict(size=14)))
    figure.update_yaxes(title_text=price_label, tickprefix=market.currency_symbol, tickformat=",.2f", row=1, col=1)
    if view == "Line":
        _fit_price_axis(figure, history, row=1, col=1)
    else:
        _fit_price_axis(figure, history, low_column="Low", high_column="High", row=1, col=1)
    figure.update_yaxes(title_text="Volume (shares)", tickformat=".3s", rangemode="tozero", nticks=3, row=2, col=1)
    _lock_volume_axis(figure, history, row=2, col=1)
    figure.update_xaxes(title_text="Exchange trading date", row=2, col=1)
    return figure


def price_figure(frame: pd.DataFrame, ticker: str) -> go.Figure:
    """Standalone adjusted-close view retained for existing reusable callers."""
    history = _chart_history(frame, ticker)
    figure = go.Figure(_line_trace(history, ticker))
    _style_figure(figure, history, ticker, height=400)
    market = markets.market_for(ticker)
    figure.update_layout(title=dict(text=f"{escape(_name(ticker))} adjusted closing price", font=dict(size=14)))
    figure.update_yaxes(title_text=f"Adjusted close ({market.currency})", tickprefix=market.currency_symbol,
                        tickformat=",.2f")
    _fit_price_axis(figure, history)
    figure.update_xaxes(title_text="Exchange trading date")
    return figure


def volume_figure(frame: pd.DataFrame, ticker: str) -> go.Figure:
    """Standalone provider-volume view retained for existing reusable callers."""
    history = _chart_history(frame, ticker)
    figure = go.Figure(_volume_trace(history, ticker))
    _style_figure(figure, history, ticker, height=280)
    figure.update_layout(title=dict(text=f"{escape(_name(ticker))} daily reported volume", font=dict(size=14)))
    figure.update_yaxes(title_text="Volume (provider-reported shares)", tickformat=".3s", rangemode="tozero")
    _lock_volume_axis(figure, history)
    figure.update_xaxes(title_text="Exchange trading date")
    return figure
