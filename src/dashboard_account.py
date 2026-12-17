"""Account forms, the profile menu and member-only helpers (see accounts.py; off unless configured).

The full-page Log in / Sign up screen and the top bar live in dashboard_auth.py. Nothing here shows anything when accounts are not switched on. A signed-in visitor's tokens
live only in their own Streamlit session; refreshing the browser tab signs them out (by design:
nothing secret is placed in the page address or in a cookie).
"""

from __future__ import annotations

from html import escape

import base64
import time

import streamlit as st

from src import accounts, markets, universe

SESSION_KEY = "_account_session"
PENDING_KEY = "_account_pending"
NOTICE_KEY = "_account_notice"
GOOGLE_KEY = "_google_link"
GOOGLE_PARAMS = ("code", "gs", "error", "error_code", "error_description")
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
        f'<p class="md-locked-text">{escape(feature)} is available after you sign in. Use <b>Log in</b> at the top '
        'right to sign in, or <b>Get started</b> to create a free account.</p></div>'
    )
    return False


# --------------------------------------------------------------------------- applying saved data

def choose_stock(stock: str) -> None:
    """Select a stock in the sidebar controls (call before they are drawn, or from a callback)."""
    bursa = markets.is_bursa(stock)
    st.session_state["market"] = "MY" if bursa else "US"
    st.session_state["selected_stock"] = stock
    if bursa:
        st.session_state["bursa_filter"] = universe.BURSA_FILTERS[1]
    else:
        st.session_state["exchange_filter"] = "All US exchanges"


def apply_saved(data: dict) -> None:
    """Put a user's saved watchlist and preferences into this session (before widgets are drawn)."""
    watchlist = accounts.clean_watchlist(data.get("watchlist"))
    if watchlist:
        st.query_params["watch"] = ",".join(watchlist)
    prefs = accounts.clean_preferences(data.get("preferences"))
    stock = prefs.get("stock")
    if stock:
        choose_stock(stock)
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
        st.session_state[NOTICE_KEY] = ("success", f"Signed in as {session.email}.")
        if not saved["watchlist"] and st.query_params.get("watch"):
            # first sign-in: keep the watchlist already in this page's address by saving it to the account
            raw = str(st.query_params.get("watch"))
            try:
                accounts.save_settings(session, watchlist=raw.split(","))
            except accounts.AccountError:
                pass
    st.session_state[PENDING_KEY] = saved
    st.query_params.pop("page", None)            # leave the account page for the dashboard
    st.rerun()


def _sign_out(session: accounts.Session) -> None:
    accounts.sign_out(session)
    for key in (SESSION_KEY, PENDING_KEY, "_pref_period", "_pref_view", "_desk_cache"):
        st.session_state.pop(key, None)
    st.session_state[NOTICE_KEY] = ("info", "Signed out.")
    st.rerun()


def _show(kind: str, text: str) -> None:
    {"success": st.success, "warning": st.warning, "error": st.error}.get(kind, st.info)(text)


# --------------------------------------------------------------------------- forms (account page)

def show_pending_notice() -> None:
    notice = st.session_state.pop(NOTICE_KEY, None)
    if notice:
        _show(*notice)


_GOOGLE_G = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
    '<path fill="#EA4335" d="M24 9.5c3.54 0 6.71 1.22 9.21 3.6l6.85-6.85C35.9 2.38 30.47 0 24 0 14.62 0 6.51 5.38 '
    '2.56 13.22l7.98 6.19C12.43 13.72 17.74 9.5 24 9.5z"/>'
    '<path fill="#4285F4" d="M46.98 24.55c0-1.57-.15-3.09-.38-4.55H24v9.02h12.94c-.58 2.96-2.26 5.48-4.78 '
    '7.18l7.73 6c4.51-4.18 7.09-10.36 7.09-17.65z"/>'
    '<path fill="#FBBC05" d="M10.53 28.59c-.48-1.45-.76-2.99-.76-4.59s.27-3.14.76-4.59l-7.98-6.19C.92 16.46 0 '
    '20.12 0 24c0 3.88.92 7.54 2.56 10.78l7.97-6.19z"/>'
    '<path fill="#34A853" d="M24 48c6.48 0 11.93-2.13 15.89-5.81l-7.73-6c-2.15 1.45-4.92 2.3-8.16 2.3-6.26 '
    '0-11.57-4.22-13.47-9.91l-7.98 6.19C6.51 42.62 14.62 48 24 48z"/></svg>'
)
GOOGLE_ICON = "data:image/svg+xml;base64," + base64.b64encode(_GOOGLE_G.encode()).decode()


def _google_link() -> str | None:
    """The Google address for this visitor, made once and reused until it is close to expiring."""
    saved = st.session_state.get(GOOGLE_KEY)
    if saved and saved["until"] > time.time() + 60:
        return saved["url"]
    app_address = str(accounts._secret("APP_URL") or st.context.url or "")
    try:
        url, _ticket = accounts.google_sign_in_url(app_address)
    except accounts.AccountError:
        return None
    st.session_state[GOOGLE_KEY] = {"url": url, "until": time.time() + accounts.GOOGLE_TICKET_SECONDS}
    return url


def google_button(label: str = "Continue with Google") -> None:
    """A full-width 'Continue with Google' link and an 'or' divider (only when Google is switched on).

    It is a plain link that opens in a NEW tab: on Streamlit Cloud the app sits inside a frame that
    cannot be taken over, and Google refuses to load inside a frame (it shows a 403 page)."""
    if not accounts.google_enabled():
        return
    url = _google_link()
    if not url:
        return
    st.html(
        f'<a class="si-google" href="{escape(url)}" target="_blank" rel="noopener noreferrer">'
        f'<img src="{GOOGLE_ICON}" alt="" width="18" height="18"><span>{escape(label)}</span></a>'
        '<div class="si-or"><span>or</span></div>'
    )


def finish_google_return() -> None:
    """Call early on every run: completes a Google sign-in when the visitor comes back with ?code=."""
    params = {name: str(st.query_params.get(name, "")) for name in GOOGLE_PARAMS}
    if not params["gs"]:
        return
    for name in GOOGLE_PARAMS:                       # never leave the one-time code in the address
        st.query_params.pop(name, None)
    st.session_state.pop(GOOGLE_KEY, None)
    if params["error"] or params["error_description"]:
        st.session_state[NOTICE_KEY] = ("error", "Google sign-in was cancelled or refused. Please try again.")
        st.query_params["page"] = "login"
        return
    try:
        session = accounts.finish_google_sign_in(params["code"], params["gs"])
    except accounts.AccountError as error:
        st.session_state[NOTICE_KEY] = ("error", error.message)
        st.query_params["page"] = "login"
        return
    _finish_sign_in(session)


def sign_in_form() -> None:
    with st.form("account_signin_form", border=False):
        email = st.text_input("Email", key="account_signin_email", autocomplete="email",
                              placeholder="name@example.com")
        password = st.text_input("Password", type="password", key="account_signin_password",
                                 autocomplete="current-password")
        submitted = st.form_submit_button("Log in", key="account_signin_submit", type="primary", width="stretch")
    if submitted:
        try:
            session = accounts.sign_in(email, password)
        except accounts.AccountError as error:
            st.error(error.message)
        else:
            _finish_sign_in(session)


def sign_up_form(on_done=None) -> None:
    with st.form("account_signup_form", border=False):
        email = st.text_input("Email", key="account_signup_email", autocomplete="email",
                              placeholder="name@example.com")
        password = st.text_input(f"Password (at least {accounts.MIN_PASSWORD} characters)", type="password",
                                 key="account_signup_password", autocomplete="new-password")
        again = st.text_input("Repeat password", type="password", key="account_signup_again",
                              autocomplete="new-password")
        agreed = st.checkbox(PRIVACY_NOTE, key="account_signup_agree")
        submitted = st.form_submit_button("Create account", key="account_signup_submit", type="primary",
                                          width="stretch")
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
                               "then log in.")
                    if on_done:
                        on_done()


def reset_form() -> None:
    with st.form("account_reset_form", border=False):
        email = st.text_input("Email", key="account_reset_email", autocomplete="email",
                              placeholder="name@example.com")
        submitted = st.form_submit_button("Email me a reset link", key="account_reset_submit", type="primary",
                                          width="stretch")
    if submitted:
        try:
            accounts.reset_password(email)
        except accounts.AccountError as error:
            st.error(error.message)
        else:
            st.info("If that address has an account, a reset link has been sent.")


# --------------------------------------------------------------------------- profile menu (top bar)

def signed_in_menu(session: accounts.Session, go_view=None) -> None:
    st.html(f'<p class="md-account-line">Signed in as <b>{escape(session.email)}</b></p>')
    if go_view is not None:
        st.button("My desk", key="menu_desk", icon=":material/dashboard:", type="tertiary",
                  on_click=go_view, args=("My desk",))
        st.button("Watchlist", key="menu_watchlist", icon=":material/star:", type="tertiary",
                  on_click=go_view, args=("Watchlist",))
    st.divider()
    if st.button("Save current view as my default", key="account_save_defaults", width="stretch",
                 icon=":material/bookmark:",
                 help="Remembers the market, stock, chart period and chart view you are using now."):
        try:
            accounts.save_settings(session, preferences=_current_preferences())
        except accounts.AccountError as error:
            st.error(error.message)
        else:
            st.success("Saved. They are applied the next time you sign in.")
    if st.button("Sign out", key="account_signout", width="stretch", icon=":material/logout:"):
        _sign_out(session)
    st.caption("Delete my saved settings: removes your saved watchlist and preferences. Your sign-in itself is "
               "kept; ask the project owner to delete the account completely.")
    if st.checkbox("I understand", key="account_delete_confirm") and st.button(
            "Delete saved settings", key="account_delete_settings"):
        try:
            accounts.delete_settings(session)
        except accounts.AccountError as error:
            st.error(error.message)
        else:
            st.success("Your saved settings were deleted.")


def prepare_account() -> None:
    """Call before any widget is drawn: applies settings loaded at sign-in and checks the session."""
    if not accounts.is_enabled():
        return
    finish_google_return()            # back from Google with ?code=: sign in (reruns on success)
    pending = st.session_state.pop(PENDING_KEY, None)
    if pending:
        apply_saved(pending)
    current_session()                 # may leave a notice (for example 'sign-in expired')
