"""Interface tests of the home page (shown first to guests, and from the Home link).

Real app, synthetic prices, fake Supabase where accounts matter (no network).
"""

import pytest

from src import dashboard, dashboard_home
from test_dashboard import run_app, synthetic_backend  # noqa: F401  (fixture re-used)
from test_dashboard_account import html_of, open_page, service, sign_in  # noqa: F401


@pytest.fixture
def home_on(monkeypatch, synthetic_backend):
    """Switch the home page back on and let the market strip see the synthetic stocks only."""
    monkeypatch.setenv(dashboard_home.HOME_ENV, "on")
    frames = synthetic_backend["frames"]
    monkeypatch.setattr(dashboard.on_demand, "has_data", lambda ticker: ticker in frames)
    return synthetic_backend


def keys(app) -> set:
    return {b.key for b in app.button if b.key}


def on_home(app) -> bool:
    return 'class="hm-title"' in html_of(app)


# ------------------------------------------------------------------ when it shows

def test_guest_sees_the_home_page_first(home_on):
    app = run_app()
    assert on_home(app)
    assert 'class="md-hero"' not in html_of(app)                    # the dashboard is not drawn underneath
    assert "nav_home" in keys(app)


def test_home_page_can_be_switched_off(synthetic_backend, monkeypatch):
    monkeypatch.setenv(dashboard_home.HOME_ENV, "off")
    app = run_app()
    assert not on_home(app) and 'class="md-hero"' in html_of(app)


def test_home_link_reopens_it(home_on):
    app = run_app()
    app.button(key="home-cta-primary").click().run()                # accounts off: "Open the dashboard"
    assert not on_home(app)
    app.button(key="nav_home").click().run()
    assert on_home(app) and app.query_params["page"] == "home"


def test_leaving_home_sticks_for_the_session(home_on):
    app = run_app()
    app.button(key="home-cta-primary").click().run()
    app.run()                                                        # an ordinary rerun stays on the dashboard
    assert not on_home(app) and 'class="md-hero"' in html_of(app)


# ------------------------------------------------------------------ contents

def test_market_strip_has_a_tile_per_saved_stock(home_on):
    app = run_app()
    tiles = [k for k in keys(app) if k.startswith("home_open_")]
    assert tiles and set(tiles) <= {f"home_open_{t}" for t in dashboard.HOME_STOCKS}
    assert 'class="hm-spark"' in html_of(app) or "data:image/svg+xml" in html_of(app)


def test_tile_opens_that_stock(home_on):
    app = run_app()
    ticker = next(k for k in keys(app) if k.startswith("home_open_")).removeprefix("home_open_")
    app.button(key=f"home_open_{ticker}").click().run()
    assert not on_home(app)
    assert app.session_state["selected_stock"] == ticker


def test_no_saved_data_still_draws_the_page(home_on, monkeypatch):
    monkeypatch.setattr(dashboard.on_demand, "has_data", lambda ticker: False)
    app = run_app()
    assert on_home(app) and not [k for k in keys(app) if k.startswith("home_open_")]


def test_proof_figures_match_the_documented_results(home_on):
    body = html_of(run_app())
    for figure in ("0.499", "52.1%", "47.8%", "67 in 100", "0.78"):
        assert figure in body, figure
    assert "not financial advice" in body.lower()


def test_sparkline_is_an_svg_image():
    uri = dashboard_home.sparkline_uri([1.0, 2.0, 1.5, 3.0], up=True)
    assert uri.startswith("data:image/svg+xml")
    assert dashboard_home.sparkline_uri([], up=True) == ""          # too few points: no line
    tile = {"ticker": "X", "label": "X", "name": "X", "price": "$1", "change_pct": None, "as_of": "today",
            "spark": ""}
    assert "hm-spark" not in dashboard_home.tile_html(tile)         # and the tile simply leaves it out


# ------------------------------------------------------------------ with accounts

def test_guest_buttons_with_accounts_on(home_on, service):
    app = run_app()
    assert {"home-cta-primary", "home-cta-guest"} <= keys(app)
    app.button(key="home-cta-primary").click().run()                # "Get started for free"
    assert app.query_params["page"] == "signup"
    assert "account_signup_email" in {t.key for t in app.text_input}


def test_explore_as_guest_opens_the_dashboard(home_on, service):
    app = run_app()
    app.button(key="home-cta-guest").click().run()
    assert not on_home(app) and 'class="md-hero"' in html_of(app)


def test_members_go_straight_to_the_dashboard(home_on, service):
    service.add_user("a@b.co", "correct horse")
    app = sign_in(run_app())
    app.run()
    assert not on_home(app)


# ------------------------------------------------------------------ Phase 3: design and phone menu

def test_home_page_has_its_own_backdrop(home_on):
    body = html_of(run_app())
    assert '[data-testid="stAppViewContainer"]' in body and "radial-gradient" in body
    assert "<svg" in dashboard_home.backdrop_svg() and "polyline" in dashboard_home.backdrop_svg()


def test_dashboard_keeps_the_backdrop_behind_a_white_sheet(home_on):
    app = run_app()
    app.button(key="home-cta-primary").click().run()
    body = html_of(app)
    assert 'class="hm-title"' not in body and "st-key-home-band" not in body     # no home page content
    assert '[data-testid="stMainBlockContainer"] {background:#ffffff' in body


def test_closing_band_button(home_on, service):
    app = run_app()
    app.button(key="home-band-btn").click().run()                   # "Create free account"
    assert app.query_params["page"] == "signup"


def test_closing_band_opens_dashboard_when_accounts_are_off(home_on):
    app = run_app()
    app.button(key="home-band-btn").click().run()
    assert not on_home(app)


def test_phone_menu_has_every_page_link(home_on, service):
    app = run_app()
    assert {"nav_m_home", "nav_m_stock", "nav_m_watchlist", "nav_m_my_desk"} <= keys(app)
    app.button(key="nav_m_watchlist").click().run()
    assert not on_home(app) and app.session_state["main_view"] == "Watchlist"


def test_sidebar_has_no_view_switch(synthetic_backend):
    app = run_app()
    assert not [c for c in app.segmented_control if c.key == "main_view"]
    app.button(key="nav_watchlist").click().run()
    assert app.session_state["main_view"] == "Watchlist"


def test_dashboard_pages_put_information_on_a_solid_sheet(synthetic_backend):
    body = html_of(run_app())
    assert '[data-testid="stMainBlockContainer"] {background:#ffffff' in body   # info stays on plain white
    assert "radial-gradient" in body                                          # pattern only around it
