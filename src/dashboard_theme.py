"""Shared dashboard colours and a small, scoped presentation stylesheet.

Streamlit's supported theme and wrapping layouts handle the native controls.
CSS styles our own markup; the single keyed table rule hides its native export
toolbar until an intentional data-export feature has appropriate permissions.
No generated CSS class names, external fonts, images, or JavaScript are used.
"""

from html import escape

import streamlit as st


PALETTE = {
    "background": "#ffffff", "panel": "#f1f2f4", "chart": "#ffffff",
    "border": "#e1e3e6", "text": "#16171a", "muted": "#585c63",
    "accent": "#2b2e34", "positive": "#02735c", "negative": "#c4202f",
    "sidebar": "#f7f7f8", "table_header": "#f1f2f4", "sidebar_control": "#ebecee",
    "pill": "#383b42", "fresh": "#046e57", "stale": "#8a5300", "blocked": "#b3202d",
    "bar_up": "#089981", "bar_down": "#e0303e",
}

_STYLES_TEMPLATE = """
<style>
.md-brand {display:flex;align-items:center;gap:.65rem;margin:.2rem 0 1rem;}
.md-mark {display:inline-flex;align-items:flex-end;gap:3px;height:22px;}
.md-mark span {display:block;width:4px;background:@accent@;border-radius:2px;}
.md-mark span:nth-child(1) {height:10px;}
.md-mark span:nth-child(2) {height:16px;}
.md-mark span:nth-child(3) {height:22px;}
.md-wordmark {display:block;font-size:1.05rem;font-weight:650;letter-spacing:-.02em;color:@text@;}
.md-tagline {display:block;margin-top:.1rem;font-size:.72rem;line-height:1.3;color:@muted@;}
.md-brand.top {margin:0;gap:.75rem;}
.md-brand.top .md-mark {height:30px;gap:4px;}
.md-brand.top .md-mark span {width:6px;border-radius:3px;}
.md-brand.top .md-mark span:nth-child(1) {height:13px;}
.md-brand.top .md-mark span:nth-child(2) {height:21px;}
.md-brand.top .md-mark span:nth-child(3) {height:30px;}
.md-brand.top .md-wordmark {font-size:1.5rem;font-weight:800;letter-spacing:-.03em;line-height:1.1;}
.md-brand.top .md-tagline {margin-top:.15rem;font-size:.86rem;font-weight:600;color:@text@;opacity:.78;}
.st-key-topbar {padding:.1rem 0 .7rem;margin:-.6rem 0 1rem;border-bottom:1px solid @border@;}
.st-key-topbar-nav button p, .st-key-topbar-account button p {font-size:.92rem;}
.st-key-topbar-nav {gap:.15rem !important;}
.st-key-topbar-nav button {padding:.35rem .7rem;border-radius:999px;transition:background-color .15s;}
.st-key-topbar-nav button:hover {background:@panel@;}
[role="tablist"]::after {display:none !important;}
[role="tablist"] {gap:.35rem !important;padding:.15rem 0 .5rem;}
[data-testid="stTab"] {padding:.45rem 1.05rem !important;border-radius:999px;transition:background-color .15s;}
[data-testid="stTab"] p {position:relative;z-index:1;font-size:.9rem;font-weight:500;}
/* Section titles (st.subheader) sit in a soft grey band with a dark left edge, so a title is easy to tell apart from its content. */
[data-testid="stHeading"]:has(h3) [data-testid="stHeadingWithActionElements"] {background:#e8eaee;border-left:4px solid @text@;border-radius:10px;padding:.55rem .95rem;margin:.6rem 0 .5rem;}
[data-testid="stHeading"] h3 {padding:0 !important;margin:0 !important;font-size:1.1rem;line-height:1.35;}
[data-testid="stTab"][aria-selected="false"]:hover {background:@panel@;}
[data-testid="stTab"] .react-aria-SelectionIndicator {inset:0 !important;height:auto !important;width:auto !important;border-radius:999px;background:@text@ !important;z-index:0;}
[data-testid="stTab"][aria-selected="true"] p {color:#ffffff !important;font-weight:650;}
.st-key-account-menu button {border-radius:999px;background:@text@;color:#ffffff;min-height:2.4rem;font-weight:650;}
.st-key-account-menu button p {color:#ffffff;}
[class*="st-key-topbar-menu"] {display:none;}
[class*="st-key-topbar-menu"] button {border-radius:999px;}
@media (max-width:900px) {
  .st-key-topbar-nav {display:none;}
  [class*="st-key-topbar-menu"] {display:block;}
}
@media (max-width:640px) {.md-brand.top .md-tagline {display:none;}}
button:focus-visible, a:focus-visible, [role="tab"]:focus-visible, [role="switch"]:focus-visible,
input:focus-visible, textarea:focus-visible, summary:focus-visible {outline:3px solid @text@ !important;outline-offset:2px;}
[data-testid="stJson"] span, [data-testid="stJson"] div {color:@text@ !important;}
.md-value {margin:0 0 .6rem;font-size:1.5rem;font-weight:600;line-height:1.3;color:@text@;}
.md-phone-hint {display:none;margin:.2rem 0 0;font-size:.85rem;color:@muted@;}
@media (max-width:767px) {.md-phone-hint {display:block;}}
@media (max-width:640px) {
  .js-plotly-plot .modebar-container {display:none !important;}
}
.md-kicker {font-size:.72rem;font-weight:650;letter-spacing:.11em;text-transform:uppercase;color:@muted@;margin:0;}
.md-status-row {display:flex;align-items:center;flex-wrap:wrap;gap:.5rem 1rem;margin:0 0 .8rem;}
.md-status {display:inline-flex;align-items:center;gap:.4rem;padding:.22rem .65rem;border-radius:999px;font-size:.78rem;font-weight:600;color:@pill@;background:@panel@;}
.md-status.fresh {color:@fresh@;}
.md-status.stale {color:@stale@;}
.md-status.blocked {color:@blocked@;}
.md-meta {font-size:.82rem;line-height:1.5;color:@muted@;}
.md-context {color:@muted@;font-size:.85rem;line-height:1.55;margin:.3rem 0 .8rem;}
.st-key-history-preview [data-testid="stElementToolbar"], .st-key-desk-watchlist [data-testid="stElementToolbar"] {display:none;}
[data-testid="stElementToolbarButton"]:has(button[aria-label^="Download as CSV"]) {display:none;}
.md-identity {display:flex;align-items:center;gap:1rem;margin:.1rem 0 .15rem;}
.md-avatar {flex:0 0 auto;width:64px;height:64px;border-radius:50%;background:@text@;color:#ffffff;display:flex;align-items:center;justify-content:center;font-size:.9rem;font-weight:700;letter-spacing:-.02em;}
.md-avatar.logo {background-color:#ffffff;border:1px solid @border@;background-repeat:no-repeat;background-position:center;background-size:56%;}
.md-name {margin:0;padding:0;font-size:2rem;font-weight:700;letter-spacing:-.02em;line-height:1.15;color:@text@;}
.md-sub {margin:.2rem 0 0;font-size:.92rem;color:@muted@;}
.md-sub b {color:@text@;font-weight:600;}
.md-hero {padding:.6rem 0 .4rem;margin:.2rem 0 .6rem;}
.md-hero-top {display:flex;align-items:flex-end;flex-wrap:wrap;gap:.3rem 1rem;}
.md-price {font-size:3.1rem;font-weight:700;letter-spacing:-.03em;line-height:1;color:@text@;font-variant-numeric:tabular-nums;}
.md-price small {font-size:1rem;font-weight:600;color:@text@;margin-left:.35rem;letter-spacing:0;}
.md-move {font-size:1.15rem;font-weight:600;font-variant-numeric:tabular-nums;padding-bottom:.25rem;}
.md-up {color:@positive@;}
.md-down {color:@negative@;}
.md-flat {color:@muted@;}
.wi-grid {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.6rem;margin:.6rem 0 .8rem;}
@media (max-width:640px) {.wi-grid {grid-template-columns:1fr;}}
.wi-metric {padding:.8rem .95rem;border-radius:10px;background:@panel@;}
.wi-label {margin:0;font-size:.82rem;color:@muted@;}
.wi-value {margin:.15rem 0 0;font-size:1.5rem;font-weight:600;line-height:1.25;font-variant-numeric:tabular-nums;color:@text@;}
.wi-sub {margin:.1rem 0 0;font-size:.82rem;color:@muted@;}
.ws-card {margin:.4rem 0 1rem;padding:.9rem 1rem 1rem;border:1px solid @border@;border-radius:12px;background:@background@;}
.ws-title {margin:0 0 .5rem;font-size:.9rem;font-weight:650;color:@text@;}
.ws-grid {display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.6rem;margin:0 0 .7rem;}
@media (max-width:640px) {.ws-grid {grid-template-columns:1fr;}}
.ws-bar {display:flex;height:10px;border-radius:999px;overflow:hidden;margin:0 0 .7rem;}
.ws-sentence {margin:0 0 .25rem;font-size:.95rem;line-height:1.5;color:@text@;}
.wi-value.ws-mid {color:#8a5a00;}
.wi-value.md-up, .wi-sub.md-up {color:@positive@;}
.wi-value.md-down, .wi-sub.md-down {color:@negative@;}
.wi-line {margin:.2rem 0 .3rem;font-size:1rem;font-weight:500;color:@text@;}
.md-asof {margin:.5rem 0 0;font-size:.9rem;color:@muted@;}
.md-tiles {display:grid;grid-template-columns:repeat(3,1fr);gap:.5rem;margin:1.1rem 0 .2rem;}
@media (min-width:1500px) {.md-tiles {grid-template-columns:repeat(9,1fr);}}
.md-tile {padding:.7rem .5rem;border-radius:10px;background:@panel@;text-align:center;}
.md-tile-label {font-size:.85rem;font-weight:500;color:@text@;}
.md-tile-value {margin-top:.2rem;font-size:1rem;font-weight:600;font-variant-numeric:tabular-nums;}
.md-facts {display:flex;flex-wrap:wrap;gap:.3rem 1.4rem;margin:.8rem 0 0;font-size:.85rem;color:@muted@;}
.md-facts b {color:@text@;font-weight:600;font-variant-numeric:tabular-nums;}
.md-gauge {max-width:230px;margin:.1rem 0 .3rem;}
.md-gauge img {display:block;width:100%;height:auto;}
.md-glance {display:flex;flex-wrap:wrap;gap:.75rem;margin:.2rem 0 1rem;}
.md-glance-item {flex:1 1 240px;border:1px solid @border@;border-radius:12px;padding:.65rem .9rem;background:#fff;}
.md-glance-item span {display:block;font-size:.7rem;letter-spacing:.08em;color:@muted@;font-weight:600;}
.md-glance-item b {display:block;font-size:1.15rem;color:@text@;margin:.15rem 0;}
.md-glance-item em {display:block;font-style:normal;font-size:.82rem;color:@muted@;}
.md-gauge-label {margin-top:-.2rem;text-align:center;font-size:1.35rem;font-weight:700;color:@text@;}
.md-gauge-sub {margin-top:.15rem;text-align:center;font-size:.82rem;color:@muted@;font-variant-numeric:tabular-nums;}
.md-reading {display:flex;justify-content:space-between;gap:1rem;padding:.5rem 0;border-bottom:1px solid @border@;font-size:.9rem;}
.md-reading:last-child {border-bottom:none;}
.md-reading span:first-child {color:@text@;font-weight:500;}
.md-reading small {display:block;color:@muted@;font-size:.8rem;font-variant-numeric:tabular-nums;}
.md-reading b {font-weight:650;white-space:nowrap;}
.md-reading b.Bullish {color:@positive@;}
.md-reading b.Bearish {color:@negative@;}
.md-reading b.Neutral {color:@muted@;}
.md-info-grid {display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:1.1rem 1.5rem;margin:.4rem 0 .6rem;}
.md-info-label {font-size:.85rem;color:@muted@;}
.md-info-value {margin-top:.15rem;font-size:1.05rem;font-weight:600;color:@text@;font-variant-numeric:tabular-nums;overflow-wrap:anywhere;}
.md-info-value.md-na {color:@muted@;font-weight:500;}
.md-info-value a {color:@text@;text-decoration:underline;text-underline-offset:3px;}
.md-facts-card {margin:.9rem 0 .2rem;padding:1.6rem 1.4rem 1.2rem;border-radius:16px;background:@panel@;text-align:center;}
.md-facts-title {margin:0 0 .5rem;font-size:.95rem;font-weight:600;color:@text@;}
.md-facts-text {margin:0 auto;max-width:44rem;font-size:1.4rem;font-weight:700;line-height:1.4;letter-spacing:-.01em;color:@text@;}
.md-dots {display:flex;justify-content:center;gap:.4rem;margin:1rem 0 .6rem;}
.md-dot {width:7px;height:7px;border-radius:50%;background:#c3c6cc;}
.md-dot.on {background:@text@;}
.md-facts-asof {margin:0;font-size:.8rem;color:@muted@;}
.md-bullets {margin:.2rem 0 .4rem;padding-left:1.2rem;font-size:.95rem;line-height:1.7;color:@text@;}
.md-bullets li {margin:.1rem 0;}
.md-locked {margin:.6rem 0;padding:1.3rem 1.4rem;border-radius:12px;background:@panel@;}
.md-locked-title {margin:0 0 .3rem;font-size:1rem;font-weight:700;color:@text@;}
.md-locked-text {margin:0;font-size:.92rem;color:@muted@;line-height:1.5;}
.md-account-line {margin:.2rem 0 .6rem;font-size:.9rem;color:@text@;overflow-wrap:anywhere;}
.st-key-financial-charts [data-testid="stColumn"] {min-width:340px;}
.st-key-key-facts-nav [data-testid="stHorizontalBlock"] {flex-direction:row;flex-wrap:nowrap;gap:.5rem;}
.st-key-key-facts-nav [data-testid="stColumn"] {flex:0 0 auto;width:auto;min-width:0;}
.st-key-key-facts-nav [data-testid="stColumn"]:last-child {display:none;}
@media (max-width:640px) {.md-facts-text {font-size:1.1rem;}}
@media (max-width:640px) {.md-price {font-size:2.4rem;}.md-name {font-size:1.5rem;}.md-avatar {width:48px;height:48px;}}
</style>
"""

STYLES = _STYLES_TEMPLATE
for _name, _value in PALETTE.items():
    STYLES = STYLES.replace(f"@{_name}@", _value)


def apply_dashboard_style() -> None:
    st.html(STYLES)


def brand() -> None:
    st.html(
        '<div class="md-brand"><span class="md-mark" aria-hidden="true">'
        '<span></span><span></span><span></span></span>'
        '<span><span class="md-wordmark">StockInsight</span>'
        '<span class="md-tagline">Intelligent Stock Monitoring &amp; Decision Support</span></span></div>'
    )


def _tone(value: float | None) -> str:
    if value is None:
        return "na"
    return "up" if value > 0 else "down" if value < 0 else "flat"


def hero_html(price: str, currency: str, change_text: str | None, change_pct: str | None,
              tone: str, as_of: str) -> str:
    """Large price with the session change. Every dynamic string is escaped here."""
    css = {"up": "md-up", "down": "md-down"}.get(tone, "md-flat")
    move = (f'<span class="md-move {css}">{escape(change_text)} &nbsp;{escape(change_pct)}</span>'
            if change_text and change_pct else '<span class="md-move md-flat">Change unavailable</span>')
    return (
        '<div class="md-hero">'
        f'<div class="md-hero-top"><span class="md-price">{escape(price)}<small>{escape(currency)}</small></span>{move}</div>'
        f'<p class="md-asof">{escape(as_of)}</p>'
        '</div>'
    )


def tiles_html(tiles: list[tuple[str, str, str]], facts: list[tuple[str, str]]) -> str:
    """Period tiles (label, formatted value, tone up/down/flat/na) and a small facts line, escaped."""
    tile_html = "".join(
        '<div class="md-tile">'
        f'<div class="md-tile-label">{escape(label)}</div>'
        f'<div class="md-tile-value {"md-up" if t == "up" else "md-down" if t == "down" else "md-flat"}">{escape(value)}</div></div>'
        for label, value, t in tiles
    )
    fact_html = "".join(f'<span>{escape(label)} <b>{escape(value)}</b></span>' for label, value in facts)
    return f'<div class="md-tiles">{tile_html}</div><div class="md-facts">{fact_html}</div>'


def identity_html(name: str, symbol_line: str, kicker: str, badge: str = "", logo: str | None = None) -> str:
    """Round logo (or the ticker when no logo is known), company name and ticker line, escaped.

    logo must be an https URL; anything else is ignored.
    """
    if logo and logo.startswith("https://") and "'" not in logo and '"' not in logo and " " not in logo:
        avatar = (f'<div class="md-avatar logo" role="img" aria-label="{escape(name)} logo" '
                  f'style="background-image:url({escape(logo)})"></div>')
    else:
        avatar = f'<div class="md-avatar" aria-hidden="true">{escape((badge or name[:1] or "?").upper()[:5])}</div>'
    return (
        '<div class="md-identity">'
        f'{avatar}'
        f'<div><p class="md-kicker">{escape(kicker)}</p>'
        f'<h1 class="md-name">{escape(name)}</h1>'
        f'<p class="md-sub">{escape(symbol_line)}</p></div></div>'
    )


def status_row(label: str, detail: str, state: str = "neutral") -> None:
    safe_state = state if state in {"fresh", "stale", "blocked"} else "neutral"
    st.html(
        f'<div class="md-status-row"><span class="md-status {safe_state}">{escape(label)}</span>'
        f'<span class="md-meta">{escape(detail)}</span></div>'
    )


def big_value(text: str) -> None:
    """Show a headline number or word in large type without marking it as a page heading.

    Screen readers list headings as a page outline, so values such as "Low" or "1.2%"
    are plain paragraphs styled to look large.
    """
    st.markdown(f'<p class="md-value">{escape(str(text))}</p>', unsafe_allow_html=True)
