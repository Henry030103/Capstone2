"""Interface tests of the top bar and the full-page Log in / Sign up / Reset screen.

Real app, fake Supabase, synthetic prices (no network).
"""

import xml.etree.ElementTree as ET

from src import dashboard_account, dashboard_auth
from test_dashboard import run_app, synthetic_backend  # noqa: F401  (fixture re-used)
from test_dashboard_account import all_text, html_of, open_page, service, sign_in  # noqa: F401


def keys(app) -> set:
    return {b.key for b in app.button if b.key}


# ------------------------------------------------------------------ switched off

def test_account_pages_are_ignored_when_accounts_are_off(synthetic_backend):
    app = open_page(run_app(), "login")
    assert "account_signin_email" not in {t.key for t in app.text_input}
    assert 'class="md-hero"' in html_of(app)                       # the dashboard is shown instead
    assert {"nav_stock", "nav_watchlist"} <= keys(app) and "nav_my_desk" not in keys(app)


# ------------------------------------------------------------------ top bar

def test_top_bar_shows_brand_links_and_guest_buttons(synthetic_backend, service):
    app = run_app()
    assert "StockInsight" in html_of(app) and "Intelligent Stock Monitoring &amp; Decision Support" in html_of(app)
    assert {"nav_stock", "nav_watchlist", "nav_my_desk", "topbar_login", "topbar_signup"} <= keys(app)


def test_top_bar_links_switch_the_view(synthetic_backend, service):
    app = run_app()
    app.button(key="nav_watchlist").click().run()
    assert not app.exception and app.session_state["main_view"] == "Watchlist"
    app.button(key="nav_stock").click().run()
    assert app.session_state["main_view"] == "Stock"


def test_log_in_and_get_started_open_the_account_pages(synthetic_backend, service):
    app = run_app()
    app.button(key="topbar_login").click().run()
    assert app.query_params["page"] == "login"
    assert "account_signin_email" in {t.key for t in app.text_input}
    assert "selected_stock" not in {s.key for s in app.selectbox}  # no dashboard behind the form
    app.button(key="auth_close").click().run()
    assert "page" not in app.query_params
    app.button(key="topbar_signup").click().run()
    assert app.query_params["page"] == "signup" and "account_signup_email" in {t.key for t in app.text_input}


# ------------------------------------------------------------------ account page

def test_the_page_links_move_between_log_in_sign_up_and_reset(synthetic_backend, service):
    app = open_page(run_app(), "login")
    assert "Log in" in html_of(app) and "si-art" in html_of(app)
    app.button(key="auth_to_signup").click().run()
    assert app.query_params["page"] == "signup"
    app.button(key="auth_to_login").click().run()
    assert app.query_params["page"] == "login"
    app.button(key="auth_to_reset").click().run()
    assert app.query_params["page"] == "reset" and "account_reset_email" in {t.key for t in app.text_input}


def test_signing_in_returns_to_the_dashboard_with_the_profile_menu(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    assert not app.exception and "page" not in app.query_params
    assert "topbar_login" not in keys(app) and "account_signout" in keys(app)
    assert "Signed in as" in all_text(app) and "a@b.co" in all_text(app)


def test_a_signed_in_user_asking_for_the_log_in_page_gets_the_dashboard(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    app = open_page(sign_in(run_app()), "login")
    assert "page" not in app.query_params and 'class="md-hero"' in html_of(app)


def test_the_profile_menu_links_open_my_desk_and_watchlist(synthetic_backend, service):
    service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    app.button(key="menu_watchlist").click().run()
    assert app.session_state["main_view"] == "Watchlist"
    app.button(key="menu_desk").click().run()
    assert not app.exception and app.session_state["main_view"] == "My desk"


def test_an_unknown_page_shows_the_dashboard(synthetic_backend, service):
    app = open_page(run_app(), "admin")
    assert 'class="md-hero"' in html_of(app) and dashboard_account.SESSION_KEY not in app.session_state


# ------------------------------------------------------------------ artwork

def test_the_artwork_is_valid_svg_and_embedded_as_an_image():
    root = ET.fromstring(dashboard_auth.scene_svg())
    assert root.tag.endswith("svg") and len(root) > 20
    width, height = (float(v) for v in root.attrib["viewBox"].split()[2:])
    assert width > 100 and height > 100
    art = dashboard_auth.art_html()
    assert 'src="data:image/svg+xml;base64,' in art and "<script" not in art
    assert "prefers-reduced-motion" in dashboard_auth.AUTH_STYLES
