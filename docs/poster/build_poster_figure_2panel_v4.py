"""Builds the poster figure (annotated StockInsight screenshots + data-flow strip).

Run:  .venv\\Scripts\\python.exe docs\\poster\\build_poster_figure.py
Input:  docs/poster/raw/msft-tall.png  (1500 x 4200 capture of the MSFT Stock page)
Output: docs/poster/poster-figure-2panel-v4.png
"""
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
SRC = Image.open(HERE / "raw" / "msft-tall.png").convert("RGB")

NAVY = (31, 42, 107)
YELLOW = (255, 210, 63)
PALE = (232, 236, 255)
WHITE = (255, 255, 255)
GREY = (90, 98, 130)

F = "C:/Windows/Fonts/"
def font(size, bold=False):
    return ImageFont.truetype(F + ("arialbd.ttf" if bold else "arial.ttf"), size)

W, H = 3200, 1690
img = Image.new("RGB", (W, H), WHITE)
d = ImageDraw.Draw(img)


S = 0.8
CARD_Y, CARD_H, CARD_W = 20, 1170, 1540
GAP = 40
X0 = 40
XS = (X0, X0 + CARD_W + GAP)

def rounded(box, r, fill, outline=None, width=0):
    d.rounded_rectangle(box, radius=r, fill=fill, outline=outline, width=width)

def badge(cx, cy, n):
    r = 32
    d.ellipse((cx - r - 5, cy - r - 5, cx + r + 5, cy + r + 5), fill=YELLOW)
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=NAVY)
    f = font(38, True)
    w = d.textlength(str(n), font=f)
    d.text((cx - w / 2, cy - 22), str(n), font=f, fill=WHITE)

def paste_crop(px, py, box, anchors):
    x0, y0, x1, y1 = box
    crop = SRC.crop(box)
    cw, ch = int(crop.width * S), int(crop.height * S)
    img.paste(crop.resize((cw, ch), Image.LANCZOS), (px, py))
    d.rectangle((px, py, px + cw, py + ch), outline=(200, 205, 225), width=2)
    for n, sx, sy in anchors:
        badge(px + int((sx - x0) * S), py + int((sy - y0) * S), n)

def wrap(text, f, maxw):
    out, cur = [], ""
    for w_ in text.split():
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=f) <= maxw:
            cur = t
        else:
            out.append(cur); cur = w_
    out.append(cur)
    return out

def paste_stack(px, py, pieces):
    """pieces: list of (box, anchors). Stacked with a small gap; returns bottom y."""
    y = py
    for box, anchors in pieces:
        x0, y0, x1, y1 = box
        crop = SRC.crop(box)
        cw, ch = int(crop.width * S), int(crop.height * S)
        img.paste(crop.resize((cw, ch), Image.LANCZOS), (px, y))
        d.rectangle((px, y, px + cw, y + ch), outline=(200, 205, 225), width=2)
        for n, sx, sy in anchors:
            badge(px + int((sx - x0) * S), y + int((sy - y0) * S), n)
        y += ch + 12
    return y

X = 367, 1433
cards = [
    ("MONITOR", "Live status, price, chart and key facts",
     [((367, 70, 1433, 1062), [(1, 1150, 95), (1, 870, 334), (2, 730, 451), (3, 900, 790)]),
      ((367, 1483, 1433, 1679), [(4, 1385, 1600)])],
     [(1, "Navigation and live data-quality status"),
      (2, "Latest price and daily change"),
      (3, "Zoomable chart: line or candlestick"),
      (4, "Key facts today, in plain language")]),
    ("PREDICT & UNDERSTAND", "Two forecasts, each explained, plus company context",
     [((367, 1752, 1433, 2062), [(5, 1385, 1793)]),
      ((367, 2078, 1433, 2445), [(6, 1385, 2119), (7, 975, 2262)]),
      ((367, 2570, 1433, 2640), [(8, 1385, 2603)]),
      ((367, 2705, 1433, 2885), [(9, 1385, 2790)]),
      ((367, 3125, 1433, 3300), [])],
     [(5, "Risk outlook, next 20 days: right 57 of 100 on the 5 main stocks, 67 of 100 on unseen stocks (random guess: 33)"),
      (6, "Next-day direction: 52% right on unseen stocks vs 48% for a simple guess"),
      (7, "Top drivers: why this forecast (↑ pushes up, ↓ pushes down)"),
      (8, "'Why this prediction?': full SHAP explanation"),
      (9, "Company info, key stats and tabs")]),
]
for x, (title, sub, pieces, legend) in zip(XS, cards):
    rounded((x, CARD_Y, x + CARD_W, CARD_Y + CARD_H), 28, PALE)
    d.text((x + 40, CARD_Y + 20), title, font=font(52, True), fill=NAVY)
    d.text((x + 40, CARD_Y + 84), sub, font=font(30), fill=GREY)
    paste_stack(x + 40, CARD_Y + 140, pieces)
    lx = x + 40 + int((X[1] - X[0]) * S) + 40
    ly = CARD_Y + 150
    f = font(36)
    for n, text in legend:
        lines = wrap(text, f, x + CARD_W - 30 - lx - 70)
        badge(lx + 32, ly + 28, n)
        for k, line in enumerate(lines):
            d.text((lx + 80, ly + k * 45), line, font=f, fill=NAVY)
        ly += max(len(lines), 2) * 45 + 34

# Flow strip
SY = 1235
d.text((X0, SY - 6), "SYSTEM DESIGN & ARCHITECTURE", font=font(44, True), fill=NAVY)
nodes = [
    ("DATA SOURCES", "Yahoo Finance, Nasdaq Trader", "5,900 US + 1,060 Bursa stocks"),
    ("DATA PIPELINE", "Validate, version, quality-check", "daily and intraday prices"),
    ("INTELLIGENCE", "Features + Logistic Regression", "+ risk model + SHAP explanations"),
    ("DASHBOARD", "StockInsight on Streamlit", "hosted on Streamlit Cloud"),
    ("USER", "Investor or student", "sees signal + evidence, then decides"),
]
n = len(nodes)
BW, BH, BY = 560, 230, SY + 75
gap = (W - 2 * X0 - n * BW) / (n - 1)
for i, (t, l1, l2) in enumerate(nodes):
    bx = int(X0 + i * (BW + gap))
    fill = NAVY if i in (2, 3) else PALE
    fg = WHITE if i in (2, 3) else NAVY
    rounded((bx, BY, bx + BW, BY + BH), 24, fill, NAVY, 3)
    d.text((bx + 28, BY + 22), f"{i + 1}  {t}", font=font(40, True), fill=YELLOW if i in (2, 3) else NAVY)
    d.text((bx + 28, BY + 96), l1, font=font(33), fill=fg)
    d.text((bx + 28, BY + 146), l2, font=font(30), fill=fg)
    if i < n - 1:
        ax0, ax1, ay = bx + BW + 8, bx + BW + gap - 8, BY + BH // 2
        d.line((ax0, ay, ax1 - 14, ay), fill=NAVY, width=7)
        d.polygon([(ax1, ay), (ax1 - 26, ay - 17), (ax1 - 26, ay + 17)], fill=NAVY)

# Supporting services row (attached under Intelligence / Dashboard)
PY = BY + BH + 36
pills = [
    (2, "Signal history: forecasts saved before the day, scored after"),
    (3, "AI assistant (Gemini): answers from page facts only"),
    (4, "Optional sign-in (Supabase): watchlist and My desk"),
]
for idx, text in pills:
    bx = int(X0 + idx * (BW + gap))
    cx = bx + BW // 2
    d.line((cx, BY + BH, cx, PY), fill=NAVY, width=5)
    f = font(29)
    tw = d.textlength(text, font=f)
    pw = BW + 40
    px0 = int(max(X0, min(cx - pw / 2, W - X0 - pw)))
    rounded((px0, PY, px0 + pw, PY + 100), 40, YELLOW, NAVY, 3)
    # wrap into two lines
    words, line1, line2 = text.split(), "", ""
    for w_ in words:
        if d.textlength((line1 + " " + w_).strip(), font=f) < pw - 50 and not line2:
            line1 = (line1 + " " + w_).strip()
        else:
            line2 = (line2 + " " + w_).strip()
    d.text((px0 + 25, PY + 14), line1, font=f, fill=NAVY)
    d.text((px0 + 25, PY + 52), line2, font=f, fill=NAVY)

img.save(HERE / "poster-figure-2panel-v4.png", optimize=True)
print("saved", img.size)
