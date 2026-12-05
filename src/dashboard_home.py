"""The StockInsight home page: a 3D hero, a market strip from saved prices, features and a footer.

Shown first to a new visitor (STOCKINSIGHT_HOME=off turns it off, as tests do), or any time with
?page=home. Prices come only from data already saved on this machine, so the page loads quickly and
never contacts the price provider.
"""

from __future__ import annotations

import base64
import os
from html import escape

import streamlit as st

from src import accounts
from src.dashboard_auth import _data_uri, open_page, scene_svg

HOME_ENV = "STOCKINSIGHT_HOME"
LEFT_KEY = "_left_home"


def home_enabled() -> bool:
    return os.environ.get(HOME_ENV, "on").strip().lower() not in {"off", "0", "false", "no"}


def show_home(member: bool) -> bool:
    """?page=home always shows it; otherwise only a guest's first visit in this browser tab does."""
    page = str(st.query_params.get("page", "")).lower()
    if page == "home":
        return True
    if page or member or st.session_state.get(LEFT_KEY):
        return False
    return home_enabled()


def leave_home() -> None:
    st.session_state[LEFT_KEY] = True
    if str(st.query_params.get("page", "")).lower() == "home":
        st.query_params.pop("page", None)


# --------------------------------------------------------------------------- pieces

def sparkline_uri(closes: list[float], up: bool) -> str:
    """A tiny line chart of recent closes, as an image (inline SVG is removed by st.html)."""
    values = [float(v) for v in closes if v == v][-40:]
    if len(values) < 2:
        return ""
    low, high = min(values), max(values)
    span = (high - low) or 1.0
    step = 120 / (len(values) - 1)
    points = " ".join(f"{i * step:.1f},{34 - (v - low) / span * 30:.1f}" for i, v in enumerate(values))
    colour = "#089981" if up else "#e0303e"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 36"><polyline points="{points}" '
           f'fill="none" stroke="{colour}" stroke-width="2" stroke-linejoin="round"/></svg>')
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode()).decode()


def tile_html(tile: dict) -> str:
    pct = tile.get("change_pct")
    tone = "flat" if pct is None else ("up" if pct > 0 else "down" if pct < 0 else "flat")
    change = "—" if pct is None else f"{pct:+.2f}%"
    spark = tile.get("spark") or ""
    img = f'<img class="hm-spark" alt="" src="{spark}">' if spark.startswith("data:image/svg+xml;base64,") else ""
    return (
        '<div class="hm-tile">'
        f'<div class="hm-tile-top"><span class="hm-sym">{escape(tile["label"])}</span>'
        f'<span class="hm-chg {tone}">{escape(change)}</span></div>'
        f'<div class="hm-name">{escape(tile["name"])}</div>'
        f'<div class="hm-price">{escape(tile["price"])}</div>{img}'
        f'<div class="hm-asof">Close {escape(tile["as_of"])}</div></div>'
    )


HOME_STYLES = """
<style>
.st-key-home-hero {position:relative;overflow:hidden;border-radius:24px;background:#121316;padding:2.6rem 2.6rem 2rem;
  margin:.2rem 0 1.6rem;}
.st-key-home-hero [data-testid="stElementContainer"]:has(.hm-floor),
.st-key-home-hero [data-testid="stElementContainer"]:has(.hm-floor) > div {position:static;}
.st-key-home-hero > div:not(:first-child) {position:relative;}
.hm-floor {position:absolute;left:-60%;right:-60%;top:58%;height:90%;transform:perspective(700px) rotateX(70deg);
  transform-origin:center top;pointer-events:none;
  background-image:linear-gradient(rgba(255,255,255,.08) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.08) 1px,transparent 1px);
  background-size:56px 56px;animation:hm-floor 5s linear infinite;}
.hm-spot {position:absolute;right:-10%;top:5%;width:70%;height:110%;pointer-events:none;
  background:radial-gradient(closest-side,rgba(127,224,195,.15),rgba(127,224,195,0));}
.hm-kicker {margin:0;font-size:.78rem;font-weight:650;letter-spacing:.12em;text-transform:uppercase;color:#7fe0c3;}
.hm-title {margin:.6rem 0 0;font-size:3.6rem;line-height:1.02;font-weight:750;letter-spacing:-.04em;color:#ffffff;}
.hm-tagline {margin:.7rem 0 0;font-size:1.3rem;font-weight:600;color:#e9ebee;}
.hm-lead {margin:1rem 0 1.3rem;max-width:34rem;font-size:1.02rem;line-height:1.6;color:rgba(255,255,255,.72);}
.hm-note {margin:.7rem 0 0;font-size:.82rem;color:rgba(255,255,255,.6);}
.hm-scene {display:block;width:100%;max-width:640px;margin:0 auto;animation:hm-float 7s ease-in-out infinite;}
.st-key-home-cta-primary button {background:#ffffff;border:none;}
.st-key-home-cta-primary button p {color:#16171a;font-weight:650;}
.st-key-home-cta-primary button:hover {background:#e9ebee;}
.st-key-home-cta-guest button {background:transparent;border:1px solid rgba(255,255,255,.45);}
.st-key-home-cta-guest button p {color:#ffffff;font-weight:600;}
.st-key-home-cta-guest button:hover {border-color:#ffffff;background:rgba(255,255,255,.06);}
.hm-section {margin:2.2rem 0 .8rem;}
.hm-h2 {margin:0;font-size:1.55rem;font-weight:700;letter-spacing:-.02em;color:#16171a;}
.hm-h2-sub {margin:.3rem 0 0;font-size:.95rem;color:#585c63;}
.hm-tile {padding:1rem 1rem .8rem;border:1px solid #e1e3e6;border-radius:14px;background:#ffffff;}
.hm-tile-top {display:flex;justify-content:space-between;align-items:baseline;gap:.5rem;}
.hm-sym {font-weight:700;font-size:1rem;color:#16171a;}
.hm-chg {font-size:.88rem;font-weight:650;font-variant-numeric:tabular-nums;}
.hm-chg.up {color:#02735c;} .hm-chg.down {color:#c4202f;} .hm-chg.flat {color:#585c63;}
.hm-name {margin-top:.1rem;font-size:.8rem;color:#585c63;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}
.hm-price {margin-top:.5rem;font-size:1.35rem;font-weight:700;letter-spacing:-.02em;color:#16171a;font-variant-numeric:tabular-nums;}
.hm-spark {display:block;width:100%;height:38px;margin:.3rem 0 .1rem;}
.hm-asof {font-size:.74rem;color:#585c63;}
.hm-card {height:100%;padding:1.3rem 1.2rem;border-radius:16px;background:#f1f2f4;}
.hm-icon {display:inline-flex;align-items:flex-end;gap:3px;height:22px;margin-bottom:.7rem;}
.hm-icon span {display:block;width:5px;border-radius:2px;background:#16171a;}
.hm-icon span:nth-child(1) {height:9px;} .hm-icon span:nth-child(2) {height:15px;} .hm-icon span:nth-child(3) {height:22px;}
.hm-card-title {margin:0;font-size:1.05rem;font-weight:700;color:#16171a;}
.hm-card-text {margin:.35rem 0 0;font-size:.9rem;line-height:1.55;color:#585c63;}
.hm-step {display:flex;gap:.9rem;align-items:flex-start;}
.hm-step-no {flex:0 0 2rem;height:2rem;border-radius:50%;background:#16171a;color:#ffffff;display:flex;
  align-items:center;justify-content:center;font-weight:700;font-size:.9rem;}
.hm-proof {display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:1rem;padding:1.4rem 1.5rem;
  border:1px solid #e1e3e6;border-radius:16px;background:#ffffff;}
.hm-proof-num {font-size:1.9rem;font-weight:750;letter-spacing:-.03em;color:#16171a;font-variant-numeric:tabular-nums;}
.hm-proof-label {margin-top:.15rem;font-size:.86rem;line-height:1.45;color:#585c63;}
.hm-footer {margin:2.4rem 0 .4rem;padding-top:1.2rem;border-top:1px solid #e1e3e6;display:flex;flex-wrap:wrap;
  justify-content:space-between;gap:.6rem 2rem;font-size:.8rem;line-height:1.5;color:#585c63;}
.hm-footer b {color:#16171a;}
@keyframes hm-floor {from {background-position:0 0;} to {background-position:0 56px;}}
@keyframes hm-float {0%,100% {transform:translateY(0);} 50% {transform:translateY(-10px);}}
@media (prefers-reduced-motion: reduce) {.hm-floor,.hm-scene {animation:none;}}
@media (max-width: 760px) {.st-key-home-hero {padding:1.8rem 1.4rem 1.4rem;} .hm-title {font-size:2.5rem;}
  .hm-tagline {font-size:1.05rem;}}
</style>
"""

FEATURES = [
    ("Daily monitoring", "Validated daily prices and volume for every listed US stock and every Bursa Malaysia "
                         "stock, with clear data-quality checks."),
    ("Next-session forecasts", "A machine-learning estimate of whether the next session closes higher or lower, "
                               "shown with how reliable it was in testing."),
    ("Explainable AI", "SHAP explanations show which inputs pushed each forecast, and an assistant explains the "
                       "page in plain language."),
    ("Your own desk", "Sign in to save a watchlist, set alerts, keep notes and score your own Up or Down calls "
                      "against the model."),
]
STEPS = [
    ("Pick a stock", "Search any US or Bursa Malaysia stock, or start from the market strip above."),
    ("Read the evidence", "See the price, the risk outlook and the next-session forecast, with its test accuracy."),
    ("Decide for yourself", "StockInsight never says buy or sell. It helps you understand, then you decide."),
]


def _feature_card(title: str, text: str) -> str:
    return (f'<div class="hm-card"><span class="hm-icon" aria-hidden="true"><span></span><span></span><span></span>'
            f'</span><p class="hm-card-title">{escape(title)}</p><p class="hm-card-text">{escape(text)}</p></div>')


def _open_stock(ticker: str, choose) -> None:
    choose(ticker)
    st.session_state["main_view"] = "Stock"
    leave_home()


def _open_dashboard() -> None:
    leave_home()


# --------------------------------------------------------------------------- page

def render_home(tiles: list[dict], choose_stock) -> None:
    st.html(HOME_STYLES)
    members = accounts.is_enabled()
    with st.container(key="home-hero"):
        st.html('<div class="hm-floor"></div><div class="hm-spot"></div>')
        text, art = st.columns([1.05, 1], vertical_alignment="center", gap="large")
        with text:
            st.html(
                '<p class="hm-kicker">Stock market decision support</p>'
                '<p class="hm-title">StockInsight</p>'
                '<p class="hm-tagline">Intelligent Stock Monitoring &amp; Decision Support</p>'
                '<p class="hm-lead">A stock market decision-support system combining historical and intraday '
                'monitoring, machine-learning predictions, and explainable AI.</p>'
            )
            with st.container(horizontal=True, gap="small"):
                if members:
                    st.button("Get started for free", key="home-cta-primary", on_click=open_page, args=("signup",))
                    st.button("Explore as guest", key="home-cta-guest", on_click=_open_dashboard)
                else:
                    st.button("Open the dashboard", key="home-cta-primary", on_click=_open_dashboard)
            st.html('<p class="hm-note">' + ("Free account · no card needed · " if members else "")
                    + 'Not financial advice</p>')
        with art:
            st.html(f'<img class="hm-scene" alt="" src="{_data_uri(scene_svg())}">')

    if tiles:
        st.html('<div class="hm-section"><p class="hm-h2">Markets at a glance</p>'
                '<p class="hm-h2-sub">Latest completed session from saved daily data. Open any stock for the full '
                'picture.</p></div>')
        columns = st.columns(min(len(tiles), 6), gap="small")
        for column, tile in zip(columns, tiles):
            with column:
                st.html(tile_html(tile))
                st.button(f"Open {tile['label']}", key=f"home_open_{tile['ticker']}", type="tertiary",
                          icon=":material/arrow_forward:", icon_position="right",
                          on_click=_open_stock, args=(tile["ticker"], choose_stock))

    st.html('<div class="hm-section"><p class="hm-h2">What StockInsight does</p>'
            '<p class="hm-h2-sub">Everything you need to understand a stock, in one place.</p></div>')
    for column, (title, body) in zip(st.columns(4, gap="medium"), FEATURES):
        with column:
            st.html(_feature_card(title, body))

    st.html('<div class="hm-section"><p class="hm-h2">How it works</p></div>')
    for number, (column, (title, body)) in enumerate(zip(st.columns(3, gap="medium"), STEPS), start=1):
        with column:
            st.html(f'<div class="hm-step"><span class="hm-step-no">{number}</span><div>'
                    f'<p class="hm-card-title">{escape(title)}</p><p class="hm-card-text">{escape(body)}</p></div></div>')

    st.html(
        '<div class="hm-section"><p class="hm-h2">Tested honestly</p>'
        '<p class="hm-h2-sub">Results from the project\'s own evaluation, shown as they are.</p></div>'
        '<div class="hm-proof">'
        '<div><div class="hm-proof-num">0.499</div><div class="hm-proof-label">Macro F1 on the locked final test '
        '(five research stocks: AAPL, MSFT, AMZN, GOOGL, NVDA)</div></div>'
        '<div><div class="hm-proof-num">52.1%</div><div class="hm-proof-label">Direction correct on 50 other US '
        'stocks in 2026, against 47.8% for a simple baseline</div></div>'
        '<div><div class="hm-proof-num">67 in 100</div><div class="hm-proof-label">Risk level correct on 50 other '
        'US stocks (correlation 0.78 between expected and actual move size)</div></div></div>'
    )
    st.html(
        '<div class="hm-footer"><div><b>StockInsight</b> · a final-year project: an '
        'intelligent decision-support framework for stock market monitoring.</div>'
        '<div>Data: Yahoo Finance via yfinance, completed daily sessions. Forecasts are estimates, '
        '<b>not financial advice</b>.</div></div>'
    )
