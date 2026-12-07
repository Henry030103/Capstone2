"""'My desk' page and the signed-in widgets on a stock page (see desk.py for the logic).

Only meaningful when optional accounts are switched on (accounts.py). Guests see a short
'sign in' teaser instead of the widgets.
"""

from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from src import accounts, desk, markets, on_demand, risk, universe
from src.dashboard_account import NOTICE_KEY, current_session, require_member
from src.dashboard_metrics import latest_session_summary
from src.dashboard_watchlist import get_watchlist

CACHE_KEY = "_desk_cache"
CHOICE_LABEL = {"Bullish": "Up", "Bearish": "Down", "Unchanged": "Unchanged"}


# --------------------------------------------------------------------------- cached account data

def _cache() -> dict:
    return st.session_state.setdefault(CACHE_KEY, {})


def invalidate() -> None:
    st.session_state.pop(CACHE_KEY, None)


def _notes(session: accounts.Session, fresh: bool = False) -> dict:
    cache = _cache()
    if fresh or "notes" not in cache:
        cache["notes"] = accounts.load_notes(session)
    return cache["notes"]


def _guesses(session: accounts.Session, fresh: bool = False) -> list[dict]:
    cache = _cache()
    if fresh or "guesses" not in cache:
        cache["guesses"] = accounts.load_guesses(session)
    return cache["guesses"]


def _fail(error: accounts.AccountError) -> None:
    st.session_state[NOTICE_KEY] = ("warning", error.message)
    st.error(error.message)


# --------------------------------------------------------------------------- stock-page widgets

def render_guess_card(ticker: str, result: dict) -> None:
    """'Your call' inside the direction panel: Up or Down for the next trading day."""
    if not accounts.is_enabled():
        return
    session = current_session()
    if session is None:
        st.caption("Sign in to make your own call (Up or Down) and see how you score against the model.")
        return
    target, entered = result.get("target_date"), result.get("input_date")
    if result.get("status") != "available" or not target or not entered:
        return
    try:
        mine = next((g for g in _guesses(session) if g["ticker"] == ticker and g["target_date"] == target), None)
    except accounts.AccountError as error:
        _fail(error)
        return
    st.caption("YOUR CALL")
    if mine:
        shown = CHOICE_LABEL[mine["guess"]]
        st.write(f"You called **{shown}** for {target}. The model says **{CHOICE_LABEL[result['direction']]}**. "
                 "The result is added after that session closes; see My desk.")
        return
    up, down, _ = st.columns([1, 1, 3], gap="small")
    for column, label, choice in ((up, "I think Up", "Bullish"), (down, "I think Down", "Bearish")):
        if column.button(label, key=f"guess_{choice}_{ticker}", width="stretch",
                         help="Your own guess for the next trading day's direction, saved to your account."):
            try:
                accounts.add_guess(session, ticker, entered, target, choice, result.get("direction"))
            except accounts.AccountError as error:
                _fail(error)
            else:
                invalidate()
                st.rerun()


def render_notes_panel(ticker: str) -> None:
    """Private note and alert rules for this stock (signed-in users only)."""
    if not accounts.is_enabled():
        return
    session = current_session()
    if session is None:
        return
    try:
        saved = _notes(session).get(ticker, {"note": "", "rules": {"risk_high": False, "move_pct": None}})
    except accounts.AccountError as error:
        _fail(error)
        return
    with st.expander("My notes and alerts"):
        note = st.text_area("Private note", value=saved["note"], max_chars=accounts.MAX_NOTE_CHARS,
                            key=f"desk_note_{ticker}", height=90,
                            help="Only you can see this. Do not enter personal information.")
        risk_on = st.checkbox("Alert me on My desk when the risk level is High",
                              value=saved["rules"]["risk_high"], key=f"desk_risk_{ticker}")
        move_on = st.checkbox("Alert me when a one-day move is larger than…",
                              value=saved["rules"]["move_pct"] is not None, key=f"desk_move_on_{ticker}")
        move = st.number_input("One-day move (%)", min_value=accounts.MIN_MOVE_ALERT, max_value=accounts.MAX_MOVE_ALERT,
                               value=float(saved["rules"]["move_pct"] or 5.0), step=0.5, disabled=not move_on,
                               key=f"desk_move_{ticker}")
        if st.button("Save note and alerts", key=f"desk_save_{ticker}"):
            rules = {"risk_high": risk_on, "move_pct": float(move) if move_on else None}
            try:
                if not accounts.clean_note(note) and not rules["risk_high"] and rules["move_pct"] is None:
                    accounts.delete_note(session, ticker)
                else:
                    accounts.save_note(session, ticker, note, rules)
            except accounts.AccountError as error:
                _fail(error)
            else:
                invalidate()
                st.success("Saved. Alerts show on My desk.")
        st.caption("Stored in your account. Alerts appear the next time you open My desk; nothing is emailed.")


# --------------------------------------------------------------------------- My desk page

def _entry_and_frame(ticker: str):
    """(snapshot entry, saved frame) for one stock from saved data, or (None, None). Never downloads."""
    from src import dashboard
    if not on_demand.has_data(ticker):
        return None, None
    try:
        revision = dashboard._revision(ticker)
        frame, metadata = dashboard.load_saved_monitoring(ticker, revision)
        summary = latest_session_summary(frame)
    except Exception:  # noqa: BLE001 - one unreadable stock must not break the page
        return None, None
    entry = {"date": summary["latest_date"].isoformat(), "close": summary["latest_close"],
             "change_pct": summary["change_pct"], "risk": None, "direction": None}
    try:
        entry["risk"] = risk.risk_outlook(frame)["level"]
    except Exception:  # noqa: BLE001
        pass
    try:
        from src import forecast_summary          # saved summary: avoids 2-3 s of work per stock
        result = forecast_summary.direction_summary(frame, ticker, revision, metadata.get("quality_report"))
        if result.get("status") != "unavailable":
            entry["direction"] = result.get("direction")
    except Exception:  # noqa: BLE001
        pass
    return entry, frame


def _symbol(ticker: str) -> str:
    return universe.display_symbol(ticker)


def _bullets(lines: list[str]) -> None:
    st.html("<ul class=\"md-bullets\">" + "".join(f"<li>{escape(line)}</li>" for line in lines) + "</ul>")


def render_my_desk() -> None:
    st.caption("STOCKINSIGHT / MY DESK")
    st.header("My desk")
    if not require_member("My desk"):
        return
    session = current_session()
    if session is None:
        return
    try:
        settings = accounts.load_settings(session)
        notes = _notes(session, fresh=True)
        guesses = _guesses(session, fresh=True)
    except accounts.AccountError as error:
        _fail(error)
        return

    watch = get_watchlist()
    snapshots: dict[str, dict] = {}
    frames: dict[str, pd.DataFrame] = {}
    for ticker in watch:
        entry, frame = _entry_and_frame(ticker)
        if entry:
            snapshots[ticker] = entry
            frames[ticker] = frame
    for guess in guesses:                                  # frames for open guesses on stocks not on the watchlist
        if not guess.get("actual") and guess["ticker"] not in frames:
            _, frame = _entry_and_frame(guess["ticker"])
            if frame is not None:
                frames[guess["ticker"]] = frame
    for guess_id, actual in desk.pending_resolutions(guesses, frames):
        try:
            accounts.resolve_guess(session, guess_id, actual)
        except accounts.AccountError:
            continue
        for guess in guesses:
            if guess["id"] == guess_id:
                guess["actual"] = actual
    symbols = {ticker: _symbol(ticker) for ticker in snapshots}

    with st.container(border=True, key="desk-alerts"):
        st.subheader("Alerts", anchor=False)
        alerts = desk.triggered_alerts(notes, snapshots, symbols)
        if alerts:
            _bullets(alerts)
        else:
            st.caption("No alerts right now. Set rules under 'My notes and alerts' on a stock page.")

    with st.container(border=True, key="desk-changes"):
        st.subheader("Since your last visit", anchor=False)
        if not snapshots:
            st.info("None of the stocks on your watchlist have saved data yet. Open them once to download it.")
        elif not settings["last_seen"]:
            st.info("Nothing to compare yet. Press the button below to save today's picture of your watchlist; "
                    "next time this shows what changed.")
        else:
            lines = desk.change_lines(settings["last_seen"], snapshots, symbols)
            since = settings.get("last_seen_at") or "your last visit"
            if lines:
                _bullets(lines)
            else:
                st.caption(f"Nothing has changed since {since}.")
        if snapshots and st.button("Mark all as seen", key="desk_mark_seen",
                                   help="Saves the current picture so the next visit shows only newer changes."):
            try:
                accounts.save_settings(session, last_seen=desk.to_stored_snapshot(snapshots))
            except accounts.AccountError as error:
                _fail(error)
            else:
                st.session_state[NOTICE_KEY] = ("success", "Saved. Changes will be counted from now.")
                st.rerun()

    with st.container(border=True, key="desk-scorecard"):
        st.subheader("You vs the model", anchor=False)
        card = desk.scorecard(guesses)
        columns = st.columns(4, gap="small", wrap=True)
        columns[0].metric("You were right", f"{card['you_correct']} of {card['resolved']}" if card["resolved"] else "–")
        columns[1].metric("Model was right", f"{card['model_correct']} of {card['model_compared']}"
                          if card["model_compared"] else "–")
        columns[2].metric("You beat the model", card["you_beat_model"], help="Days you were right and the model was wrong.")
        columns[3].metric("Waiting for the close", card["open"])
        if guesses:
            table = pd.DataFrame([{
                "Stock": _symbol(g["ticker"]), "Day guessed for": g["target_date"],
                "Your call": CHOICE_LABEL[g["guess"]],
                "Model said": CHOICE_LABEL.get(g["model_direction"], "–"),
                "What happened": CHOICE_LABEL.get(g["actual"], "–"), "Result": desk.result_icon(g),
            } for g in guesses[:15]])
            st.dataframe(table, hide_index=True, width="stretch")
        else:
            st.caption("No guesses yet. Open a stock and press 'I think Up' or 'I think Down' in the direction panel.")
        st.caption("Scored on adjusted daily closes: a higher close than the previous session counts as Up. Unchanged "
                   "days are not scored. This is for learning, not advice. The model's direction forecast is close to "
                   "chance, so a few days prove nothing either way.")

    with st.container(border=True, key="desk-watchlist"):
        st.subheader("Watchlist at a glance", anchor=False)
        if snapshots:
            st.dataframe(pd.DataFrame([{
                "Stock": symbols[t], "Last close": markets.market_for(t).money(e["close"]),
                "Change %": e["change_pct"], "Data up to": e["date"], "Risk": e["risk"] or "–",
                "Direction tomorrow": e["direction"] or "–",
                "My note": (notes.get(t, {}).get("note") or "")[:60],
            } for t, e in snapshots.items()]), hide_index=True, width="stretch",
                column_config={"Change %": st.column_config.NumberColumn(format="%+.2f%%")})
        else:
            st.caption("Your watchlist is empty or has no saved data yet.")
