"""Tests of the Supabase account client against an in-memory fake (no network, no real accounts)."""

import time

import pytest

from fake_supabase import ANON_KEY, BASE, FakeSupabase
from src import accounts


@pytest.fixture
def service(monkeypatch):
    fake = FakeSupabase()
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SUPABASE_URL", BASE)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setattr(accounts, "_http", fake)
    return fake


# ------------------------------------------------------------------ configuration

def test_accounts_are_off_by_default():
    assert accounts.is_enabled() is False and accounts.config() is None


@pytest.mark.parametrize("env", [
    {"AUTH_ENABLED": "true", "SUPABASE_URL": BASE},                                           # no key
    {"AUTH_ENABLED": "true", "SUPABASE_ANON_KEY": "k"},                                       # no url
    {"AUTH_ENABLED": "false", "SUPABASE_URL": BASE, "SUPABASE_ANON_KEY": "k"},                # switched off
    {"AUTH_ENABLED": "true", "SUPABASE_URL": "http://insecure.example", "SUPABASE_ANON_KEY": "k"},   # not https
    {"AUTH_ENABLED": "true", "SUPABASE_URL": BASE, "SUPABASE_ANON_KEY": "paste-your-key-here"},      # placeholder
])
def test_incomplete_or_unsafe_configuration_keeps_accounts_off(monkeypatch, env):
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert accounts.is_enabled() is False


def test_configuration_strips_a_trailing_slash(monkeypatch):
    monkeypatch.setenv("AUTH_ENABLED", "yes")
    monkeypatch.setenv("SUPABASE_URL", BASE + "/")
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    assert accounts.config() == (BASE, ANON_KEY)


def test_calls_are_refused_when_accounts_are_off():
    with pytest.raises(accounts.AccountError) as error:
        accounts.sign_in("a@b.co", "password1")
    assert error.value.code == "disabled"


# ------------------------------------------------------------------ validation

@pytest.mark.parametrize("bad", ["", "no-at-sign", "a@b", "a b@c.de", "@c.de", "x" * 250 + "@c.de", None])
def test_bad_emails_are_rejected(bad):
    with pytest.raises(accounts.AccountError) as error:
        accounts.validate_email(bad)
    assert error.value.code == "bad_email"


def test_email_is_trimmed_and_lowercased():
    assert accounts.validate_email("  Alice@Example.COM ") == "alice@example.com"


@pytest.mark.parametrize("bad", ["", "short1", "x" * 73, None])
def test_bad_passwords_are_rejected(bad):
    with pytest.raises(accounts.AccountError) as error:
        accounts.validate_password(bad)
    assert error.value.code == "bad_password"


def test_good_password_boundaries():
    assert accounts.validate_password("x" * 8) and accounts.validate_password("x" * 72)


# ------------------------------------------------------------------ sign up and sign in

def test_sign_up_asks_for_email_confirmation(service):
    assert accounts.sign_up("New@Example.com", "correct horse") == {"status": "confirm_email"}
    assert "new@example.com" in service.users and service.users["new@example.com"]["confirmed"] is False


def test_sign_up_with_auto_confirm_signs_the_user_in(monkeypatch):
    fake = FakeSupabase(confirm_email=False)
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SUPABASE_URL", BASE)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setattr(accounts, "_http", fake)
    result = accounts.sign_up("a@b.co", "correct horse")
    assert result["status"] == "signed_in" and result["session"].email == "a@b.co"


def test_signing_up_an_existing_address_looks_the_same(service):
    service.add_user("a@b.co", "oldpassword1")
    assert accounts.sign_up("a@b.co", "another pass") == {"status": "confirm_email"}
    assert service.users["a@b.co"]["password"] == "oldpassword1"                # nothing was overwritten


def test_sign_up_weak_password_message(service):
    with pytest.raises(accounts.AccountError):
        accounts.sign_up("a@b.co", "short")                                      # caught locally first


def test_sign_in_success_returns_a_session(service):
    service.add_user("a@b.co", "correct horse")
    session = accounts.sign_in("A@B.co", "correct horse")
    assert session.email == "a@b.co" and session.access_token and session.refresh_token
    assert session.expires_at > time.time() + 3000


def test_wrong_password_gives_a_friendly_message_without_the_password(service):
    service.add_user("a@b.co", "correct horse")
    with pytest.raises(accounts.AccountError) as error:
        accounts.sign_in("a@b.co", "wrong guess 99")
    assert error.value.code == "invalid_credentials"
    assert "wrong guess 99" not in error.value.message and "correct horse" not in error.value.message


def test_unconfirmed_email_message(service):
    service.add_user("a@b.co", "correct horse", confirmed=False)
    with pytest.raises(accounts.AccountError) as error:
        accounts.sign_in("a@b.co", "correct horse")
    assert error.value.code == "email_not_confirmed" and "confirm" in error.value.message.lower()


def test_empty_password_is_refused_before_any_request(service):
    with pytest.raises(accounts.AccountError):
        accounts.sign_in("a@b.co", "")
    assert service.calls == []


def test_rate_limit_is_explained(monkeypatch, service):
    monkeypatch.setattr(accounts, "_http", lambda *a, **k: (429, {"msg": "slow down"}))
    with pytest.raises(accounts.AccountError) as error:
        accounts.sign_in("a@b.co", "correct horse")
    assert error.value.code == "over_request_rate_limit"


def test_network_failure_is_reported_not_raised_raw(service):
    service.down = True
    with pytest.raises(accounts.AccountError) as error:
        accounts.sign_in("a@b.co", "correct horse")
    assert error.value.code == "unreachable"


@pytest.mark.parametrize("body", [None, {}, {"access_token": "x"}, ["not", "a", "dict"]])
def test_unexpected_server_replies_are_rejected(monkeypatch, service, body):
    monkeypatch.setattr(accounts, "_http", lambda *a, **k: (200, body))
    with pytest.raises(accounts.AccountError) as error:
        accounts.sign_in("a@b.co", "correct horse")
    assert error.value.code == "service_error"


def test_requests_carry_only_the_public_anon_key(service):
    service.add_user("a@b.co", "correct horse")
    accounts.sign_in("a@b.co", "correct horse")
    sent = service.calls[0]
    assert sent["headers"]["apikey"] == ANON_KEY
    assert "Authorization" not in sent["headers"]          # works with old anon keys and new publishable keys
    assert sent["url"].startswith(BASE)


def test_signed_in_requests_carry_the_users_token_not_the_public_key(service):
    service.add_user("a@b.co", "correct horse")
    session = accounts.sign_in("a@b.co", "correct horse")
    accounts.load_settings(session)
    sent = service.calls[-1]
    assert sent["headers"]["Authorization"] == f"Bearer {session.access_token}" and sent["headers"]["apikey"] == ANON_KEY


# ------------------------------------------------------------------ tokens

def test_session_is_kept_while_fresh_and_refreshed_near_expiry(service):
    service.add_user("a@b.co", "correct horse")
    session = accounts.sign_in("a@b.co", "correct horse")
    assert accounts.fresh(session) is session
    renewed = accounts.fresh(session, now=session.expires_at - 10)
    assert renewed is not session and renewed.access_token != session.access_token and renewed.email == "a@b.co"


def test_a_dead_refresh_token_raises(service):
    service.add_user("a@b.co", "correct horse")
    session = accounts.sign_in("a@b.co", "correct horse")
    service.refresh_tokens.clear()
    with pytest.raises(accounts.AccountError):
        accounts.fresh(session, now=session.expires_at + 1)


def test_sign_out_invalidates_the_token_and_never_raises(service):
    service.add_user("a@b.co", "correct horse")
    session = accounts.sign_in("a@b.co", "correct horse")
    accounts.sign_out(session)
    assert session.access_token not in service.tokens
    service.down = True
    accounts.sign_out(session)                                                   # best effort only


def test_session_round_trips_through_a_dict(service):
    service.add_user("a@b.co", "correct horse")
    session = accounts.sign_in("a@b.co", "correct horse")
    assert accounts.Session.from_dict(session.to_dict()) == session


def test_password_reset_looks_the_same_for_unknown_addresses(service):
    accounts.reset_password("nobody@example.com")
    assert service.calls[-1]["url"].endswith("/auth/v1/recover")
    service.down = True
    with pytest.raises(accounts.AccountError):
        accounts.reset_password("a@b.co")


# ------------------------------------------------------------------ saved settings

def core(settings: dict) -> dict:
    """The watchlist and preferences only (the My desk fields are tested separately)."""
    return {"watchlist": settings["watchlist"], "preferences": settings["preferences"]}


def _member(service, email="a@b.co"):
    service.add_user(email, "correct horse")
    return accounts.sign_in(email, "correct horse")


def test_settings_round_trip(service):
    session = _member(service)
    assert core(accounts.load_settings(session)) == {"watchlist": [], "preferences": {}}
    accounts.save_settings(session, watchlist=["aapl", "MY.1155"], preferences={"market": "MY", "period": "6M"})
    assert core(accounts.load_settings(session)) == {"watchlist": ["AAPL", "MY.1155"],
                                                     "preferences": {"market": "MY", "period": "6M"}}


def test_saving_one_part_leaves_the_other_untouched(service):
    session = _member(service)
    accounts.save_settings(session, watchlist=["AAPL"], preferences={"view": "Candlestick"})
    accounts.save_settings(session, watchlist=["MSFT"])
    assert "preferences" not in service.calls[-1]["json"]
    assert core(accounts.load_settings(session)) == {"watchlist": ["MSFT"], "preferences": {"view": "Candlestick"}}


def test_saving_nothing_sends_nothing(service):
    session = _member(service)
    before = len(service.calls)
    accounts.save_settings(session)
    assert len(service.calls) == before


def test_users_cannot_read_or_change_each_others_settings(service):
    alice, bob = _member(service, "alice@b.co"), _member(service, "bob@b.co")
    accounts.save_settings(alice, watchlist=["AAPL"])
    assert accounts.load_settings(bob)["watchlist"] == []
    forged = accounts.Session(bob.access_token, bob.refresh_token, bob.expires_at, alice.user_id, "alice@b.co")
    assert core(accounts.load_settings(forged)) == {"watchlist": [], "preferences": {}}
    with pytest.raises(accounts.AccountError):
        accounts.save_settings(forged, watchlist=["EVIL"])
    assert accounts.load_settings(alice)["watchlist"] == ["AAPL"]


def test_settings_requests_use_the_users_own_token(service):
    session = _member(service)
    accounts.save_settings(session, watchlist=["AAPL"])
    assert service.calls[-1]["headers"]["Authorization"] == f"Bearer {session.access_token}"
    assert service.calls[-1]["headers"]["Prefer"].startswith("resolution=merge-duplicates")


def test_delete_settings(service):
    session = _member(service)
    accounts.save_settings(session, watchlist=["AAPL"])
    accounts.delete_settings(session)
    assert accounts.load_settings(session)["watchlist"] == []


def test_server_data_is_revalidated_on_load(service):
    session = _member(service)
    service.rows[session.user_id] = {"watchlist": ["aapl", "AAPL", "<script>", "x" * 40, 5, "OK.1"] + [f"T{i}" for i in range(50)],
                                     "preferences": {"market": "ZZ", "stock": "bad stock", "period": "10Y",
                                                     "view": "Candlestick", "evil": "<x>"}}
    loaded = accounts.load_settings(session)
    assert loaded["watchlist"][:3] == ["AAPL", "5", "OK.1"] and len(loaded["watchlist"]) == accounts.MAX_WATCHLIST
    assert "<script>" not in loaded["watchlist"]
    assert loaded["preferences"] == {"view": "Candlestick"}


def test_load_tolerates_odd_shapes(service):
    session = _member(service)
    for body in (None, {}, [], ["x"], [{"watchlist": "AAPL", "preferences": "nope"}]):
        service.calls.clear()
        accounts_http = lambda *a, _b=body, **k: (200, _b)
        service_http = accounts._http
        accounts._http = accounts_http
        try:
            assert core(accounts.load_settings(session)) == {"watchlist": [], "preferences": {}}
        finally:
            accounts._http = service_http


def test_clean_helpers():
    assert accounts.clean_watchlist("AAPL") == [] and accounts.clean_watchlist(None) == []
    assert accounts.clean_preferences("x") == {} and accounts.clean_preferences({"stock": "msft"}) == {"stock": "MSFT"}
