"""Optional user accounts (sign up, sign in, saved watchlist and preferences) through Supabase.

OFF by default. It switches on only when AUTH_ENABLED is true AND SUPABASE_URL and
SUPABASE_ANON_KEY are set (environment variable or .streamlit/secrets.toml). With it off the
dashboard behaves exactly as before: no login box, nothing stored about users.

Security notes
* Passwords go only to Supabase over HTTPS. This app never stores, logs or returns them.
* Supabase keeps a salted hash of the password; the app only ever holds a short-lived access
  token and a refresh token in the visitor's own Streamlit session (never in the page address).
* Saved data lives in one table, ``user_settings``, protected by row-level security so each
  signed-in user can read and write only their own row (see docs/supabase-setup.sql).
* Server replies are treated as untrusted: the watchlist and preferences are re-validated.
* The anon key is a public client key by design; the service-role key is never used here.

Everything that talks to the network goes through ``_http`` so tests can replace it.
"""

from __future__ import annotations

import base64
import hashlib
import os
import re
import secrets
import threading
import time
from dataclasses import dataclass
from datetime import date, datetime, timezone
from urllib.parse import urlencode, urlsplit

TIMEOUT_SECONDS = 10
MIN_PASSWORD, MAX_PASSWORD = 8, 72
MAX_EMAIL = 254
MAX_WATCHLIST = 30
GUEST_SESSION_LIMIT = 5              # assistant questions per visit before signing in (members: normal limit)
REFRESH_MARGIN_SECONDS = 60
SETTINGS_TABLE = "user_settings"
NOTES_TABLE = "user_stock_notes"
GUESSES_TABLE = "user_guesses"
MAX_NOTE_CHARS = 500
MAX_ROWS = 200
MIN_MOVE_ALERT, MAX_MOVE_ALERT = 0.5, 50.0
GUESS_CHOICES = ("Bullish", "Bearish")
ACTUAL_CHOICES = ("Bullish", "Bearish", "Unchanged")
RISK_LEVELS = ("Low", "Medium", "High")

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
TICKER_PATTERN = re.compile(r"^[A-Z0-9][A-Z0-9.\-]{0,11}$")
PERIODS = ("1M", "3M", "6M", "YTD", "1Y", "All")
VIEWS = ("Line", "Candlestick")
MARKET_CODES = ("US", "MY")


class AccountError(Exception):
    """A problem to show the user. ``message`` is always safe to display (no secrets)."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# --------------------------------------------------------------------------- configuration

def _secret(name: str):
    value = os.environ.get(name)
    if value not in (None, ""):
        return value
    try:
        import streamlit as st
        return st.secrets.get(name)
    except Exception:  # noqa: BLE001 - no secrets file just means "not configured"
        return None


def _boolean(value) -> bool:
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def config() -> tuple[str, str] | None:
    """(project URL, anon key) when accounts are fully configured, else None."""
    if not _boolean(_secret("AUTH_ENABLED")):
        return None
    url = str(_secret("SUPABASE_URL") or "").strip().rstrip("/")
    key = str(_secret("SUPABASE_ANON_KEY") or "").strip()
    if not url.startswith("https://") or not key or key.startswith("paste-"):
        return None
    return url, key


def is_enabled() -> bool:
    return config() is not None


def google_enabled() -> bool:
    """The 'Continue with Google' button: accounts on AND GOOGLE_SIGN_IN true (set once Google is
    switched on in Supabase, so the button never leads to a provider that is not ready)."""
    return is_enabled() and _boolean(_secret("GOOGLE_SIGN_IN"))


# --------------------------------------------------------------------------- validation

def validate_email(email: str) -> str:
    cleaned = str(email or "").strip().lower()
    if not cleaned or len(cleaned) > MAX_EMAIL or not EMAIL_PATTERN.match(cleaned):
        raise AccountError("bad_email", "Enter a valid email address.")
    return cleaned


def validate_password(password: str) -> str:
    text = str(password or "")
    if len(text) < MIN_PASSWORD:
        raise AccountError("bad_password", f"Use a password of at least {MIN_PASSWORD} characters.")
    if len(text) > MAX_PASSWORD:
        raise AccountError("bad_password", f"Use a password of at most {MAX_PASSWORD} characters.")
    return text


def clean_watchlist(value) -> list[str]:
    """Only well-formed, unique ticker strings, at most MAX_WATCHLIST."""
    if not isinstance(value, (list, tuple)):
        return []
    result = []
    for item in value:
        ticker = str(item).strip().upper()
        if TICKER_PATTERN.match(ticker) and ticker not in result:
            result.append(ticker)
    return result[:MAX_WATCHLIST]


def clean_preferences(value) -> dict:
    """Keep only the known preference keys with known-good values."""
    if not isinstance(value, dict):
        return {}
    result = {}
    if value.get("market") in MARKET_CODES:
        result["market"] = value["market"]
    stock = str(value.get("stock") or "").strip().upper()
    if TICKER_PATTERN.match(stock):
        result["stock"] = stock
    if value.get("period") in PERIODS:
        result["period"] = value["period"]
    if value.get("view") in VIEWS:
        result["view"] = value["view"]
    return result


def clean_iso_date(value) -> str | None:
    text = str(value or "")
    if len(text) < 10:
        return None
    try:
        return date.fromisoformat(text[:10]).isoformat()
    except ValueError:
        return None


def clean_snapshot(value) -> dict:
    """{'AAPL': {'date': '2026-11-27', 'close': 358.54, 'risk': 'Medium', 'direction': 'Bearish'}}, validated."""
    if not isinstance(value, dict):
        return {}
    result = {}
    for key, item in value.items():
        ticker = str(key).strip().upper()
        if not TICKER_PATTERN.match(ticker) or not isinstance(item, dict) or len(result) >= MAX_WATCHLIST:
            continue
        try:
            close = float(item.get("close"))
        except (TypeError, ValueError):
            close = None
        if close is not None and close - close != 0:           # NaN or infinity
            close = None
        result[ticker] = {
            "date": clean_iso_date(item.get("date")), "close": close,
            "risk": item.get("risk") if item.get("risk") in RISK_LEVELS else None,
            "direction": item.get("direction") if item.get("direction") in GUESS_CHOICES else None,
        }
    return result


def clean_note(value) -> str:
    text = "".join(ch for ch in str(value or "") if ch == "\n" or ch.isprintable())
    return text.strip()[:MAX_NOTE_CHARS]


def clean_rules(value) -> dict:
    """{'risk_high': bool, 'move_pct': float | None}"""
    rules = value if isinstance(value, dict) else {}
    try:
        move = float(rules.get("move_pct")) if rules.get("move_pct") not in (None, "") else None
    except (TypeError, ValueError):
        move = None
    if move is not None and not (MIN_MOVE_ALERT <= move <= MAX_MOVE_ALERT):
        move = None                                           # also drops NaN
    return {"risk_high": bool(rules.get("risk_high")), "move_pct": move}


# --------------------------------------------------------------------------- network

def _requests_http(method: str, url: str, headers: dict, json=None, params=None):
    import requests

    reply = requests.request(method, url, headers=headers, json=json, params=params, timeout=TIMEOUT_SECONDS)
    try:
        body = reply.json() if reply.content else None
    except ValueError:
        body = None
    return reply.status_code, body


_http = _requests_http          # tests replace this


FRIENDLY = {
    "invalid_credentials": "The email or password is not correct.",
    "email_not_confirmed": "Please confirm your email address first (check your inbox), then sign in.",
    "weak_password": "That password is too weak. Try a longer one with letters and numbers.",
    "over_request_rate_limit": "Too many attempts. Please wait a few minutes and try again.",
    "over_email_send_rate_limit": "Too many emails were requested. Please wait a few minutes and try again.",
    "signup_disabled": "New sign-ups are switched off for this app.",
    "user_banned": "This account cannot be used.",
}


def _error_from(status: int, body) -> AccountError:
    detail = body if isinstance(body, dict) else {}
    code = str(detail.get("error_code") or detail.get("code") or "")
    text = str(detail.get("msg") or detail.get("message") or detail.get("error_description") or "").lower()
    if code in FRIENDLY:
        return AccountError(code, FRIENDLY[code])
    if "invalid login" in text or "invalid_grant" in text:
        return AccountError("invalid_credentials", FRIENDLY["invalid_credentials"])
    if "not confirmed" in text:
        return AccountError("email_not_confirmed", FRIENDLY["email_not_confirmed"])
    if status == 429:
        return AccountError("over_request_rate_limit", FRIENDLY["over_request_rate_limit"])
    if status in (401, 403):
        return AccountError("unauthorised", "Your sign-in has expired. Please sign in again.")
    return AccountError("service_error", f"The account service could not complete that request (code {status}).")


def _call(method: str, path: str, *, token: str | None = None, json=None, params=None, extra_headers=None):
    settings = config()
    if settings is None:
        raise AccountError("disabled", "Accounts are not switched on for this app.")
    url, anon_key = settings
    # The public key always goes in 'apikey'. 'Authorization' carries only a signed-in user's token:
    # newer Supabase publishable keys (sb_publishable_...) are not JWTs and are refused as a Bearer token,
    # while the older anon key works either way, so leaving it out suits both kinds of key.
    headers = {"apikey": anon_key, "Content-Type": "application/json", **(extra_headers or {})}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        status, body = _http(method, f"{url}{path}", headers, json, params)
    except Exception as error:  # noqa: BLE001 - network failure of any kind
        raise AccountError("unreachable", "The account service did not answer. Please try again in a moment.") from error
    if status >= 400:
        raise _error_from(status, body)
    return body


# --------------------------------------------------------------------------- sessions

@dataclass(frozen=True)
class Session:
    access_token: str
    refresh_token: str
    expires_at: float
    user_id: str
    email: str

    def to_dict(self) -> dict:
        return {"access_token": self.access_token, "refresh_token": self.refresh_token,
                "expires_at": self.expires_at, "user_id": self.user_id, "email": self.email}

    @staticmethod
    def from_dict(data: dict) -> "Session":
        return Session(str(data["access_token"]), str(data["refresh_token"]), float(data["expires_at"]),
                       str(data["user_id"]), str(data["email"]))


def _session_from(body, fallback_email: str = "") -> Session:
    if not isinstance(body, dict) or not body.get("access_token"):
        raise AccountError("service_error", "The account service sent an unexpected reply.")
    user = body.get("user") if isinstance(body.get("user"), dict) else {}
    expires_at = body.get("expires_at")
    if not isinstance(expires_at, (int, float)):
        expires_at = time.time() + float(body.get("expires_in") or 3600)
    user_id = str(user.get("id") or "")
    if not user_id:
        raise AccountError("service_error", "The account service sent an unexpected reply.")
    return Session(str(body["access_token"]), str(body.get("refresh_token") or ""), float(expires_at),
                   user_id, str(user.get("email") or fallback_email))


def sign_up(email: str, password: str) -> dict:
    """Create an account. Returns {'status': 'confirm_email'} or {'status': 'signed_in', 'session': Session}."""
    email, password = validate_email(email), validate_password(password)
    body = _call("POST", "/auth/v1/signup", json={"email": email, "password": password})
    if isinstance(body, dict) and body.get("access_token"):
        return {"status": "signed_in", "session": _session_from(body, email)}
    return {"status": "confirm_email"}


def sign_in(email: str, password: str) -> Session:
    email = validate_email(email)
    if not str(password or ""):
        raise AccountError("bad_password", "Enter your password.")
    body = _call("POST", "/auth/v1/token", params={"grant_type": "password"},
                 json={"email": email, "password": str(password)})
    return _session_from(body, email)


def refresh(session: Session) -> Session:
    body = _call("POST", "/auth/v1/token", params={"grant_type": "refresh_token"},
                 json={"refresh_token": session.refresh_token})
    return _session_from(body, session.email)


def fresh(session: Session, now: float | None = None) -> Session:
    """The same session, or a refreshed one when it is about to expire."""
    if (time.time() if now is None else now) < session.expires_at - REFRESH_MARGIN_SECONDS:
        return session
    return refresh(session)


def sign_out(session: Session) -> None:
    """Best effort: the local session is dropped by the caller whatever happens here."""
    try:
        _call("POST", "/auth/v1/logout", token=session.access_token)
    except AccountError:
        pass


def reset_password(email: str) -> None:
    """Ask Supabase to email a reset link. Always looks the same whether or not the address exists."""
    email = validate_email(email)
    try:
        _call("POST", "/auth/v1/recover", json={"email": email})
    except AccountError as error:
        if error.code in {"over_request_rate_limit", "over_email_send_rate_limit", "unreachable", "disabled"}:
            raise


# --------------------------------------------------------------------------- Google sign-in (OAuth with PKCE)
#
# 1. google_sign_in_url() makes a one-time secret (the "verifier") and sends Supabase only its
#    SHA-256 fingerprint (the "challenge"). The verifier stays in this server's memory, under a
#    random ticket that rides along in the return address (?gs=...). It is never sent to the browser.
# 2. Google asks the visitor to choose an account, Supabase checks it and returns the visitor to the
#    app with ?code=...&gs=... . The code alone is useless without the verifier.
# 3. finish_google_sign_in() swaps code + verifier for a normal session. Each ticket works once and
#    expires after GOOGLE_TICKET_SECONDS, so a copied or old link cannot be replayed.

GOOGLE_TICKET_SECONDS = 600
GOOGLE_MAX_TICKETS = 500
_google_tickets: dict[str, tuple[str, float]] = {}      # ticket -> (verifier, expiry time)
_google_lock = threading.Lock()


def _challenge(verifier: str) -> str:
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")


def _forget_old_tickets(now: float) -> None:
    for ticket in [t for t, (_, expiry) in _google_tickets.items() if expiry <= now]:
        del _google_tickets[ticket]
    while len(_google_tickets) >= GOOGLE_MAX_TICKETS:            # keep memory bounded
        del _google_tickets[min(_google_tickets, key=lambda t: _google_tickets[t][1])]


def google_sign_in_url(return_to: str, now: float | None = None) -> tuple[str, str]:
    """(address to send the visitor to, ticket). ``return_to`` is the app's own address."""
    settings = config()
    if settings is None:
        raise AccountError("disabled", "Accounts are not switched on for this app.")
    parts = urlsplit(str(return_to or "").strip())
    local = parts.hostname in {"localhost", "127.0.0.1"}
    if not parts.netloc or not (parts.scheme == "https" or (parts.scheme == "http" and local)):
        raise AccountError("service_error", "This app's address could not be worked out for Google sign-in.")
    now = time.time() if now is None else now
    verifier, ticket = secrets.token_urlsafe(48), secrets.token_urlsafe(16)
    with _google_lock:
        _forget_old_tickets(now)
        _google_tickets[ticket] = (verifier, now + GOOGLE_TICKET_SECONDS)
    back = f"{parts.scheme}://{parts.netloc}/?{urlencode({'gs': ticket})}"
    query = urlencode({"provider": "google", "redirect_to": back, "code_challenge": _challenge(verifier),
                       "code_challenge_method": "s256"})
    return f"{settings[0]}/auth/v1/authorize?{query}", ticket


def finish_google_sign_in(code: str, ticket: str, now: float | None = None) -> Session:
    """Exchange the code Supabase returned for a session. The ticket is used up either way."""
    now = time.time() if now is None else now
    with _google_lock:
        entry = _google_tickets.pop(str(ticket or ""), None)
    if entry is None or entry[1] <= now or not str(code or "").strip():
        raise AccountError("google_expired", "That Google sign-in link has expired. Please try again.")
    body = _call("POST", "/auth/v1/token", params={"grant_type": "pkce"},
                 json={"auth_code": str(code).strip(), "code_verifier": entry[0]})
    return _session_from(body)


# --------------------------------------------------------------------------- saved settings

def load_settings(session: Session) -> dict:
    """{'watchlist': [...], 'preferences': {...}} for the signed-in user (empty when nothing saved)."""
    body = _call("GET", f"/rest/v1/{SETTINGS_TABLE}", token=session.access_token,
                 params={"user_id": f"eq.{session.user_id}", "select": "watchlist,preferences,last_seen,last_seen_at"})
    row = body[0] if isinstance(body, list) and body and isinstance(body[0], dict) else {}
    return {"watchlist": clean_watchlist(row.get("watchlist")), "preferences": clean_preferences(row.get("preferences")),
            "last_seen": clean_snapshot(row.get("last_seen")), "last_seen_at": clean_iso_date(row.get("last_seen_at"))}


def save_settings(session: Session, *, watchlist: list[str] | None = None, preferences: dict | None = None,
                  last_seen: dict | None = None) -> None:
    """Upsert only the parts given. Row-level security limits this to the user's own row."""
    payload: dict = {"user_id": session.user_id}
    if watchlist is not None:
        payload["watchlist"] = clean_watchlist(watchlist)
    if preferences is not None:
        payload["preferences"] = clean_preferences(preferences)
    if last_seen is not None:
        payload["last_seen"] = clean_snapshot(last_seen)
        payload["last_seen_at"] = datetime.now(timezone.utc).isoformat()
    if len(payload) == 1:
        return
    _call("POST", f"/rest/v1/{SETTINGS_TABLE}", token=session.access_token, json=payload,
          params={"on_conflict": "user_id"},
          extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"})


def delete_settings(session: Session) -> None:
    _call("DELETE", f"/rest/v1/{SETTINGS_TABLE}", token=session.access_token,
          params={"user_id": f"eq.{session.user_id}"})


# --------------------------------------------------------------------------- notes and alert rules

def load_notes(session: Session) -> dict:
    """{'AAPL': {'note': '...', 'rules': {...}}} for the signed-in user."""
    body = _call("GET", f"/rest/v1/{NOTES_TABLE}", token=session.access_token,
                 params={"user_id": f"eq.{session.user_id}", "select": "ticker,note,rules", "limit": str(MAX_ROWS)})
    result = {}
    for row in body if isinstance(body, list) else []:
        if isinstance(row, dict) and TICKER_PATTERN.match(str(row.get("ticker", "")).upper()):
            result[str(row["ticker"]).upper()] = {"note": clean_note(row.get("note")),
                                                  "rules": clean_rules(row.get("rules"))}
    return result


def save_note(session: Session, ticker: str, note: str, rules: dict) -> None:
    ticker = str(ticker).strip().upper()
    if not TICKER_PATTERN.match(ticker):
        raise AccountError("bad_ticker", "That stock symbol is not valid.")
    payload = {"user_id": session.user_id, "ticker": ticker, "note": clean_note(note), "rules": clean_rules(rules),
               "updated_at": datetime.now(timezone.utc).isoformat()}
    _call("POST", f"/rest/v1/{NOTES_TABLE}", token=session.access_token, json=payload,
          params={"on_conflict": "user_id,ticker"},
          extra_headers={"Prefer": "resolution=merge-duplicates,return=minimal"})


def delete_note(session: Session, ticker: str) -> None:
    _call("DELETE", f"/rest/v1/{NOTES_TABLE}", token=session.access_token,
          params={"user_id": f"eq.{session.user_id}", "ticker": f"eq.{str(ticker).strip().upper()}"})


# --------------------------------------------------------------------------- "you vs the model" guesses

def _clean_guess_row(row) -> dict | None:
    if not isinstance(row, dict):
        return None
    ticker = str(row.get("ticker", "")).strip().upper()
    target, entered = clean_iso_date(row.get("target_date")), clean_iso_date(row.get("input_date"))
    guess = row.get("guess")
    if not TICKER_PATTERN.match(ticker) or target is None or entered is None or guess not in GUESS_CHOICES:
        return None
    actual = row.get("actual")
    return {"id": row.get("id"), "ticker": ticker, "input_date": entered, "target_date": target, "guess": guess,
            "model_direction": row.get("model_direction") if row.get("model_direction") in GUESS_CHOICES else None,
            "actual": actual if actual in ACTUAL_CHOICES else None}


def load_guesses(session: Session) -> list[dict]:
    body = _call("GET", f"/rest/v1/{GUESSES_TABLE}", token=session.access_token,
                 params={"user_id": f"eq.{session.user_id}",
                         "select": "id,ticker,input_date,target_date,guess,model_direction,actual",
                         "order": "target_date.desc", "limit": str(MAX_ROWS)})
    rows = [_clean_guess_row(row) for row in body] if isinstance(body, list) else []
    return [row for row in rows if row]


def add_guess(session: Session, ticker: str, input_date: str, target_date: str, guess: str,
              model_direction: str | None) -> None:
    """One guess per stock and target day; a second attempt for the same day is ignored."""
    row = _clean_guess_row({"ticker": ticker, "input_date": input_date, "target_date": target_date, "guess": guess,
                            "model_direction": model_direction})
    if row is None:
        raise AccountError("bad_guess", "That guess could not be saved.")
    payload = {"user_id": session.user_id, **{k: row[k] for k in ("ticker", "input_date", "target_date", "guess",
                                                                    "model_direction")}}
    _call("POST", f"/rest/v1/{GUESSES_TABLE}", token=session.access_token, json=payload,
          params={"on_conflict": "user_id,ticker,target_date"},
          extra_headers={"Prefer": "resolution=ignore-duplicates,return=minimal"})


def resolve_guess(session: Session, guess_id, actual: str) -> None:
    if actual not in ACTUAL_CHOICES:
        raise AccountError("bad_guess", "That result could not be saved.")
    _call("PATCH", f"/rest/v1/{GUESSES_TABLE}", token=session.access_token,
          json={"actual": actual, "resolved_at": datetime.now(timezone.utc).isoformat()},
          params={"id": f"eq.{guess_id}", "user_id": f"eq.{session.user_id}"})
