"""Interface tests of My desk: the guess card, notes and alert rules, and the My desk page.

Real app, fake Supabase, synthetic prices and a synthetic model result (no network, no models).
"""

import pytest
from streamlit.testing.v1 import AppTest

from fake_supabase import ANON_KEY, BASE, FakeSupabase
from src import accounts, on_demand, risk
from test_dashboard_account import all_text, html_of, sign_in
from test_prediction_visibility import APP_PATH, visible_backend  # noqa: F401  (fixture re-used)


HIGH_OUTLOOK = {"level": "High", "expected_daily_move_pct": 4.2, "usual_daily_move_pct": 3.0,
                "compared_with_usual": "above usual", "as_of": "2026-01-02"}


@pytest.fixture
def service(monkeypatch, visible_backend):
    fake = FakeSupabase()
    monkeypatch.setenv("AUTH_ENABLED", "true")
    monkeypatch.setenv("SUPABASE_URL", BASE)
    monkeypatch.setenv("SUPABASE_ANON_KEY", ANON_KEY)
    monkeypatch.setattr(accounts, "_http", fake)
    monkeypatch.setattr(on_demand, "has_data", lambda ticker, *a, **k: True)       # synthetic frames stand in for saved data
    return fake


def start():
    app = AppTest.from_file(str(APP_PATH), default_timeout=60).run()
    assert not app.exception, [e.message for e in app.exception]
    return app


def member(service):
    user_id = service.add_user("a@b.co", "correct horse")
    app = sign_in(start())
    assert not app.exception
    return app, user_id


def open_desk(app):
    app.session_state["main_view"] = "My desk"
    app.run()
    assert not app.exception, [e.message for e in app.exception]
    return app


# ------------------------------------------------------------------ guests

def test_guest_sees_a_teaser_instead_of_the_guess_buttons(service):
    app = start()
    assert any("Sign in to make your own call" in c.value for c in app.caption)
    assert not [b for b in app.button if b.key and b.key.startswith("guess_")]


def test_guest_opening_my_desk_sees_the_members_only_card(service):
    app = open_desk(start())
    assert "My desk is available after you sign in" in html_of(app)
    assert not any(sub.value in ("Alerts", "You vs the model") for sub in app.subheader)


def test_my_desk_is_not_offered_when_accounts_are_off(monkeypatch, visible_backend):
    app = start()
    assert all("My desk" not in list(c.proto.options) for c in app.get("segmented_control"))
    assert not [e for e in app.expander if e.label == "My notes and alerts"]
    assert not [c for c in app.caption if "make your own call" in c.value]


# ------------------------------------------------------------------ the guess card

def test_member_can_make_a_call_and_it_is_saved_with_the_model_direction(service):
    app, user_id = member(service)
    app.button(key="guess_Bullish_AAPL").click().run()
    assert not app.exception
    saved = [g for g in service.guesses if g["user_id"] == user_id]
    assert len(saved) == 1
    assert saved[0]["ticker"] == "AAPL" and saved[0]["guess"] == "Bullish" and saved[0]["model_direction"] == "Bullish"
    assert saved[0]["input_date"] == "2026-01-02" and saved[0]["target_date"] == "2026-01-05"
    assert any("You called **Up** for 2026-01-05" in w.value for w in app.get_by_key("prediction-panel").markdown)
    assert not [b for b in app.button if b.key and b.key.startswith("guess_")]          # one call per day


def test_down_button_saves_a_bearish_call(service):
    app, user_id = member(service)
    app.button(key="guess_Bearish_AAPL").click().run()
    assert [g["guess"] for g in service.guesses] == ["Bearish"]


def test_no_guess_is_offered_for_an_outdated_forecast(service):
    app, _ = member(service)
    app.selectbox(key="selected_stock").set_value("MSFT").run()                         # fixture marks MSFT 'historical'
    assert not [b for b in app.button if b.key and b.key.startswith("guess_")]


def test_a_failed_save_is_reported_not_crashed(service):
    app, _ = member(service)
    service.down = True
    app.button(key="guess_Bullish_AAPL").click().run()
    assert not app.exception and any("did not answer" in e.value for e in app.error)


# ------------------------------------------------------------------ notes and alert rules

def test_member_saves_a_note_and_rules(service):
    app, user_id = member(service)
    app.text_area(key="desk_note_AAPL").set_value("watching earnings")
    app.checkbox(key="desk_risk_AAPL").check()
    app.checkbox(key="desk_move_on_AAPL").check()
    app.run()
    app.number_input(key="desk_move_AAPL").set_value(6.5)
    app.button(key="desk_save_AAPL").click().run()
    assert not app.exception
    row = service.notes[(user_id, "AAPL")]
    assert row["note"] == "watching earnings" and row["rules"] == {"risk_high": True, "move_pct": 6.5}
    assert any("Saved. Alerts show on My desk." in s.value for s in app.success)


def test_clearing_everything_deletes_the_saved_note(service):
    app, user_id = member(service)
    service.notes[(user_id, "AAPL")] = {"ticker": "AAPL", "note": "old", "rules": {"risk_high": True}}
    app = sign_in(start())                                                              # fresh session sees the saved note
    assert app.text_area(key="desk_note_AAPL").value == "old"
    app.text_area(key="desk_note_AAPL").set_value("")
    app.checkbox(key="desk_risk_AAPL").uncheck()
    app.button(key="desk_save_AAPL").click().run()
    assert (user_id, "AAPL") not in service.notes


def test_guests_do_not_get_the_notes_panel(service):
    assert not [e for e in start().expander if e.label == "My notes and alerts"]


# ------------------------------------------------------------------ the My desk page

def snapshot_row(user_id, service, **overrides):
    entry = {"date": "2025-12-31", "close": 100.0, "risk": "Low", "direction": "Bearish"}
    entry.update(overrides)
    service.rows.setdefault(user_id, {"watchlist": [], "preferences": {}})["last_seen"] = {"AAPL": entry}


def test_first_visit_explains_there_is_nothing_to_compare_yet(service):
    app, _ = member(service)
    open_desk(app)
    assert any("Nothing to compare yet" in i.value for i in app.info)
    assert [b for b in app.button if b.key == "desk_mark_seen"]


def test_changes_since_the_last_visit_are_listed_and_can_be_marked_as_seen(service, monkeypatch):
    monkeypatch.setattr(risk, "risk_outlook", lambda frame: HIGH_OUTLOOK)
    app, user_id = member(service)
    snapshot_row(user_id, service)
    open_desk(app)
    text = html_of(app)
    assert "AAPL: closed up 3.0% since 2025-12-31; risk level went Low → High" in text
    assert "next-day direction forecast changed Bearish → Bullish" in text
    app.button(key="desk_mark_seen").click().run()
    assert service.rows[user_id]["last_seen"]["AAPL"]["date"] == "2026-01-02"
    assert service.rows[user_id]["last_seen"]["AAPL"]["risk"] == "High"
    assert "change_pct" not in str(service.rows[user_id]["last_seen"])
    open_desk(app)
    assert any("Nothing has changed since" in c.value for c in app.caption)


def test_alert_rules_fire_on_my_desk(service, monkeypatch):
    monkeypatch.setattr(risk, "risk_outlook", lambda frame: HIGH_OUTLOOK)
    app, user_id = member(service)
    service.notes[(user_id, "AAPL")] = {"ticker": "AAPL", "note": "", "rules": {"risk_high": True, "move_pct": 0.5}}
    open_desk(app)
    text = html_of(app)
    assert "AAPL: the risk level is High." in text
    assert "AAPL: moved +1.0% in the latest session (your alert is at 0.5%)." in text


def test_no_alerts_message_when_no_rules_are_set(service):
    app, _ = member(service)
    open_desk(app)
    assert any("No alerts right now" in c.value for c in app.caption)


def test_open_guesses_are_scored_when_the_result_is_in_the_saved_data(service):
    app, user_id = member(service)
    service.guesses.append({"user_id": user_id, "id": 7, "ticker": "AAPL", "input_date": "2025-12-30",
                            "target_date": "2025-12-31", "guess": "Bullish", "model_direction": "Bearish",
                            "actual": None})
    service.next_guess_id = 8
    open_desk(app)
    assert service.guesses[0]["actual"] == "Bullish"                                   # 102 > 101 in the fixture
    metrics = {m.label: m.value for m in app.metric}
    assert metrics["You were right"] == "1 of 1" and metrics["Model was right"] == "0 of 1"
    assert metrics["You beat the model"] == "1" and metrics["Waiting for the close"] == "0"


def test_a_guess_whose_day_is_not_saved_yet_stays_open(service):
    app, user_id = member(service)
    app.button(key="guess_Bullish_AAPL").click().run()                                 # target 2026-01-05 is not in the data
    open_desk(app)
    assert service.guesses[0]["actual"] is None
    assert {m.label: m.value for m in app.metric}["Waiting for the close"] == "1"


def test_watchlist_table_shows_notes_and_the_scorecard_explains_itself(service):
    app, user_id = member(service)
    service.notes[(user_id, "AAPL")] = {"ticker": "AAPL", "note": "earnings on Thursday", "rules": {}}
    open_desk(app)
    glance = [d.value for d in app.dataframe if "My note" in d.value.columns][0]
    assert glance.loc[glance["Stock"] == "AAPL", "My note"].iloc[0] == "earnings on Thursday"
    assert any("for learning, not advice" in c.value for c in app.caption)


def test_my_desk_survives_an_account_service_outage(service):
    app, _ = member(service)
    service.down = True
    open_desk(app)
    assert not app.exception and any("did not answer" in e.value for e in app.error)


def test_signing_out_clears_cached_account_data(service):
    app, user_id = member(service)
    service.notes[(user_id, "AAPL")] = {"ticker": "AAPL", "note": "private", "rules": {}}
    open_desk(app)
    app.button(key="account_signout").click().run()
    assert "_desk_cache" not in app.session_state
    assert "private" not in all_text(app)
