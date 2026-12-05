"""Interface tests of the optional accounts: log in / sign up pages, member-only sections and saved settings.

The app runs for real (Streamlit's test runner); only the Supabase service is faked.
"""

import pytest
from streamlit.testing.v1 import AppTest

from fake_supabase import ANON_KEY, BASE, FakeSupabase
from src import accounts, assistant, dashboard_account
from test_dashboard import APP_PATH, run_app, synthetic_backend  # noqa: F401  (fixture re-used)


@pytest.fixture
def service(monkeypatch):
    fake = FakeSupabase()
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SUPABASE_URL", BASE)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setattr(accounts, "_http", fake)
    return fake


def html_of(app) -> str:
    return " ".join(str(e.proto.body) for e in app.get("html"))


def all_text(app) -> str:
    parts = [e.value for e in list(app.markdown) + list(app.caption) + list(app.info) + list(app.success)
             + list(app.error) + list(app.warning)]
    return " ".join(parts) + " " + html_of(app)


def open_page(app, page):
    app.query_params["page"] = page
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    return app


def sign_in(app, email="a@b.co", password="correct horse"):
    open_page(app, "login")
    app.text_input(key="account_signin_email").set_value(email)
    app.text_input(key="account_signin_password").set_value(password)
    app.button(key="account_signin_submit").click().run()
    return app


# ------------------------------------------------------------------ switched off

def test_nothing_about_accounts_appears_when_they_are_off(synthetic_backend):
    app = run_app()
    text = all_text(app)
    assert "Members only" not in text
    assert not [b for b in app.button if b.key in ("topbar_login", "topbar_signup")]
    assert any(subheader.value == "Financials" for subheader in app.subheader) is True


# ------------------------------------------------------------------ guests

def test_guest_sees_log_in_and_get_started_and_a_locked_financials_section(synthetic_backend, service):
    app = run_app()
    text = all_text(app)
    assert app.button(key="topbar_login").label == "Log in"
    assert app.button(key="topbar_signup").label == "Get started"
    assert "Financial charts is available after you sign in" in text
    assert "Members only" in text
    assert not any("Revenue to profit conversion" in m.value for m in app.markdown)
    assert not any(subheader.value == "Financials" for subheader in app.subheader)


def test_guest_still_sees_prices_forecast_and_company_info(synthetic_backend, service):
    app = run_app()
    assert 'class="md-hero"' in html_of(app) and len(app.get_by_key("prediction-panel").subheader) == 1
    assert any(s.value == "Key stats" for s in app.subheader) or "Company information" in all_text(app)


def test_guest_assistant_limit_is_lower_and_members_keep_the_full_limit(synthetic_backend, service):
    def probe():
        import streamlit as st
        from src import assistant as a
        st.session_state["probe_limit"] = a.load_settings().session_question_limit

    guest = AppTest.from_function(probe).run()
    assert guest.session_state["probe_limit"] == accounts.GUEST_SESSION_LIMIT

    member = AppTest.from_function(probe)
    member.session_state[dashboard_account.SESSION_KEY] = {
        "access_token": "t", "refresh_token": "r", "expires_at": 9e12, "user_id": "u", "email": "a@b.co"}
    member.run()
    assert member.session_state["probe_limit"] == assistant.DEFAULTS["session_question_limit"]


def test_require_member_blocks_guests_and_allows_members(synthetic_backend, service):
    def gate():
        import streamlit as st
        from src.dashboard_account import require_member
        st.session_state["allowed"] = require_member("Signal history")

    guest = AppTest.from_function(gate).run()
    assert guest.session_state["allowed"] is False and "Signal history is available after you sign in" in html_of(guest)

    member = AppTest.from_function(gate)
    member.session_state[dashboard_account.SESSION_KEY] = {
        "access_token": "t", "refresh_token": "r", "expires_at": 9e12, "user_id": "u", "email": "a@b.co"}
    member.run()
    assert member.session_state["allowed"] is True


# ------------------------------------------------------------------ signing in

def test_sign_in_unlocks_members_sections_and_shows_the_email(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    assert not app.exception
    text = all_text(app)
    assert "Signed in as" in text and "a@b.co" in text
    assert "Members only" not in text
    assert any(s.value == "Financials" for s in app.subheader)


def test_wrong_password_shows_a_clear_error_and_stays_a_guest(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app(), password="not the password")
    assert any("email or password is not correct" in e.value for e in app.error)
    assert dashboard_account.SESSION_KEY not in app.session_state
    assert app.query_params["page"] == "login"          # stays on the log in page to try again


def test_unconfirmed_account_is_told_to_confirm_the_email(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse", confirmed=False)
    app = sign_in(run_app())
    assert any("confirm your email" in e.value.lower() for e in app.error)


def test_service_outage_is_explained_without_crashing(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    service.down = True
    app = sign_in(run_app())
    assert not app.exception and any("did not answer" in e.value for e in app.error)


def test_saved_watchlist_and_preferences_are_applied_at_sign_in(synthetic_backend, service):
    user_id = service.add_user("a@b.co", "correct horse")
    service.rows[user_id] = {"watchlist": ["MSFT", "AAPL"], "preferences": {"stock": "MSFT", "period": "6M"}}
    app = sign_in(run_app())
    assert not app.exception
    assert app.query_params["watch"] == "MSFT,AAPL"
    assert app.selectbox(key="selected_stock").value == "MSFT"
    assert [r for r in app.radio if r.key == "period_MSFT"][0].value == "6M"


def test_first_sign_in_saves_the_watchlist_already_in_the_address(synthetic_backend, service):
    user_id = service.add_user("a@b.co", "correct horse")
    app = run_app()
    app.query_params["watch"] = "AAPL,NVDA"
    app.run()
    sign_in(app)
    assert service.rows[user_id]["watchlist"] == ["AAPL", "NVDA"]


def test_changing_the_watchlist_while_signed_in_saves_it_to_the_account(synthetic_backend, service):
    user_id = service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    app.button(key="watch_remove_AAPL").click().run()
    assert not app.exception
    assert "AAPL" not in service.rows[user_id]["watchlist"] and service.rows[user_id]["watchlist"]


def test_a_guest_changing_the_watchlist_saves_nothing(synthetic_backend, service):
    app = run_app()
    app.button(key="watch_remove_AAPL").click().run()
    assert not [c for c in service.calls if "/rest/v1/" in c["url"]]


def test_save_current_view_as_default(synthetic_backend, service):
    user_id = service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    app.button(key="account_save_defaults").click().run()
    saved = service.rows[user_id]["preferences"]
    assert saved["stock"] == "AAPL" and saved["market"] == "US" and saved["period"] == "1Y"
    assert any("Saved." in s.value for s in app.success)


def test_delete_saved_settings_needs_a_confirmation_tick(synthetic_backend, service):
    user_id = service.add_user("a@b.co", "correct horse")
    service.rows[user_id] = {"watchlist": ["AAPL"], "preferences": {}}
    app = sign_in(run_app())
    assert not [b for b in app.button if b.key == "account_delete_settings"]
    app.checkbox(key="account_delete_confirm").check().run()
    app.button(key="account_delete_settings").click().run()
    assert user_id not in service.rows


def test_sign_out_returns_to_guest_and_locks_members_sections(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    app.button(key="account_signout").click().run()
    assert not app.exception and dashboard_account.SESSION_KEY not in app.session_state
    assert "Members only" in all_text(app) and "Signed in as" not in all_text(app)
    assert not service.tokens


def test_an_expired_session_that_cannot_refresh_signs_the_user_out(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    session = dict(app.session_state[dashboard_account.SESSION_KEY])
    session["expires_at"] = 1.0
    app.session_state[dashboard_account.SESSION_KEY] = session
    service.refresh_tokens.clear()
    app.run()
    assert not app.exception and dashboard_account.SESSION_KEY not in app.session_state
    assert any("expired" in w.value for w in app.warning)


# ------------------------------------------------------------------ creating an account

def fill_signup(app, email="new@b.co", password="correct horse", again=None, agree=True):
    open_page(app, "signup")
    app.text_input(key="account_signup_email").set_value(email)
    app.text_input(key="account_signup_password").set_value(password)
    app.text_input(key="account_signup_again").set_value(password if again is None else again)
    if agree:
        app.checkbox(key="account_signup_agree").check()
    app.button(key="account_signup_submit").click().run()
    return app


def test_sign_up_needs_matching_passwords(synthetic_backend, service):
    app = fill_signup(run_app(), again="different one")
    assert any("do not match" in e.value for e in app.error) and "new@b.co" not in service.users


def test_sign_up_needs_the_privacy_tick(synthetic_backend, service):
    app = fill_signup(run_app(), agree=False)
    assert any("tick the box" in e.value for e in app.error) and "new@b.co" not in service.users


def test_sign_up_then_asks_to_confirm_the_email(synthetic_backend, service):
    app = fill_signup(run_app())
    assert any("confirmation email" in s.value for s in app.success)
    assert service.users["new@b.co"]["confirmed"] is False


def test_sign_up_rejects_a_short_password_before_contacting_the_service(synthetic_backend, service):
    app = fill_signup(run_app(), password="short")
    assert any("at least 8 characters" in e.value for e in app.error)
    assert not service.calls


def test_password_reset_message_is_the_same_for_any_address(synthetic_backend, service):
    app = open_page(run_app(), "reset")
    app.text_input(key="account_reset_email").set_value("nobody@example.com")
    app.button(key="account_reset_submit").click().run()
    assert any("reset link has been sent" in i.value for i in app.info)


# ------------------------------------------------------------------ safety

def test_the_password_is_never_sent_anywhere_but_the_sign_in_request_and_never_shown(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    text = all_text(app)
    assert "correct horse" not in text
    assert sum(1 for c in service.calls if c["json"] and c["json"].get("password") == "correct horse") == 1
    assert "correct horse" not in str([c for c in service.calls if "/rest/v1/" in c["url"]])


def test_a_hostile_email_is_shown_escaped(synthetic_backend, service):
    html = '<img src=x onerror=alert(1)>@evil.co'
    service.add_user(html, "correct horse")
    app = run_app()
    app.session_state[dashboard_account.SESSION_KEY] = {
        "access_token": "t", "refresh_token": "r", "expires_at": 9e12, "user_id": "u", "email": html}
    app.run()
    shown = html_of(app)
    assert "<img src=x" not in shown and "&lt;img" in shown
