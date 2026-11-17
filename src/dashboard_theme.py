"""Shared dashboard colours and a small, scoped presentation stylesheet.

Streamlit's supported theme and wrapping layouts handle the native controls.
CSS styles our own markup; the single keyed table rule hides its native export
toolbar until an intentional data-export feature has appropriate permissions.
No generated CSS class names, external fonts, images, or JavaScript are used.
"""

from html import escape

import streamlit as st


PALETTE = {
    "background": "#0b101b", "panel": "#121a28", "chart": "#0e1623",
    "border": "#28354a", "text": "#eef3fb", "muted": "#9bacbf",
    "accent": "#6aaaff", "positive": "#39c998", "negative": "#ff7c8a",
}

STYLES = """
<style>
.md-brand {display:flex;align-items:center;gap:.65rem;margin:.2rem 0 1rem;}
.md-mark {display:inline-flex;align-items:flex-end;gap:3px;height:22px;}
.md-mark span {display:block;width:4px;background:#6aaaff;border-radius:2px;}
.md-mark span:nth-child(1) {height:10px;}
.md-mark span:nth-child(2) {height:16px;}
.md-mark span:nth-child(3) {height:22px;}
.md-wordmark {font-size:1.05rem;font-weight:650;letter-spacing:-.02em;color:#eef3fb;}
.md-kicker {font-size:.72rem;font-weight:650;letter-spacing:.11em;text-transform:uppercase;color:#9bacbf;margin:0;}
.md-status-row {display:flex;align-items:center;flex-wrap:wrap;gap:.5rem 1rem;margin:0 0 .8rem;}
.md-status {display:inline-flex;align-items:center;gap:.4rem;padding:.22rem .65rem;border:1px solid #28354a;border-radius:999px;font-size:.78rem;font-weight:600;color:#c5d3e6;background:#121a28;}
.md-status.fresh {color:#7fe0b9;}
.md-status.stale {color:#ffca7a;}
.md-status.blocked {color:#ff9ba6;}
.md-meta {font-size:.82rem;line-height:1.5;color:#9bacbf;}
.md-context {color:#9bacbf;font-size:.85rem;line-height:1.55;margin:.3rem 0 .8rem;}
.st-key-history-preview [data-testid="stElementToolbar"] {display:none;}
</style>
"""


def apply_dashboard_style() -> None:
    st.html(STYLES)


def brand() -> None:
    st.html(
        '<div class="md-brand"><span class="md-mark" aria-hidden="true">'
        '<span></span><span></span><span></span></span>'
        '<span class="md-wordmark">Market desk</span></div>'
    )


def status_row(label: str, detail: str, state: str = "neutral") -> None:
    safe_state = state if state in {"fresh", "stale", "blocked"} else "neutral"
    st.html(
        f'<div class="md-status-row"><span class="md-status {safe_state}">{escape(label)}</span>'
        f'<span class="md-meta">{escape(detail)}</span></div>'
    )
