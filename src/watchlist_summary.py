"""One-glance risk summary shown above the Watchlist table.

It only counts risk levels the Watchlist has already worked out for each stock; it adds no data and no model.
The wording describes the size of daily price moves, never their direction.
"""
from __future__ import annotations

from html import escape

LEVELS = ("Low", "Medium", "High")
LEVEL_CLASS = {"Low": "md-up", "Medium": "ws-mid", "High": "md-down"}
LEVEL_COLOUR = {"Low": "#02735c", "Medium": "#d9a441", "High": "#d9534f"}   # bar segments (not text)
NOTE = "Risk levels describe how much prices move in a day, not which way. Not investment advice."


def summarise(entries: list[tuple[str, str | None, float | None]]) -> dict | None:
    """``entries`` are (stock label, risk level, expected daily move in %) for every stock on the Watchlist.

    A stock with no level (not downloaded yet, or the risk outlook unavailable) is left out of the counts.
    Returns None when no stock has a level, so the page shows no card at all.
    """
    counted = [(label, level, move) for label, level, move in entries if level in LEVELS]
    if not counted:
        return None
    counts = {level: sum(1 for _, lvl, _ in counted if lvl == level) for level in LEVELS}
    total = len(counted)
    top_label, top_level, top_move = max(counted, key=lambda item: (item[2] or 0.0))
    left_out = len(entries) - total

    if total == 1:
        move = f" (about {top_move:.1f}% a day)" if top_move is not None else ""
        sentence = f"{top_label} has {top_level.lower()} risk{move}."
    elif counts["High"] == total:
        sentence = "All of your stocks are high risk. A calmer stock would balance this."
    elif counts["Low"] == total:
        sentence = "All of your stocks are on the calmer side."
    elif counts["Medium"] == total:
        sentence = "All of your stocks have medium risk."
    else:
        if counts["Low"] * 2 > total:
            sentence = "Most of your stocks are on the calmer side."
        elif counts["High"] * 2 > total:
            sentence = "Most of your stocks are on the more volatile side."
        else:
            sentence = "Your stocks are a mix of calmer and more volatile ones."
        if top_level in ("Medium", "High") and top_move is not None:
            sentence += f" The most volatile is {top_label} ({top_level}, about {top_move:.1f}% a day)."
    return {"counts": counts, "total": total, "left_out": left_out, "sentence": sentence}


def _stocks(count: int) -> str:
    return f"{count} stock" if count == 1 else f"{count} stocks"


def summary_html(summary: dict) -> str:
    """The card: three counts, a proportion bar and one plain sentence (every string escaped)."""
    counts = summary["counts"]
    tiles = "".join(
        f'<div class="wi-metric"><p class="wi-label">{level} risk</p>'
        f'<p class="wi-value {LEVEL_CLASS[level]}">{_stocks(counts[level])}</p></div>'
        for level in LEVELS)
    segments = "".join(
        f'<div style="flex:{counts[level]};background:{LEVEL_COLOUR[level]};"></div>'
        for level in LEVELS if counts[level])
    bar_label = ", ".join(f"{counts[level]} {level.lower()}" for level in LEVELS if counts[level])
    left_out = ""
    if summary["left_out"]:
        left_out = (f" {_stocks(summary['left_out'])} without a risk level yet "
                    f"{'is' if summary['left_out'] == 1 else 'are'} not counted.")
    return (
        '<div class="ws-card"><p class="ws-title">Your watchlist at a glance</p>'
        f'<div class="ws-grid">{tiles}</div>'
        f'<div class="ws-bar" role="img" aria-label="Risk levels: {escape(bar_label)}">{segments}</div>'
        f'<p class="ws-sentence">{escape(summary["sentence"])}</p>'
        f'<p class="wi-sub">{escape(NOTE + left_out)}</p></div>')
