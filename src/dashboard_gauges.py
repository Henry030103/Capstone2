"""Semicircle gauges (needle on a coloured arc) and the rule-based technical summary.

Gauges are drawn as inline SVG so no chart library or outside file is needed. Every
dynamic string is escaped. The gauges describe; they never say buy or sell.

Needle meaning (kept honest on purpose):
* Risk outlook: position follows the expected daily move between the Low/Medium/High cut-offs.
* Next-day direction: the needle shows the direction only (it leans left for Bearish, right for
  Bullish). Model scores are uncalibrated and were not more accurate when higher, so the needle
  never scales with the score.
* Technical summary: a plain tally of indicator readings, see technical_summary().
"""

from __future__ import annotations

import base64
import math
from html import escape

import pandas as pd

from src.dashboard_theme import PALETTE

FIVE_ZONES = (("Strongly bearish", "#c4202f"), ("Bearish", "#ee9aa2"), ("Neutral", "#c3c6cc"),
              ("Bullish", "#8fd3c5"), ("Strongly bullish", "#089981"))
RISK_ZONES = (("Low", "#8fd3c5"), ("Medium", "#c3c6cc"), ("High", "#e0303e"))

# needle positions, 0 = far left, 1 = far right
DIRECTION_POSITION = {"Bearish": 0.30, "Bullish": 0.70}

CENTER_X, CENTER_Y, RADIUS, STROKE = 100.0, 100.0, 78.0, 14.0
GAP_DEGREES = 5.0


def _point(angle_degrees: float, radius: float) -> tuple[float, float]:
    radians = math.radians(angle_degrees)
    return CENTER_X + radius * math.cos(radians), CENTER_Y - radius * math.sin(radians)


def _arc(start: float, end: float) -> str:
    """SVG path along the arc from angle start to end (degrees, 180 = left, 0 = right)."""
    x1, y1 = _point(start, RADIUS)
    x2, y2 = _point(end, RADIUS)
    return f"M {x1:.2f} {y1:.2f} A {RADIUS:.0f} {RADIUS:.0f} 0 0 1 {x2:.2f} {y2:.2f}"


def gauge_svg(position: float, zones: tuple[tuple[str, str], ...], description: str) -> str:
    """The dial as an SVG document. position is 0..1 along the arc."""
    position = min(1.0, max(0.0, float(position)))
    count = len(zones)
    span = 180.0 / count
    arcs = "".join(
        f'<path d="{_arc(180 - i * span - GAP_DEGREES / 2, 180 - (i + 1) * span + GAP_DEGREES / 2)}" '
        f'stroke="{escape(colour)}" stroke-width="{STROKE:.0f}" stroke-linecap="round" fill="none"/>'
        for i, (_, colour) in enumerate(zones)
    )
    angle = 180.0 - position * 180.0
    tip_x, tip_y = _point(angle, RADIUS - 22)
    left_x, left_y = _point(angle + 90, 5)
    right_x, right_y = _point(angle - 90, 5)
    needle = (f'<polygon points="{tip_x:.2f},{tip_y:.2f} {left_x:.2f},{left_y:.2f} {right_x:.2f},{right_y:.2f}" '
              f'fill="{PALETTE["text"]}"/><circle cx="{CENTER_X:.0f}" cy="{CENTER_Y:.0f}" r="6" fill="{PALETTE["text"]}"/>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 112" width="200" height="112">'
            f'<title>{escape(description)}</title>{arcs}{needle}</svg>')


def gauge_html(position: float, zones: tuple[tuple[str, str], ...], description: str, label: str = "",
               sublabel: str = "") -> str:
    """One gauge. Streamlit's HTML sanitiser removes inline <svg>, so the dial is an <img> data URI.

    An image cannot run scripts or load anything; description is its text alternative.
    """
    encoded = base64.b64encode(gauge_svg(position, zones, description).encode("utf-8")).decode("ascii")
    text = f'<div class="md-gauge-label">{escape(label)}</div>' if label else ""
    sub = f'<div class="md-gauge-sub">{escape(sublabel)}</div>' if sublabel else ""
    return (
        '<div class="md-gauge">'
        f'<img src="data:image/svg+xml;base64,{encoded}" alt="{escape(description)}"/>{text}{sub}</div>'
    )


def risk_position(move_pct: float, cutoffs: tuple[float, float]) -> float:
    """Place the expected daily move on a three-zone dial (equal zones, linear inside each)."""
    low, high = cutoffs
    move = max(0.0, float(move_pct))
    if move < low:
        return move / low / 3
    if move < high:
        return 1 / 3 + (move - low) / (high - low) / 3
    return 2 / 3 + min((move - high) / high, 1.0) / 3


def risk_gauge(level: str, move_pct: float, cutoffs: tuple[float, float]) -> str:
    return gauge_html(
        risk_position(move_pct, cutoffs), RISK_ZONES,
        f"Risk gauge: {level} risk, typical daily move {move_pct:.1f} percent. Zones: Low, Medium, High.",
    )


def direction_gauge(direction: str) -> str:
    position = DIRECTION_POSITION.get(direction, 0.5)
    shown = direction if direction in DIRECTION_POSITION else "Neutral"
    return gauge_html(
        position, FIVE_ZONES,
        f"Direction gauge: leaning {shown}. The needle shows direction only, not confidence.",
    )


def direction_arrow(direction: str) -> str:
    """A plain up or down arrow for the next-day direction.

    Used instead of a dial: a needle on a dial reads as "how strong", but the model's score is not a
    confidence, so the picture only says which way. The words next to it carry the meaning too.
    """
    up = direction == "Bullish"
    known = direction in DIRECTION_POSITION
    colour = PALETTE["positive"] if up else PALETTE["negative"] if known else "#8a8f98"
    tint = "#e3f4ef" if up else "#fbe6e8" if known else "#eef0f2"
    shape = ("M 56 22 L 84 54 L 66 54 L 66 90 L 46 90 L 46 54 L 28 54 Z" if up
             else "M 56 90 L 84 58 L 66 58 L 66 22 L 46 22 L 46 58 L 28 58 Z" if known
             else "M 30 50 L 82 50 L 82 62 L 30 62 Z")
    shown = "up (bullish)" if up else "down (bearish)" if known else "no direction"
    description = f"Direction arrow: {shown}. The arrow shows direction only, not confidence."
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 112 112" width="112" height="112">'
           f'<title>{escape(description)}</title><circle cx="56" cy="56" r="54" fill="{tint}"/>'
           f'<path d="{shape}" fill="{colour}"/></svg>')
    encoded = base64.b64encode(svg.encode("utf-8")).decode("ascii")
    return (f'<div class="md-gauge md-arrow"><img src="data:image/svg+xml;base64,{encoded}" '
            f'alt="{escape(description)}" width="112" height="112"/></div>')


def _zone_for(score: float) -> int:
    if score <= -0.75:
        return 0
    if score < -0.25:
        return 1
    if score <= 0.25:
        return 2
    if score < 0.75:
        return 3
    return 4


def technical_summary(features: pd.DataFrame) -> dict | None:
    """Tally of indicator readings on the latest session; None when nothing can be read.

    Each reading is Bullish (+1), Bearish (-1) or Neutral (0). The score is their mean over the
    readings that are available. This describes where the indicators sit now; it is not a model
    prediction and not a recommendation.
    """
    if features is None or features.empty:
        return None
    last = features.sort_values("Date").iloc[-1]

    def value(name: str):
        item = last.get(name)
        return None if item is None or pd.isna(item) else float(item)

    readings: list[dict] = []

    def add(name: str, state: str, detail: str) -> None:
        readings.append({"name": name, "state": state, "detail": detail})

    close, sma5, sma20 = value("Close"), value("SMA5"), value("SMA20")
    if close is not None and sma20 is not None:
        state = "Bullish" if close > sma20 else "Bearish" if close < sma20 else "Neutral"
        add("Price vs 20-day average", state, f"{(close / sma20 - 1) * 100:+.2f}% from SMA20")
    if sma5 is not None and sma20 is not None:
        state = "Bullish" if sma5 > sma20 else "Bearish" if sma5 < sma20 else "Neutral"
        add("5-day vs 20-day average", state, "SMA5 above SMA20" if sma5 > sma20 else
            "SMA5 below SMA20" if sma5 < sma20 else "SMA5 equals SMA20")
    rsi = value("rsi14")
    if rsi is not None:
        state = "Bullish" if rsi < 30 else "Bearish" if rsi > 70 else "Neutral"
        zone = "oversold, below 30" if rsi < 30 else "overbought, above 70" if rsi > 70 else "between 30 and 70"
        add("RSI-14", state, f"{rsi:.1f} · {zone}")
    macd = value("macd")
    if macd is not None:
        state = "Bullish" if macd > 0 else "Bearish" if macd < 0 else "Neutral"
        add("MACD", state, f"{macd:+.3f} · EMA12 {'above' if macd > 0 else 'below' if macd < 0 else 'equal to'} EMA26")
    momentum = value("momentum_5d")
    if momentum is not None:
        state = "Bullish" if momentum > 0 else "Bearish" if momentum < 0 else "Neutral"
        add("5-day momentum", state, f"{momentum * 100:+.2f}% over five sessions")

    if not readings:
        return None
    points = {"Bullish": 1, "Bearish": -1, "Neutral": 0}
    score = sum(points[item["state"]] for item in readings) / len(readings)
    zone = _zone_for(score)
    return {
        "score": score, "zone": zone, "label": FIVE_ZONES[zone][0], "readings": readings,
        "counts": {state: sum(1 for item in readings if item["state"] == state) for state in points},
        "as_of": pd.Timestamp(last["Date"]).date().isoformat(),
    }


def technical_gauge(summary: dict) -> str:
    counts = summary["counts"]
    return gauge_html(
        (summary["score"] + 1) / 2, FIVE_ZONES,
        f"Technical summary gauge: {summary['label']}. {counts['Bullish']} bullish, {counts['Bearish']} bearish, "
        f"{counts['Neutral']} neutral readings.",
        label=summary["label"],
        sublabel=f"{counts['Bearish']} bearish · {counts['Neutral']} neutral · {counts['Bullish']} bullish",
    )
