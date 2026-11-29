"""Sidebar account panel and member-only helpers (see accounts.py; off unless configured).

The panel never shows anything when accounts are not switched on. A signed-in visitor's tokens
live only in their own Streamlit session; refreshing the browser tab signs them out (by design:
nothing secret is placed in the page address or in a cookie).
"""

from __future__ import annotations

from html import escape

import streamlit as st

from src import accounts, markets, universe

SESSION_KEY = "_account_session"
PENDING_KEY = "_account_pending"
NOTICE_KEY = "_account_notice"
PRIVACY_NOTE = ("Your email address and saved watchlist and preferences are stored for this account. "
                "See the data use and privacy statement.")


# --------------------------------------------------------------------------- session state

def current_session() -> accounts.Session | None:
    data = st.session_state.get(SESSION_KEY)
    if not data:
        return None
    try:
        session = accounts.Session.from_dict(data)
        renewed = accounts.fresh(session)
    except (accounts.AccountError, KeyError, ValueError, TypeError):
        st.session_state.pop(SESSION_KEY, None)
        st.session_state[NOTICE_KEY] = ("warning", "Your sign-in expired. Please sign in again.")
        return None
    if renewed is not session:
        st.session_state[SESSION_KEY] = renewed.to_dict()
    return renewed


def is_member() -> bool:
    return current_session() is not None


def is_guest() -> bool:
    """True only when accounts are on and nobody is signed in."""
    return accounts.is_enabled() and not st.session_state.get(SESSION_KEY)


def require_member(feature: str) -> bool:
    """True when the feature may be shown. Otherwise draws a 'sign in' card and returns False."""
    if not accounts.is_enabled() or is_member():
        return True
    st.html(
        '<div class="md-locked"><p class="md-locked-title">Members only</p>'
        f'<p class="md-locked-text">{escape(feature)} is available after you sign in. Open <b>Account</b> in the '
        'sidebar to sign in or create a free account.</p></div>'
    )
    return False


# --------------------------------------------------------------------------- applying saved data

def apply_saved(data: dict) -> None:
    """Put a user's saved watchlist and preferences into this session (before widgets are drawn)."""
    watchlist = accounts.clean_watchlist(data.get("watchlist"))
    if watchlist:
        st.query_params["watch"] = ",".join(watchlist)
    prefs = accounts.clean_preferences(data.get("preferences"))
    stock = prefs.get("stock")
    if stock:
        bursa = markets.is_bursa(stock)
        st.session_state["market"] = "MY" if bursa else "US"
        st.session_state["selected_stock"] = stock
        if bursa:
            st.session_state["bursa_filter"] = universe.BURSA_FILTERS[1]
        else:
            st.session_state["exchange_filter"] = "All US exchanges"
        st.session_state["main_view"] = "Stock"
    elif prefs.get("market"):
        st.session_state["market"] = prefs["market"]
    if prefs.get("period"):
        st.session_state["_pref_period"] = prefs["period"]
    if prefs.get("view"):
        st.session_state["_pref_view"] = prefs["view"]


def sync_watchlist(items: list[str]) -> None:
    """Save the watchlist to the signed-in user's account (no-op for guests or when accounts are off)."""
    session = current_session()
    if session is None:
        return
    try:
        accounts.save_settings(session, watchlist=items)
    except accounts.AccountError as error:
        st.session_state[NOTICE_KEY] = ("warning", f"Your watchlist could not be saved to your account: {error.message}")


def _current_preferences() -> dict:
    stock = st.session_state.get("selected_stock")
    return accounts.clean_preferences({
        "market": st.session_state.get("market"), "stock": stock,
        "period": st.session_state.get(f"period_{stock}"), "view": st.session_state.get(f"chart_view_{stock}"),
    })


# --------------------------------------------------------------------------- actions

def _finish_sign_in(session: accounts.Session) -> None:
    st.session_state[SESSION_KEY] = session.to_dict()
    try:
        saved = accounts.load_settings(session)
    except accounts.AccountError as error:
        saved = {"watchlist": [], "preferences": {}}
        st.session_state[NOTICE_KEY] = ("warning", f"Signed in, but your saved settings could not be loaded: {error.message}")
    else:
        st.session_state[NOTICE_KEY] = ("success", "Signed in.")
        if not saved["watchlist"] and st.query_params.get("watch"):
            # first sign-in: keep the watchlist already in this page's address by saving it to the account
            raw = str(st.query_params.get("watch"))
            try:
                accounts.save_settings(session, watchlist=raw.split(","))
            except accounts.AccountError:
                pass
    st.session_state[PENDING_KEY] = saved
    st.rerun()


def _sign_out(session: accounts.Session) -> None:
    accounts.sign_out(session)
    for key in (SESSION_KEY, PENDING_KEY, "_pref_period", "_pref_view", "_desk_cache"):
        st.session_state.pop(key, None)
    st.session_state[NOTICE_KEY] = ("info", "Signed out.")
    st.rerun()


def _show(kind: str, text: str) -> None:
    {"success": st.success, "warning": st.warning, "error": st.error}.get(kind, st.info)(text)


# --------------------------------------------------------------------------- panel

def _signed_out_forms() -> None:
    sign_in_tab, sign_up_tab, reset_tab = st.tabs(["Sign in", "Create account", "Reset"])
    with sign_in_tab:
        with st.form("account_signin_form"):
            email = st.text_input("Email", key="account_signin_email", autocomplete="email")
            password = st.text_input("Password", type="password", key="account_signin_password",
                                     autocomplete="current-password")
            submitted = st.form_submit_button("Sign in", key="account_signin_submit", width="stretch")
        if submitted:
            try:
                session = accounts.sign_in(email, password)
            except accounts.AccountError as error:
                st.error(error.message)
            else:
                _finish_sign_in(session)
    with sign_up_tab:
        with st.form("account_signup_form"):
            email = st.text_input("Email", key="account_signup_email", autocomplete="email")
            password = st.text_input(f"Password (at least {accounts.MIN_PASSWORD} characters)", type="password",
                                     key="account_signup_password", autocomplete="new-password")
            again = st.text_input("Repeat password", type="password", key="account_signup_again",
                                  autocomplete="new-password")
            agreed = st.checkbox(PRIVACY_NOTE, key="account_signup_agree")
            submitted = st.form_submit_button("Create account", key="account_signup_submit", width="stretch")
        if submitted:
            if password != again:
                st.error("The two passwords do not match.")
            elif not agreed:
                st.error("Please tick the box to confirm you have read how your data is used.")
            else:
                try:
                    result = accounts.sign_up(email, password)
                except accounts.AccountError as error:
                    st.error(error.message)
                else:
                    if result["status"] == "signed_in":
                        _finish_sign_in(result["session"])
                    else:
                        st.success("Account created. Check your inbox for a confirmation email, confirm it, "
                                   "then sign in.")
    with reset_tab:
        with st.form("account_reset_form"):
            email = st.text_input("Email", key="account_reset_email", autocomplete="email")
            submitted = st.form_submit_button("Email me a reset link", key="account_reset_submit", width="stretch")
        if submitted:
            try:
                accounts.reset_password(email)
            except accounts.AccountError as error:
                st.error(error.message)
            else:
                st.info("If that address has an account, a reset link has been sent.")


def _signed_in_controls(session: accounts.Session) -> None:
    st.html(f'<p class="md-account-line">Signed in as <b>{escape(session.email)}</b></p>')
    if st.button("Save current view as my default", key="account_save_defaults", width="stretch",
                 help="Remembers the market, stock, chart period and chart view you are using now."):
        try:
            accounts.save_settings(session, preferences=_current_preferences())
        except accounts.AccountError as error:
            st.error(error.message)
        else:
            st.success("Saved. They are applied the next time you sign in.")
    if st.button("Sign out", key="account_signout", width="stretch"):
        _sign_out(session)
    with st.expander("Delete my saved settings"):
        st.caption("Removes your saved watchlist and preferences from this app. Your sign-in itself is kept; "
                   "ask the project owner to delete the account completely.")
        if st.checkbox("I understand", key="account_delete_confirm") and st.button(
                "Delete saved settings", key="account_delete_settings"):
            try:
                accounts.delete_settings(session)
            except accounts.AccountError as error:
                st.error(error.message)
            else:
                st.success("Your saved settings were deleted.")


def render_account_panel() -> None:
    """Call inside the sidebar before any stock widget is drawn."""
    if not accounts.is_enabled():
        return
    pending = st.session_state.pop(PENDING_KEY, None)
    if pending:
        apply_saved(pending)
    session = current_session()                 # first: it may leave a notice (for example 'sign-in expired')
    notice = st.session_state.pop(NOTICE_KEY, None)
    with st.container(key="account-panel"):
        st.markdown("**Account**")
        if notice:
            _show(*notice)
        if session is not None:
            _signed_in_controls(session)
        else:
            st.caption("Optional. Sign in to save your watchlist across devices, unlock Signal history and "
                       "financial charts, get more assistant questions, and use My desk: alerts, what changed since "
                       "your last visit, and a scorecard of your own Up or Down calls against the model.")
            with st.expander("Sign in or create an account"):
                _signed_out_forms()
    st.divider()
