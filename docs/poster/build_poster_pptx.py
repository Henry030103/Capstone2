"""Builds an EDITABLE poster figure (real text + shapes, screenshots as separate pictures).

Run:  uv run --no-project --with python-pptx --with pillow python docs/poster/build_poster_pptx.py
Output: docs/poster/poster-figure-editable.pptx   (slide = 51.7 x 26.0 cm, the free area on page 2)
Import into Canva (Create > Import file), then copy the elements onto page 2.
"""
from pathlib import Path

from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Cm, Pt

HERE = Path(__file__).parent
SRC = Image.open(HERE / "raw" / "msft-tall.png").convert("RGB")
CROPS = HERE / "raw" / "crops"
CROPS.mkdir(exist_ok=True)

NAVY = RGBColor(31, 42, 107)
YELLOW = RGBColor(255, 210, 63)
PALE = RGBColor(232, 236, 255)
WHITE = RGBColor(255, 255, 255)
GREY = RGBColor(90, 98, 130)
LINE = RGBColor(200, 205, 225)
FONT = "Arial"

W_CM, H_CM = 51.7, 26.0
prs = Presentation()
prs.slide_width, prs.slide_height = Cm(W_CM), Cm(H_CM)
slide = prs.slides.add_slide(prs.slide_layouts[6])


def rect(x, y, w, h, fill, line=None, radius=None, line_w=1.0):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    s = slide.shapes.add_shape(kind, Cm(x), Cm(y), Cm(w), Cm(h))
    if radius:
        s.adjustments[0] = min(0.5, radius / min(w, h))
    s.fill.solid()
    s.fill.fore_color.rgb = fill
    if line is None:
        s.line.fill.background()
    else:
        s.line.color.rgb = line
        s.line.width = Pt(line_w)
    s.shadow.inherit = False
    return s


def text(x, y, w, h, runs, size, color=NAVY, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    """runs: str or list of (text, bold, color) tuples; one paragraph."""
    box = slide.shapes.add_textbox(Cm(x), Cm(y), Cm(w), Cm(h))
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    p = tf.paragraphs[0]
    p.alignment = align
    if isinstance(runs, str):
        runs = [(runs, bold, color)]
    for t, b, c in runs:
        r = p.add_run()
        r.text = t
        r.font.name, r.font.size, r.font.bold = FONT, Pt(size), b
        r.font.color.rgb = c
    return box


def badge(cx, cy, n, d=1.15):
    ring = slide.shapes.add_shape(MSO_SHAPE.OVAL, Cm(cx - d / 2 - 0.1), Cm(cy - d / 2 - 0.1), Cm(d + 0.2), Cm(d + 0.2))
    ring.fill.solid(); ring.fill.fore_color.rgb = YELLOW; ring.line.fill.background(); ring.shadow.inherit = False
    dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, Cm(cx - d / 2), Cm(cy - d / 2), Cm(d), Cm(d))
    dot.fill.solid(); dot.fill.fore_color.rgb = NAVY; dot.line.fill.background(); dot.shadow.inherit = False
    tf = dot.text_frame
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = MSO_ANCHOR.MIDDLE
    p = tf.paragraphs[0]; p.alignment = PP_ALIGN.CENTER
    r = p.add_run(); r.text = str(n)
    r.font.name, r.font.size, r.font.bold = FONT, Pt(18), True
    r.font.color.rgb = WHITE


def picture(box, x, y, width, name):
    """Crop `box` from the capture, save as its own PNG, place it `width` cm wide. Returns (scale cm/px, bottom y)."""
    crop = SRC.crop(box)
    path = CROPS / f"{name}.png"
    crop.save(path)
    scale = width / crop.width
    h = crop.height * scale
    pic = slide.shapes.add_picture(str(path), Cm(x), Cm(y), Cm(width), Cm(h))
    pic.line.color.rgb = LINE
    pic.line.width = Pt(1)
    return scale, y + h


def callouts(x, y, w, items, size=18, gap=0.7):
    import math
    tw = w - 1.5
    cpl = tw / (size * 0.0185)            # conservative characters per line
    for n, t in items:
        lines = max(1, math.ceil(len(t) / (cpl * 0.9)))
        h = lines * size * 0.0445
        badge(x + 0.6, y + max(0.6, h / 2), n)
        text(x + 1.5, y, tw, h, t, size)
        y += max(1.5, h) + gap


# ---------- two panels ----------
PANEL_W, PANEL_H, PANEL_Y = 25.3, 17.3, 0.0
PX = (0.0, W_CM - PANEL_W)
SHOT_W = 11.8
for x in PX:
    rect(x, PANEL_Y, PANEL_W, PANEL_H, PALE, radius=0.9)

# MONITOR
x = PX[0]
text(x + 0.8, 0.45, 20, 1.1, "MONITOR", 32, NAVY, True)
text(x + 0.8, 1.55, 22, 0.7, "Live status, price, chart and key facts", 16, GREY)
b1 = (367, 70, 1433, 1062)
b2 = (367, 1483, 1433, 1679)
sx, sy = x + 0.8, 2.5
s1, y1 = picture(b1, sx, sy, SHOT_W, "monitor-top")
s2, y2 = picture(b2, sx, y1 + 0.2, SHOT_W, "monitor-keyfacts")
for n, ax, ay in [(1, 1150, 95), (1, 870, 334), (2, 730, 451), (3, 900, 790)]:
    badge(sx + (ax - b1[0]) * s1, sy + (ay - b1[1]) * s1, n)
badge(sx + (1385 - b2[0]) * s2, y1 + 0.2 + (1600 - b2[1]) * s2, 4)
callouts(sx + SHOT_W + 0.8, 3.0, PANEL_W - SHOT_W - 2.4, [
    (1, "Navigation and live data-quality status"),
    (2, "Latest price and daily change"),
    (3, "Zoomable chart: line or candlestick"),
    (4, "Key facts today, in plain language"),
], size=20, gap=1.3)

# PREDICT & UNDERSTAND
x = PX[1]
text(x + 0.8, 0.45, 22, 1.1, "PREDICT & UNDERSTAND", 32, NAVY, True)
text(x + 0.8, 1.55, 23, 0.7, "Two forecasts, each explained, plus company context", 16, GREY)
pieces = [
    ("risk", (367, 1752, 1433, 2062), [(5, 1385, 1793)]),
    ("direction", (367, 2078, 1433, 2445), [(6, 1385, 2119), (7, 975, 2262)]),
    ("why", (367, 2570, 1433, 2640), [(8, 1385, 2603)]),
    ("company", (367, 2705, 1433, 2885), [(9, 1385, 2790)]),
    ("keystats", (367, 3125, 1433, 3300), []),
]
sx, y = x + 0.8, 2.5
for name, box, anchors in pieces:
    sc, bottom = picture(box, sx, y, SHOT_W, "predict-" + name)
    for n, ax, ay in anchors:
        badge(sx + (ax - box[0]) * sc, y + (ay - box[1]) * sc, n)
    y = bottom + 0.18
callouts(sx + SHOT_W + 0.8, 2.5, PANEL_W - SHOT_W - 2.4, [
    (5, "Risk outlook, next 20 days: right 57 of 100 on the 5 main stocks, 67 of 100 on unseen stocks (random guess: 33)"),
    (6, "Next-day direction: 52% right on unseen stocks vs 48% for a simple guess"),
    (7, "Top drivers: why this forecast (↑ pushes up, ↓ pushes down)"),
    (8, "'Why this prediction?': full SHAP explanation"),
    (9, "Company info, key stats and tabs"),
], size=18, gap=0.4)

# ---------- architecture strip ----------
nodes = [
    ("1  DATA SOURCES", "Yahoo Finance, Nasdaq Trader", "5,900 US + 1,060 Bursa stocks"),
    ("2  DATA PIPELINE", "Validate, version, quality-check", "daily and intraday prices"),
    ("3  INTELLIGENCE", "Features + Logistic Regression", "+ risk model + SHAP explanations"),
    ("4  DASHBOARD", "StockInsight on Streamlit", "hosted on Streamlit Cloud"),
    ("5  USER", "Investor or student", "sees signal + evidence, then decides"),
]
BY, BH = 18.2, 4.5
GAP = 1.5
BW = (W_CM - 4 * GAP) / 5
for i, (t, l1, l2) in enumerate(nodes):
    bx = i * (BW + GAP)
    dark = i in (2, 3)
    rect(bx, BY, BW, BH, NAVY if dark else PALE, line=NAVY, radius=0.6, line_w=2.0)
    box = slide.shapes.add_textbox(Cm(bx + 0.5), Cm(BY + 0.35), Cm(BW - 1.0), Cm(BH - 0.5))
    tf = box.text_frame; tf.word_wrap = True
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    fg = WHITE if dark else NAVY
    for k, (txt, size, bold, col, before) in enumerate([(t, 22, True, YELLOW if dark else NAVY, 0), (l1, 16, False, fg, 6), (l2, 16, False, fg, 2)]):
        p = tf.paragraphs[0] if k == 0 else tf.add_paragraph()
        p.space_before = Pt(before)
        r = p.add_run(); r.text = txt
        r.font.name, r.font.size, r.font.bold = FONT, Pt(size), bold
        r.font.color.rgb = col
    if i < 4:
        arrow = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Cm(bx + BW + 0.15), Cm(BY + BH / 2 - 0.5), Cm(GAP - 0.3), Cm(1.0))
        arrow.fill.solid(); arrow.fill.fore_color.rgb = NAVY; arrow.line.fill.background(); arrow.shadow.inherit = False

PY, PH = BY + BH + 0.9, 2.3
pills = [
    (2, "Signal history: forecasts saved before the day, scored after"),
    (3, "AI assistant (Gemini): answers from page facts only"),
    (4, "Optional sign-in (Supabase): watchlist and My desk"),
]
for idx, t in pills:
    bx = idx * (BW + GAP)
    cx = bx + BW / 2
    link = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Cm(cx - 0.05), Cm(BY + BH), Cm(0.1), Cm(PY - BY - BH))
    link.fill.solid(); link.fill.fore_color.rgb = NAVY; link.line.fill.background(); link.shadow.inherit = False
    rect(bx, PY, BW, PH, YELLOW, line=NAVY, radius=1.1, line_w=2.0)
    text(bx + 0.6, PY, BW - 1.2, PH, t, 17, NAVY, False, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)

out = HERE / "poster-figure-editable.pptx"
prs.save(out)
print("saved", out)
