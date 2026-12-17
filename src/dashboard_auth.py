"""Top bar (brand, navigation, profile menu) and the full-page Log in / Sign up / Reset screen.

Pages are chosen with the address: ?page=login, ?page=signup or ?page=reset. Without it the
dashboard is shown. The account screens only exist when accounts are switched on (accounts.py).
The artwork is drawn here as an isometric SVG (no photos, no third-party images).
"""

from __future__ import annotations

import base64
import math
from html import escape

import streamlit as st

from src import accounts
from src import dashboard_account as acct

AUTH_PAGES = ("login", "signup", "reset")
TAGLINE = "Intelligent Stock Monitoring & Decision Support"


# --------------------------------------------------------------------------- navigation

def requested_page() -> str | None:
    """The account page asked for in the address, or None for the dashboard."""
    page = str(st.query_params.get("page", "")).lower()
    return page if page in AUTH_PAGES and accounts.is_enabled() else None


def open_page(page: str | None) -> None:
    """Callback: switch between the dashboard (None), the home page and an account page."""
    if page in AUTH_PAGES or page == "home":
        st.query_params["page"] = page
    else:
        st.session_state["_left_home"] = True     # the dashboard was asked for: stop showing the home page
        st.query_params.pop("page", None)


def _go_view(view: str) -> None:
    st.session_state["main_view"] = view
    open_page(None)


def _menu_pick(target, *args) -> None:
    """Callback for the phone menu: a new menu key after each choice, so the menu comes back closed."""
    st.session_state["_menu_generation"] = st.session_state.get("_menu_generation", 0) + 1
    target(*args)


# --------------------------------------------------------------------------- artwork

def _iso(x: float, y: float, z: float, scale: float = 26.0, ox: float = 330.0, oy: float = 120.0) -> tuple[float, float]:
    a, b = math.cos(math.radians(30)) * scale, math.sin(math.radians(30)) * scale
    return ox + (x - y) * a, oy + (x + y) * b - z


def _poly(points, fill: str, opacity: float = 1.0) -> str:
    pts = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
    return f'<polygon points="{pts}" fill="{fill}" fill-opacity="{opacity}"/>'


def _box(i: float, j: float, h: float, w: float, shade: tuple[str, str, str]) -> str:
    top, left, right = shade
    p = _iso
    return (
        _poly([p(i, j + w, 0), p(i + w, j + w, 0), p(i + w, j + w, h), p(i, j + w, h)], left)
        + _poly([p(i + w, j, 0), p(i + w, j + w, 0), p(i + w, j + w, h), p(i + w, j, h)], right)
        + _poly([p(i, j, h), p(i + w, j, h), p(i + w, j + w, h), p(i, j + w, h)], top)
    )


def scene_svg() -> str:
    """An isometric 3D bar chart on a plinth, rising along a diagonal, with a trend line over the bars.

    The view box is fitted to the drawing, so the scene fills its panel without empty margins.
    """
    grey = ("#e9ebee", "#a3a8b0", "#5f646c")
    green = ("#7fe0c3", "#1fa883", "#0b6e55")
    plinth = ("#3a3d43", "#2a2c31", "#1f2125")
    noise = [0, 16, -4, 22, 10, 30, 18, 44, 34, 58, 50, 74]
    parts = []
    # plinth: a wide low slab under the bars (drawn first, it is furthest back and lowest)
    p = _iso
    parts.append(
        _poly([p(-0.6, 1.5, -10), p(12.4, 1.5, -10), p(12.4, 1.5, 0), p(-0.6, 1.5, 0)], plinth[1])
        + _poly([p(12.4, -0.7, -10), p(12.4, 1.5, -10), p(12.4, 1.5, 0), p(12.4, -0.7, 0)], plinth[2])
        + _poly([p(-0.6, -0.7, 0), p(12.4, -0.7, 0), p(12.4, 1.5, 0), p(-0.6, 1.5, 0)], plinth[0])
    )
    for gx in range(0, 13):                                      # grid lines on the plinth top
        a, b = p(gx - 0.1, -0.7, 0), p(gx - 0.1, 1.5, 0)
        parts.append(f'<line x1="{a[0]:.1f}" y1="{a[1]:.1f}" x2="{b[0]:.1f}" y2="{b[1]:.1f}" '
                     'stroke="#ffffff" stroke-opacity=".06"/>')
    tops = []
    for k in range(12):                                          # rising bars, the last four green
        h = 34 + k * 13 + noise[k] * 0.7
        parts.append(_box(k, 0, h, 0.72, green if k >= 8 else grey))
        tops.append(p(k + 0.36, 0.36, h + 30))
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in tops)
    parts.append(f'<polyline points="{line}" fill="none" stroke="#7fe0c3" stroke-width="3" '
                 'stroke-linejoin="round" stroke-linecap="round"/>')
    parts += [f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="#121316" stroke="#7fe0c3" stroke-width="2.5"/>'
              for x, y in tops[-4:]]
    corners = [p(-0.6, 1.5, -10), p(12.4, -0.7, 0), p(-0.6, -0.7, 0), p(12.4, 1.5, -10), *tops]
    xs, ys = [c[0] for c in corners], [c[1] for c in corners]
    pad = 14
    box = f"{min(xs) - pad:.0f} {min(ys) - pad:.0f} {max(xs) - min(xs) + 2 * pad:.0f} {max(ys) - min(ys) + 2 * pad:.0f}"
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="{box}">' + "".join(parts) + "</svg>"


def _data_uri(svg: str) -> str:
    return "data:image/svg+xml;base64," + base64.b64encode(svg.encode("utf-8")).decode("ascii")


def _page_pattern() -> str:
    """Faint chart-paper grid with two soft trend lines, tiled behind the account page."""
    return _data_uri(
        '<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="800" viewBox="0 0 1200 800">'
        '<defs><pattern id="g" width="40" height="40" patternUnits="userSpaceOnUse">'
        '<path d="M40 0H0V40" fill="none" stroke="#16171a" stroke-opacity=".045"/></pattern></defs>'
        '<rect width="1200" height="800" fill="url(#g)"/>'
        '<polyline points="0,640 120,600 240,620 360,540 480,560 600,470 720,500 840,410 960,430 1080,340 1200,360" '
        'fill="none" stroke="#16171a" stroke-opacity=".06" stroke-width="3"/>'
        '<polyline points="0,720 150,700 300,710 450,650 600,670 750,600 900,620 1050,560 1200,570" '
        'fill="none" stroke="#089981" stroke-opacity=".08" stroke-width="3"/></svg>'
    )


AUTH_STYLES = """
<style>
.stApp {background-color:#eceef1;background-image:url(__PATTERN__);background-size:cover;background-position:center bottom;}
[data-testid="stHeader"] {background:transparent;}
.si-art {position:relative;overflow:hidden;border-radius:22px;background:#121316;min-height:min(76vh,680px);
  padding:2rem 2.2rem 1.6rem;display:flex;flex-direction:column;gap:1rem;color:#ffffff;perspective:900px;}
.si-spot {position:absolute;left:20%;right:-10%;top:30%;bottom:-20%;
  background:radial-gradient(closest-side,rgba(127,224,195,.16),rgba(127,224,195,0));pointer-events:none;}
.si-floor {position:absolute;left:-60%;right:-60%;bottom:-35%;height:80%;transform:rotateX(70deg);transform-origin:center top;
  background-image:linear-gradient(rgba(255,255,255,.08) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.08) 1px,transparent 1px);
  background-size:52px 52px;animation:si-floor 5s linear infinite;pointer-events:none;}
.si-brand {position:relative;display:flex;align-items:center;gap:.6rem;font-weight:650;font-size:1.05rem;}
.si-mark {display:inline-flex;align-items:flex-end;gap:3px;height:20px;}
.si-mark span {display:block;width:4px;border-radius:2px;background:#ffffff;}
.si-mark span:nth-child(1) {height:9px;} .si-mark span:nth-child(2) {height:14px;} .si-mark span:nth-child(3) {height:20px;}
.si-copy {position:relative;max-width:30rem;margin-top:1.4rem;}
.si-headline {margin:0;font-size:2.3rem;line-height:1.12;font-weight:700;letter-spacing:-.03em;color:#ffffff;}
.si-sub {margin:.8rem 0 0;font-size:1rem;line-height:1.55;color:rgba(255,255,255,.74);}
.si-scene {position:relative;display:block;width:92%;max-width:620px;margin:auto auto .4rem;animation:si-float 7s ease-in-out infinite;}
.si-chips {position:relative;display:flex;flex-wrap:wrap;gap:.5rem;}
.si-chips span {padding:.32rem .8rem;border-radius:999px;font-size:.8rem;color:#ffffff;
  background:rgba(255,255,255,.08);border:1px solid rgba(255,255,255,.16);}
.st-key-auth-card {background:#ffffff;border:1px solid #e1e3e6;border-radius:20px;padding:1.6rem 2rem 1.4rem;
  box-shadow:0 24px 60px rgba(22,23,26,.10);max-width:460px;margin:0 auto;}
.si-form-brand {display:flex;align-items:center;gap:.55rem;font-weight:650;font-size:1rem;color:#16171a;}
.si-form-brand .si-mark span {background:#16171a;}
.si-form-title {padding:0;font-family:inherit;line-height:1.25;margin:1.2rem 0 .2rem;text-align:center;font-size:1.75rem;font-weight:700;letter-spacing:-.02em;color:#16171a;}
.si-form-sub {margin:0 0 .6rem;text-align:center;font-size:.92rem;line-height:1.5;color:#585c63;}
.si-google {display:flex;align-items:center;justify-content:center;gap:.6rem;width:100%;box-sizing:border-box;padding:.62rem 1rem;border:1px solid #d0d4da;border-radius:10px;background:#fff;color:#1f2328 !important;font-weight:600;font-size:.95rem;text-decoration:none !important;transition:background .15s,border-color .15s;}
.si-google:hover {background:#f6f8fa;border-color:#b6bcc4;}
.si-google img {width:18px;height:18px;}
.si-or {display:flex;align-items:center;gap:.75rem;margin:.9rem 0 .2rem;color:#5f646c;font-size:.82rem;}
.si-or::before, .si-or::after {content:'';flex:1;height:1px;background:#e1e3e6;}
.st-key-auth-switch {justify-content:center;}
.st-key-auth-switch p {font-size:.92rem;}
@keyframes si-floor {from {background-position:0 0;} to {background-position:0 52px;}}
@keyframes si-float {0%,100% {transform:translateY(0);} 50% {transform:translateY(-10px);}}
@media (prefers-reduced-motion: reduce) {.si-floor,.si-scene {animation:none;}}
@media (max-width: 900px) {.st-key-auth-art {display:none;}}
</style>
"""

_MARK = '<span class="si-mark" aria-hidden="true"><span></span><span></span><span></span></span>'


def art_html() -> str:
    return (
        '<div class="si-art" role="img" aria-label="Illustration: a rising three-dimensional bar chart">'
        '<div class="si-floor"></div><div class="si-spot"></div>'
        f'<div class="si-brand">{_MARK}StockInsight</div>'
        '<div class="si-copy"><p class="si-headline">Look closer.<br>Decide calmer.</p>'
        '<p class="si-sub">Daily prices, next-session forecasts and plain-language explanations for US and '
        'Bursa Malaysia stocks, in one place.</p></div>'
        f'<img class="si-scene" alt="" src="{_data_uri(scene_svg())}">'
        '<div class="si-chips"><span>Next-session forecast</span><span>Risk outlook</span>'
        '<span>Explained with SHAP</span><span>Your own desk</span></div>'
        '</div>'
    )


# --------------------------------------------------------------------------- account page

_TITLES = {
    "login": ("Log in", "Welcome back. Sign in to open your desk and saved watchlist."),
    "signup": ("Create your account", "Free. Save your watchlist, unlock Signal history and financial charts, "
                                       "and use My desk."),
    "reset": ("Reset your password", "Enter your email and we will send you a link to choose a new password."),
}


def _switch(prompt: str, label: str, page: str, key: str) -> None:
    with st.container(horizontal=True, horizontal_alignment="center", vertical_alignment="center", gap="small",
                      key=f"auth-switch-{key}"):
        st.caption(prompt, width="content")
        st.button(label, key=key, type="tertiary", on_click=open_page, args=(page,))


def render_auth_page(page: str) -> None:
    st.html(AUTH_STYLES.replace("__PATTERN__", _page_pattern()))
    art, form = st.columns([1.15, 1], gap="large", vertical_alignment="center")
    with art:
        with st.container(key="auth-art"):
            st.html(art_html())
    with form:
        with st.container(key="auth-card"):
            with st.container(horizontal=True, vertical_alignment="center"):
                st.html(f'<div class="si-form-brand">{_MARK}StockInsight</div>')
                st.button("Close", key="auth_close", type="tertiary", icon=":material/close:",
                          help="Back to the dashboard", on_click=open_page, args=(None,))
            title, sub = _TITLES[page]
            st.html(f'<h1 class="si-form-title">{escape(title)}</h1><p class="si-form-sub">{escape(sub)}</p>')
            acct.show_pending_notice()
            if page == "login":
                acct.google_button()
                acct.sign_in_form()
                st.button("Forgot password?", key="auth_to_reset", type="tertiary",
                          on_click=open_page, args=("reset",))
                _switch("Don't have an account?", "Sign up", "signup", "auth_to_signup")
            elif page == "signup":
                acct.google_button("Sign up with Google")
                acct.sign_up_form(on_done=lambda: st.button("Go to log in", key="auth_after_signup", type="primary",
                                                            width="stretch", on_click=open_page, args=("login",)))
                _switch("Already have an account?", "Log in", "login", "auth_to_login")
            else:
                acct.reset_form()
                _switch("Remembered it?", "Back to log in", "login", "auth_reset_to_login")
            st.caption("Refreshing the browser tab signs you out; nothing secret is kept in the address or a cookie.")


# --------------------------------------------------------------------------- top bar

TOPBAR_BRAND = (
    '<div class="md-brand top">'
    '<span class="md-mark" aria-hidden="true"><span></span><span></span><span></span></span>'
    '<span><span class="md-wordmark">StockInsight</span>'
    f'<span class="md-tagline">{escape(TAGLINE)}</span></span></div>'
)


def render_top_bar(view: str | None) -> None:
    """Brand, page links and (when accounts are on) Log in / Get started or the profile menu."""
    session = acct.current_session() if accounts.is_enabled() else None
    views = [("Home", ":material/home:"), ("Stock", ":material/candlestick_chart:"), ("Watchlist", ":material/star:")]
    if accounts.is_enabled():
        views.append(("My desk", ":material/dashboard:"))
    with st.container(key="topbar"):
        brand_col, nav_col, account_col = st.columns([2.3, 4.0, 1.9], vertical_alignment="center", gap="small")
        with brand_col:
            st.html(TOPBAR_BRAND)
        with nav_col:
            with st.container(horizontal=True, gap="small", key="topbar-nav"):
                for name, icon in views:
                    slug = name.lower().replace(" ", "_")
                    if name == "Home":
                        st.button(name, key="nav_home", type="tertiary", icon=icon, on_click=open_page,
                                  args=("home",))
                    else:
                        st.button(name, key=f"nav_{slug}", type="tertiary", icon=icon,
                                  on_click=_go_view, args=(name,))
        with account_col:
            with st.container(horizontal=True, horizontal_alignment="right", vertical_alignment="center",
                              gap="small", key="topbar-account"):
                menu_key = f"topbar-menu-{st.session_state.get('_menu_generation', 0)}"
                with st.popover("Menu", icon=":material/menu:", key=menu_key):   # phones only (CSS)
                    for name, icon in views:
                        slug = name.lower().replace(" ", "_")
                        target = (open_page, "home") if name == "Home" else (_go_view, name)
                        st.button(name, key=f"nav_m_{slug}", type="tertiary", icon=icon, width="stretch",
                                  on_click=_menu_pick, args=target)
                if not accounts.is_enabled():
                    pass
                elif session is None:
                    st.button("Log in", key="topbar_login", type="tertiary", icon=":material/account_circle:",
                              on_click=open_page, args=("login",))
                    st.button("Get started", key="topbar_signup", type="primary",
                              on_click=open_page, args=("signup",))
                else:
                    initial = next((c for c in session.email if c.isalnum()), "?").upper()
                    with st.popover(initial, key="account-menu", help="Your account"):
                        acct.signed_in_menu(session, go_view=_go_view)
    active = (view or "Stock").lower().replace(" ", "_")
    st.html(f'<style>.st-key-nav_{active} button, .st-key-nav_m_{active} button {{background:#16171a;border-radius:999px;}}'
            f'.st-key-nav_{active} button:hover, .st-key-nav_m_{active} button:hover {{background:#2b2e34;}}'
            f'.st-key-nav_{active} button *, .st-key-nav_m_{active} button * {{color:#ffffff !important;font-weight:650;}}'
            '</style>')
