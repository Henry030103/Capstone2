"""Stage 10 accessibility checks (proposal Section 3.5.2).

* Text colours meet the WCAG 2.2 contrast minimum (4.5:1 for normal text) on every dark
  background the dashboard uses; chart marks and bars meet 3:1 for graphics.
* Signals never rely on colour alone: direction and risk are words ("Bullish (up)", "Low").
* Every chart has a text alternative for screen readers.
"""

import ast
from pathlib import Path

import pytest

from src import dashboard_theme

SRC = Path(__file__).resolve().parents[1] / "src"
P = dashboard_theme.PALETTE
BACKGROUNDS = {"page": P["background"], "panel": P["panel"], "chart": P["chart"], "sidebar": "#0e1623",
               "table header": "#192437", "sidebar control": "#172235"}
TEXT = {"main text": P["text"], "secondary text": P["muted"], "accent/links": P["accent"],
        "positive": P["positive"], "negative": P["negative"], "status pill": "#c5d3e6",
        "status fresh": "#7fe0b9", "status stale": "#ffca7a", "status blocked": "#ff9ba6"}
GRAPHICS = {"explanation bar up": "#46d9b0", "explanation bar down": "#ff7777", "price line": P["accent"]}


def _luminance(colour: str) -> float:
    channels = [int(colour.lstrip("#")[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    high, low = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def test_contrast_formula_matches_published_reference_values():
    assert contrast("#000000", "#ffffff") == pytest.approx(21.0)
    assert contrast("#777777", "#ffffff") == pytest.approx(4.48, abs=0.01)


@pytest.mark.parametrize("text_name", TEXT)
@pytest.mark.parametrize("background_name", BACKGROUNDS)
def test_text_colours_meet_wcag_aa_on_every_background(text_name, background_name):
    ratio = contrast(TEXT[text_name], BACKGROUNDS[background_name])
    assert ratio >= 4.5, f"{text_name} on {background_name}: {ratio:.2f}:1"


@pytest.mark.parametrize("name", GRAPHICS)
def test_chart_marks_meet_the_graphics_contrast_minimum(name):
    assert contrast(GRAPHICS[name], P["chart"]) >= 3.0


def test_every_streamlit_chart_has_a_text_alternative():
    missing = []
    for path in SRC.glob("dashboard*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Call) and getattr(node.func, "attr", "") == "plotly_chart":
                if not any(keyword.arg == "alt" for keyword in node.keywords):
                    missing.append(f"{path.name}:{node.lineno}")
    assert not missing, f"charts without alt text: {missing}"


def test_direction_and_risk_are_written_in_words_not_colour_only():
    source = (SRC / "dashboard_prediction.py").read_text(encoding="utf-8")
    assert '"Bullish (up)"' in source and '"Bearish (down)"' in source
    risk = (SRC / "dashboard_risk.py").read_text(encoding="utf-8")
    assert "RISK LEVEL" in risk
