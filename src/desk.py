"""Pure logic for the signed-in 'My desk' page: what changed, alerts, guess results and the scorecard.

No Streamlit, no network, no file access. Everything works on plain dictionaries so it can be
tested exactly. Nothing here predicts or recommends anything: it compares what the dashboard
showed last time with what it shows now, applies the user's own alert rules, and scores the
user's own guesses against the real outcome.

A snapshot is {ticker: {'date': 'YYYY-MM-DD', 'close': float, 'risk': 'Low|Medium|High',
'direction': 'Bullish|Bearish', 'change_pct': float}} (change_pct is only used for alerts and is
not stored in the account).
"""

from __future__ import annotations

import math

import pandas as pd


def _num(value) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _pct(old, new) -> float | None:
    old, new = _num(old), _num(new)
    if old is None or new is None or old <= 0:
        return None
    return (new / old - 1) * 100.0


# --------------------------------------------------------------------------- what changed

def change_lines(previous: dict, current: dict, symbols: dict | None = None) -> list[str]:
    """One sentence per stock that changed since the stored snapshot, plus any newly added stocks."""
    symbols = symbols or {}
    lines, added = [], []
    for ticker, now in current.items():
        label = symbols.get(ticker, ticker)
        before = previous.get(ticker)
        if not before:
            added.append(label)
            continue
        parts = []
        moved = _pct(before.get("close"), now.get("close"))
        if moved is not None and before.get("date") != now.get("date"):
            word = "up" if moved > 0 else "down" if moved < 0 else "unchanged"
            amount = "" if word == "unchanged" else f" {abs(moved):.1f}%"
            parts.append(f"closed {word}{amount} since {before.get('date') or 'your last visit'}")
        if before.get("risk") and now.get("risk") and before["risk"] != now["risk"]:
            parts.append(f"risk level went {before['risk']} → {now['risk']}")
        if before.get("direction") and now.get("direction") and before["direction"] != now["direction"]:
            parts.append(f"next-day direction forecast changed {before['direction']} → {now['direction']}")
        if parts:
            lines.append(f"{label}: " + "; ".join(parts) + ".")
    if added:
        lines.append("New on your watchlist since your last visit: " + ", ".join(added) + ".")
    return lines


def to_stored_snapshot(current: dict) -> dict:
    """The part of a snapshot kept in the account (change_pct is not stored)."""
    return {ticker: {key: item.get(key) for key in ("date", "close", "risk", "direction")}
            for ticker, item in current.items()}


# --------------------------------------------------------------------------- alerts

def triggered_alerts(notes: dict, current: dict, symbols: dict | None = None) -> list[str]:
    """Alerts from the user's own rules. Only stocks on the watchlist (present in current) are checked."""
    symbols = symbols or {}
    alerts = []
    for ticker, now in current.items():
        rules = (notes.get(ticker) or {}).get("rules") or {}
        label = symbols.get(ticker, ticker)
        if rules.get("risk_high") and now.get("risk") == "High":
            alerts.append(f"{label}: the risk level is High.")
        limit, move = _num(rules.get("move_pct")), _num(now.get("change_pct"))
        if limit is not None and move is not None and abs(move) >= limit:
            alerts.append(f"{label}: moved {move:+.1f}% in the latest session (your alert is at {limit:g}%).")
    return alerts


# --------------------------------------------------------------------------- guesses

def actual_direction(frame: pd.DataFrame, input_date: str, target_date: str) -> str | None:
    """Bullish / Bearish / Unchanged from the saved adjusted closes, or None when either day is not saved."""
    if frame is None or frame.empty or not {"Date", "Close"}.issubset(frame.columns):
        return None
    dates = pd.to_datetime(frame["Date"], errors="coerce").dt.strftime("%Y-%m-%d")
    closes = pd.to_numeric(frame["Close"], errors="coerce")
    start = closes[dates == input_date]
    end = closes[dates == target_date]
    if start.empty or end.empty:
        return None
    first, last = _num(start.iloc[-1]), _num(end.iloc[-1])
    if first is None or last is None:
        return None
    return "Bullish" if last > first else "Bearish" if last < first else "Unchanged"


def pending_resolutions(guesses: list[dict], frames: dict[str, pd.DataFrame]) -> list[tuple[object, str]]:
    """[(guess id, actual)] for unresolved guesses whose target day is now in the saved data."""
    result = []
    for guess in guesses:
        if guess.get("actual") or guess.get("id") is None:
            continue
        actual = actual_direction(frames.get(guess["ticker"]), guess["input_date"], guess["target_date"])
        if actual:
            result.append((guess["id"], actual))
    return result


def scorecard(guesses: list[dict]) -> dict:
    """Totals over resolved guesses. 'Unchanged' days are excluded (nobody was right or wrong)."""
    scored = [g for g in guesses if g.get("actual") in ("Bullish", "Bearish")]
    you = sum(1 for g in scored if g["guess"] == g["actual"])
    with_model = [g for g in scored if g.get("model_direction")]
    model = sum(1 for g in with_model if g["model_direction"] == g["actual"])
    return {
        "resolved": len(scored), "you_correct": you,
        "model_compared": len(with_model), "model_correct": model,
        "you_beat_model": sum(1 for g in with_model if g["guess"] == g["actual"] != g["model_direction"]),
        "model_beat_you": sum(1 for g in with_model if g["model_direction"] == g["actual"] != g["guess"]),
        "open": sum(1 for g in guesses if not g.get("actual")),
        "unchanged": sum(1 for g in guesses if g.get("actual") == "Unchanged"),
    }


def result_icon(guess: dict) -> str:
    actual = guess.get("actual")
    if not actual:
        return "Waiting for the close"
    if actual == "Unchanged":
        return "Unchanged: not scored"
    return "You were right" if guess["guess"] == actual else "You were wrong"
