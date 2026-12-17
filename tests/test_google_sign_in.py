"""'Continue with Google' (Supabase OAuth with PKCE). Unit tests of the helpers and interface tests of
the button and the return step. The fake Supabase plays Google too; no network is used.
"""

import base64
import hashlib
from urllib.parse import parse_qs, urlsplit

import pytest

from fake_supabase import BASE
from src import accounts, dashboard_account
from test_dashboard import run_app, synthetic_backend  # noqa: F401  (fixture re-used)
from test_dashboard_account import all_text, html_of, open_page, service  # noqa: F401

APP = "https://capstone2-stockmarketdesk.streamlit.app"


@pytest.fixture
def google(service, monkeypatch):
    monkeypatch.setenv("GOOGLE_SIGN_IN", "true")
    monkeypatch.setenv("APP_URL", APP)
    accounts._google_tickets.clear()
    return service


def query_of(url: str) -> dict:
    return {k: v[0] for k, v in parse_qs(urlsplit(url).query).items()}


def google_link(app) -> str:
    body = html_of(app)
    start = body.index('class="si-google" href="') + len('class="si-google" href="')
    return body[start:body.index('"', start)].replace("&amp;", "&")


def come_back(app, query: dict):
    """The browser returns to the app's address with Supabase's query (a new run of the app)."""
    for key in list(app.query_params):
        del app.query_params[key]
    for key, value in query.items():
        app.query_params[key] = value
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    return app


# ------------------------------------------------------------------ helpers in accounts.py

def test_switch_needs_accounts_and_the_google_setting(service, monkeypatch):
    assert not accounts.google_enabled()
    monkeypatch.setenv("GOOGLE_SIGN_IN", "true")
    assert accounts.google_enabled()
    monkeypatch.setenv("AUTH_ENABLED", "false")
    assert not accounts.google_enabled()


def test_sign_in_address_sends_only_the_fingerprint(google):
    url, ticket = accounts.google_sign_in_url(APP + "/some/page?x=1")
    assert url.startswith(f"{BASE}/auth/v1/authorize?")
    query = query_of(url)
    assert query["provider"] == "google" and query["code_challenge_method"] == "s256"
    assert query["redirect_to"] == f"{APP}/?gs={ticket}"                 # back to the site root, nothing else
    verifier = accounts._google_tickets[ticket][0]
    assert verifier not in url                                            # the secret never leaves the server
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    assert query["code_challenge"] == expected


@pytest.mark.parametrize("address", ["", "javascript:alert(1)", "http://evil.example.com", "ftp://x.y"])
def test_odd_return_addresses_are_refused(google, address):
    with pytest.raises(accounts.AccountError):
        accounts.google_sign_in_url(address)


def test_local_address_is_allowed_for_development(google):
    url, ticket = accounts.google_sign_in_url("http://localhost:8501")
    assert query_of(url)["redirect_to"] == f"http://localhost:8501/?gs={ticket}"


def test_code_is_exchanged_for_a_session(google):
    url, _ = accounts.google_sign_in_url(APP)
    back = google.google_return(url, "member@gmail.com")
    session = accounts.finish_google_sign_in(back["code"], back["gs"])
    assert session.email == "member@gmail.com" and session.access_token in google.tokens
    sent = google.calls[-1]
    assert sent["params"] == {"grant_type": "pkce"} and set(sent["json"]) == {"auth_code", "code_verifier"}


def test_ticket_works_once(google):
    url, _ = accounts.google_sign_in_url(APP)
    back = google.google_return(url, "member@gmail.com")
    accounts.finish_google_sign_in(back["code"], back["gs"])
    with pytest.raises(accounts.AccountError) as error:
        accounts.finish_google_sign_in(back["code"], back["gs"])
    assert error.value.code == "google_expired"


def test_old_ticket_has_expired(google):
    url, _ = accounts.google_sign_in_url(APP, now=1000.0)
    back = google.google_return(url, "member@gmail.com")
    with pytest.raises(accounts.AccountError) as error:
        accounts.finish_google_sign_in(back["code"], back["gs"], now=1000.0 + accounts.GOOGLE_TICKET_SECONDS + 1)
    assert error.value.code == "google_expired"


def test_unknown_ticket_or_wrong_verifier_is_refused(google):
    url, _ = accounts.google_sign_in_url(APP)
    back = google.google_return(url, "member@gmail.com")
    with pytest.raises(accounts.AccountError):
        accounts.finish_google_sign_in(back["code"], "made-up-ticket")
    other_url, other_ticket = accounts.google_sign_in_url(APP)              # a real ticket, but not this code's
    with pytest.raises(accounts.AccountError):
        accounts.finish_google_sign_in(back["code"], other_ticket)


def test_ticket_store_stays_bounded(google, monkeypatch):
    monkeypatch.setattr(accounts, "GOOGLE_MAX_TICKETS", 5)
    for _ in range(20):
        accounts.google_sign_in_url(APP)
    assert len(accounts._google_tickets) <= 5


# ------------------------------------------------------------------ the pages

def test_no_button_until_google_is_switched_on(synthetic_backend, service):
    app = open_page(run_app(), "login")
    assert 'class="si-google"' not in html_of(app) and "Continue with Google" not in html_of(app)


def test_login_and_signup_pages_show_the_button(synthetic_backend, google):
    app = open_page(run_app(), "login")
    assert "Continue with Google" in html_of(app) and 'target="_blank"' in html_of(app)
    assert google_link(app).startswith(f"{BASE}/auth/v1/authorize?")
    assert "account_signin_email" in {t.key for t in app.text_input}       # email sign-in is still there
    app = open_page(run_app(), "signup")
    assert "Sign up with Google" in html_of(app)


def test_same_link_is_reused_on_reruns(synthetic_backend, google):
    app = open_page(run_app(), "login")
    first = google_link(app)
    app.run()
    assert google_link(app) == first and len(accounts._google_tickets) == 1


def test_coming_back_from_google_signs_in(synthetic_backend, google):
    app = open_page(run_app(), "login")
    back = google.google_return(google_link(app), "member@gmail.com")
    come_back(app, back)
    assert dashboard_account.SESSION_KEY in app.session_state
    assert "Signed in as member@gmail.com." in all_text(app)
    for name in ("code", "gs", "page"):
        assert name not in app.query_params                                # the one-time code is cleared away


def test_cancelled_google_sign_in_returns_to_login(synthetic_backend, google):
    app = open_page(run_app(), "login")
    ticket = query_of(query_of(google_link(app))["redirect_to"])["gs"]
    come_back(app, {"gs": ticket, "error": "access_denied", "error_description": "user cancelled"})
    assert dashboard_account.SESSION_KEY not in app.session_state
    assert app.query_params["page"] == "login"
    assert "cancelled or refused" in all_text(app)


def test_replayed_return_link_does_not_sign_in(synthetic_backend, google):
    app = open_page(run_app(), "login")
    back = google.google_return(google_link(app), "member@gmail.com")
    accounts.finish_google_sign_in(back["code"], back["gs"])              # someone already used it
    come_back(app, back)
    assert dashboard_account.SESSION_KEY not in app.session_state
    assert "expired" in all_text(app)
