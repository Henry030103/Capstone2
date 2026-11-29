"""Tests of the My desk parts of the account client (last seen, notes and alert rules, guesses)."""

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


def member(service, email="a@b.co"):
    service.add_user(email, "correct horse")
    return accounts.sign_in(email, "correct horse")


# ------------------------------------------------------------------ validation helpers

def test_note_is_trimmed_capped_and_stripped_of_control_characters():
    assert accounts.clean_note("  hi\x00 there\x07  ") == "hi there"
    assert accounts.clean_note("a\nb") == "a\nb"
    assert len(accounts.clean_note("x" * 900)) == accounts.MAX_NOTE_CHARS
    assert accounts.clean_note(None) == ""


@pytest.mark.parametrize("raw, expected", [
    ({"risk_high": True, "move_pct": 5}, {"risk_high": True, "move_pct": 5.0}),
    ({"risk_high": 0, "move_pct": "7.5"}, {"risk_high": False, "move_pct": 7.5}),
    ({"move_pct": 0.1}, {"risk_high": False, "move_pct": None}),
    ({"move_pct": 80}, {"risk_high": False, "move_pct": None}),
    ({"move_pct": float("nan")}, {"risk_high": False, "move_pct": None}),
    ({"move_pct": "abc"}, {"risk_high": False, "move_pct": None}),
    ("nonsense", {"risk_high": False, "move_pct": None}),
])
def test_alert_rules_are_validated(raw, expected):
    assert accounts.clean_rules(raw) == expected


def test_snapshot_is_validated():
    raw = {"aapl": {"date": "2026-11-27", "close": "358.5", "risk": "High", "direction": "Bearish"},
           "BAD TICKER": {"close": 1}, "MSFT": "not a dict",
           "X": {"date": "garbage", "close": float("inf"), "risk": "Extreme", "direction": "Sideways"}}
    assert accounts.clean_snapshot(raw) == {
        "AAPL": {"date": "2026-11-27", "close": 358.5, "risk": "High", "direction": "Bearish"},
        "X": {"date": None, "close": None, "risk": None, "direction": None}}
    assert accounts.clean_snapshot("x") == {}
    big = {f"T{i}": {"close": 1} for i in range(100)}
    assert len(accounts.clean_snapshot(big)) == accounts.MAX_WATCHLIST


# ------------------------------------------------------------------ last seen

def test_last_seen_round_trip_and_partial_saves(service):
    session = member(service)
    accounts.save_settings(session, watchlist=["AAPL"])
    accounts.save_settings(session, last_seen={"AAPL": {"date": "2026-11-27", "close": 358.54, "risk": "Medium",
                                                         "direction": "Bearish", "change_pct": 9.9}})
    loaded = accounts.load_settings(session)
    assert loaded["watchlist"] == ["AAPL"]
    assert loaded["last_seen"] == {"AAPL": {"date": "2026-11-27", "close": 358.54, "risk": "Medium",
                                            "direction": "Bearish"}}
    assert loaded["last_seen_at"] is not None and len(loaded["last_seen_at"]) == 10
    assert "change_pct" not in str(service.rows[session.user_id]["last_seen"])


# ------------------------------------------------------------------ notes

def test_note_round_trip_update_and_delete(service):
    session = member(service)
    assert accounts.load_notes(session) == {}
    accounts.save_note(session, "aapl", "watching earnings", {"risk_high": True, "move_pct": 5})
    assert accounts.load_notes(session) == {"AAPL": {"note": "watching earnings",
                                                     "rules": {"risk_high": True, "move_pct": 5.0}}}
    accounts.save_note(session, "AAPL", "changed", {})
    assert accounts.load_notes(session)["AAPL"]["note"] == "changed"
    accounts.delete_note(session, "AAPL")
    assert accounts.load_notes(session) == {}


def test_bad_ticker_is_refused_before_any_request(service):
    session = member(service)
    before = len(service.calls)
    with pytest.raises(accounts.AccountError) as error:
        accounts.save_note(session, "bad ticker!", "x", {})
    assert error.value.code == "bad_ticker" and len(service.calls) == before


def test_one_user_cannot_read_or_overwrite_anothers_notes(service):
    alice, bob = member(service, "alice@b.co"), member(service, "bob@b.co")
    accounts.save_note(alice, "AAPL", "alice private", {})
    assert accounts.load_notes(bob) == {}
    forged = accounts.Session(bob.access_token, bob.refresh_token, bob.expires_at, alice.user_id, "alice@b.co")
    assert accounts.load_notes(forged) == {}
    with pytest.raises(accounts.AccountError):
        accounts.save_note(forged, "AAPL", "bob overwrote", {})
    assert accounts.load_notes(alice)["AAPL"]["note"] == "alice private"


def test_server_note_data_is_revalidated(service):
    session = member(service)
    service.notes[(session.user_id, "AAPL")] = {"ticker": "AAPL", "note": "x" * 900, "rules": {"move_pct": 999}}
    service.notes[(session.user_id, "bad ticker")] = {"ticker": "bad ticker", "note": "n", "rules": {}}
    loaded = accounts.load_notes(session)
    assert list(loaded) == ["AAPL"] and len(loaded["AAPL"]["note"]) == accounts.MAX_NOTE_CHARS
    assert loaded["AAPL"]["rules"]["move_pct"] is None


# ------------------------------------------------------------------ guesses

def test_guess_round_trip_duplicate_ignored_and_resolved(service):
    session = member(service)
    accounts.add_guess(session, "aapl", "2026-11-27", "2026-11-30", "Bullish", "Bearish")
    accounts.add_guess(session, "AAPL", "2026-11-27", "2026-11-30", "Bearish", "Bearish")      # same day: ignored
    guesses = accounts.load_guesses(session)
    assert len(guesses) == 1 and guesses[0]["guess"] == "Bullish" and guesses[0]["actual"] is None
    accounts.resolve_guess(session, guesses[0]["id"], "Bearish")
    assert accounts.load_guesses(session)[0]["actual"] == "Bearish"


def test_guess_validation(service):
    session = member(service)
    for bad in (("AAPL", "2026-11-27", "2026-11-30", "Sideways", None), ("AAPL", "x", "2026-11-30", "Bullish", None),
                ("bad ticker", "2026-11-27", "2026-11-30", "Bullish", None)):
        with pytest.raises(accounts.AccountError):
            accounts.add_guess(session, *bad)
    with pytest.raises(accounts.AccountError):
        accounts.resolve_guess(session, 1, "Maybe")
    assert not [c for c in service.calls if "user_guesses" in c["url"]]


def test_model_direction_outside_the_allowed_values_is_dropped(service):
    session = member(service)
    accounts.add_guess(session, "AAPL", "2026-11-27", "2026-11-30", "Bullish", "Maybe")
    assert accounts.load_guesses(session)[0]["model_direction"] is None


def test_guesses_are_private_and_newest_first(service):
    alice, bob = member(service, "alice@b.co"), member(service, "bob@b.co")
    accounts.add_guess(alice, "AAPL", "2026-11-25", "2026-11-26", "Bullish", None)
    accounts.add_guess(alice, "MSFT", "2026-11-26", "2026-11-27", "Bearish", None)
    assert [g["ticker"] for g in accounts.load_guesses(alice)] == ["MSFT", "AAPL"]
    assert accounts.load_guesses(bob) == []
    mine = accounts.load_guesses(alice)[0]
    accounts.resolve_guess(bob, mine["id"], "Bullish")                       # Bob cannot change Alice's row
    assert accounts.load_guesses(alice)[0]["actual"] is None


def test_server_guess_rows_are_revalidated(service):
    session = member(service)
    service.guesses += [
        {"user_id": session.user_id, "id": 1, "ticker": "AAPL", "input_date": "2026-11-26", "target_date": "2026-11-27",
         "guess": "Bullish", "model_direction": "Bearish", "actual": "Banana"},
        {"user_id": session.user_id, "id": 2, "ticker": "AAPL", "input_date": "bad", "target_date": "2026-11-27",
         "guess": "Bullish"},
        {"user_id": session.user_id, "id": 3, "ticker": "AAPL", "input_date": "2026-11-26", "target_date": "2026-11-28",
         "guess": "Banana"}]
    loaded = accounts.load_guesses(session)
    assert len(loaded) == 1 and loaded[0]["actual"] is None
