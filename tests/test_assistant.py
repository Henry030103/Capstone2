"""Stage 8 assistant with a fake AI: grounding, rules, limits, errors and the tab. No network calls."""

from dataclasses import replace
from datetime import date, datetime, timezone
import json

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from config.features import FEATURE_COLUMNS
from src import assistant, prediction
from src.market_calendar import expected_sessions


NOW = datetime(2026, 3, 3, 1, 0, tzinfo=timezone.utc)
FAKE_KEY = "test-key-never-real-123"


class FakeProvider:
    name, model = "fake", "fake-model"

    def __init__(self, text="AAPL is Bearish at 51.0% for 2026-03-03.", truncated=False):
        self.text, self.truncated, self.calls = text, truncated, []

    def generate(self, system, messages, max_output_tokens):
        self.calls.append({"system": system, "messages": messages, "max_output_tokens": max_output_tokens})
        return {"text": self.text, "truncated": self.truncated}


def settings(**changes):
    base = assistant.Settings(provider="gemini", model="gemini-test", api_key=FAKE_KEY,
                              fallback_models=("gemini-backup",), max_question_chars=500,
                              max_output_tokens=2048, history_turns=4, session_question_limit=20,
                              cooldown_seconds=5, daily_limit=200, timeout_ms=30_000, log_chats=False)
    return replace(base, **changes)


def frame(ticker="AAPL", count=80):
    days = expected_sessions(date(2025, 11, 3), date(2026, 3, 2))[-count:]
    close = 100 + np.arange(len(days)) * .2 + np.sin(np.arange(len(days)))
    return pd.DataFrame({"Date": pd.to_datetime(days), "Ticker": ticker, "Open": close - .1, "High": close + 2,
                         "Low": close - 2, "Close": close, "Volume": 1000 + np.arange(len(days))})


def forecast_result():
    features = {name: 0.01 for name in FEATURE_COLUMNS if name != "bb_position"}
    return {"status": "available", "ticker": "AAPL", "direction": "Bearish", "probability": .51,
            "probabilities": {"Bearish": .51, "Bullish": .49}, "input_date": "2026-03-02",
            "target_date": "2026-03-03", "freshness": "Up to date - completed daily data",
            "generated_at_local": "2026-03-03T09:00:00+08:00", "model_version": "synthetic-v1",
            "model_type": "LogisticRegression", "model_revision": "rev", "monitoring_revision": "mon",
            "explanation_input": {**features, "Ticker": "AAPL"}}


@pytest.fixture
def fake_model(monkeypatch):
    from src import dashboard_explanations, explanations
    monkeypatch.setattr(prediction, "load_active_metadata", lambda: {
        "model_type": "LogisticRegression", "model_version": "synthetic-v1", "supported_tickers": ["AAPL"],
        "final_test_metrics": {"overall": {"macro_f1": .498804, "balanced_accuracy": .502949}},
        "test_coverage": {"target_start": "2024-07-16", "target_end": "2025-12-31"}})
    monkeypatch.setattr(explanations, "source_reference", lambda: {"model": "synthetic"})
    monkeypatch.setattr(dashboard_explanations, "_explanation", lambda ref, snap: {
        "base_value": .002, "score": -.04, "bullish_probability": .49,
        "features": [{"feature": "macd", "name": "MACD (USD)", "value": 4.2, "contribution": -.058},
                     {"feature": "return_1d", "name": "One-day return", "value": -.0098, "contribution": .029},
                     {"feature": "rsi14", "name": "Wilder RSI (14)", "value": 57.2, "contribution": .0004}]})


# --------------------------------------------------------------------------- facts packet

def test_facts_packet_uses_saved_forecast_and_explanation(fake_model):
    facts = assistant.build_facts("AAPL", frame(), {"quality_report": {"status": "passed"}}, "mon",
                                  now=NOW, prediction_result=forecast_result())
    json.dumps(facts, allow_nan=False)                       # fully serialisable, no NaN
    forecast = facts["forecast"]
    assert forecast["available"] and forecast["predicted_direction"] == "Bearish"
    assert forecast["probability_of_predicted_direction"] == .51
    assert (forecast["input_trading_date"], forecast["target_trading_date"]) == ("2026-03-02", "2026-03-03")
    contributions = facts["explanation"]["contributions_largest_first"]
    assert [c["indicator"] for c in contributions] == ["MACD (USD)", "One-day return", "Wilder RSI (14)"]
    assert contributions[0]["pushes_toward"] == "Bearish" and contributions[1]["pushes_toward"] == "Bullish"
    assert facts["latest_session"]["latest_saved_session"] == "2026-03-02"
    assert facts["latest_indicators"]["values"]["Wilder RSI (14) (points)"] is not None
    assert facts["model_evaluation"]["final_test_macro_f1"] == 0.499          # rounded as shown on the dashboard
    assert facts["signal_history"]["recorded"]["total"] == 0
    assert "news" in facts["not_provided"]
    assert assistant.facts_stamp(facts) == "AAPL · data up to 2026-03-02 · model synthetic-v1"


def test_unlisted_stock_has_no_forecast(fake_model):
    facts = assistant.build_facts("ZZZZQ", frame("ZZZZQ"), {}, "mon", now=NOW)
    assert facts["stock"]["prediction_support"].startswith("not a listed US stock")
    assert facts["forecast"]["available"] is False and "not a listed US stock" in facts["forecast"]["reason"]
    assert facts["explanation"]["available"] is False
    assert facts["signal_history"]["available"] is False


def test_applied_stock_forecast_carries_scope_evidence_and_range_warning(fake_model):
    result = {**forecast_result(), "ticker": "TSLA", "scope": "applied",
              "explanation_input": {**forecast_result()["explanation_input"], "Ticker": "TSLA"},
              "input_range": {"max_sd": 74.5, "extreme": [{"feature": "macd", "name": "MACD (USD)", "sd": 74.5}]}}
    facts = assistant.build_facts("TSLA", frame("TSLA"), {}, "mon", now=NOW, prediction_result=result)
    forecast = facts["forecast"]
    assert forecast["available"] and forecast["scope"] == "applied"
    assert "tested on 50 other US stocks" in forecast["evidence_for_this_scope"]
    assert forecast["applied_model_test"]["accuracy"] > 0.52 and forecast["inputs_far_outside_training_range"]
    assert facts["stock"]["prediction_support"].startswith("applied model")


def test_unavailable_prediction_reason_is_passed_through(fake_model):
    result = {"status": "unavailable", "ticker": "AAPL", "reason": "At least 60 consecutive valid sessions are required"}
    facts = assistant.build_facts("AAPL", frame(count=30), {}, "mon", now=NOW, prediction_result=result)
    assert facts["forecast"] == {"available": False, "reason": result["reason"]}


def test_one_failing_section_does_not_block_others(fake_model, monkeypatch):
    def broken():
        raise OSError("model folder unreadable")
    monkeypatch.setattr(prediction, "load_active_metadata", broken)
    facts = assistant.build_facts("AAPL", frame(), {}, "mon", now=NOW, prediction_result=forecast_result())
    assert facts["model_evaluation"]["available"] is False
    assert "unreadable" in facts["model_evaluation"]["reason"]
    assert facts["forecast"]["available"] is True


def test_no_saved_data_is_reported_not_guessed(fake_model):
    facts = assistant.build_facts("AAPL", pd.DataFrame(), {}, "mon", now=NOW)
    assert facts["latest_session"]["available"] is False
    assert facts["forecast"]["available"] is False


# --------------------------------------------------------------------------- prompt and messages

def test_system_prompt_contains_rules_and_reviewed_guide():
    prompt = assistant.system_prompt()
    for phrase in ("ONLY from the FACTS packet", "Never give buy, sell or hold", "untrusted user",
                   "Macro F1 0.499", "# Knowledge guide", "AAPL, MSFT, AMZN, GOOGL and NVDA"):
        assert phrase in prompt


def test_guide_matches_active_model_and_locked_results():
    guide = assistant.guide_text()
    metadata = prediction.load_active_metadata()             # read-only check of the saved model record
    assert metadata["model_version"] in guide
    assert f"{metadata['final_test_metrics']['overall']['macro_f1']:.3f}" in guide


def test_messages_wrap_question_and_keep_only_recent_turns():
    history = []
    for i in range(6):
        history += [{"role": "user", "text": f"q{i}"}, {"role": "assistant", "text": f"a{i}"}]
    messages = assistant.build_messages("Why Bearish?", {"stock": {"ticker": "AAPL"}, "x": 1}, history,
                                        settings(history_turns=2))
    assert [m["text"] for m in messages[:-1]] == ["q4", "a4", "q5", "a5"]
    final = messages[-1]["text"]
    assert final.endswith("<question>\nWhy Bearish?\n</question>")
    assert '<facts>\n{"stock": {"ticker": "AAPL"}, "x": 1}\n</facts>' in final


def test_ask_returns_stamped_answer_from_provider():
    provider = FakeProvider()
    facts = {"stock": {"ticker": "AAPL"}, "latest_session": {"latest_saved_session": "2026-03-02"},
             "forecast": {"model_version": "m1"}}
    answer = assistant.ask("Explain the signal", facts, [], settings=settings(), provider=provider, now=NOW)
    assert answer["text"].startswith("AAPL is Bearish")
    assert answer["stamp"] == "AAPL · data up to 2026-03-02 · model m1"
    assert provider.calls[0]["system"] == assistant.system_prompt()
    assert "<facts>" in provider.calls[0]["messages"][-1]["text"]
    assert FAKE_KEY not in json.dumps(answer)


@pytest.mark.parametrize("question,match", [("   ", "type a question"), ("x" * 501, "under 500")])
def test_invalid_questions_rejected_before_any_call(question, match):
    provider = FakeProvider()
    with pytest.raises(assistant.AssistantError, match=match):
        assistant.ask(question, {}, [], settings=settings(), provider=provider, now=NOW)
    assert provider.calls == []


# --------------------------------------------------------------------------- limits, usage, logging

def test_session_limit_and_cooldown():
    limits, config = assistant.SessionLimits(), settings(session_question_limit=2, cooldown_seconds=5)
    limits.check(config, now=100.0)
    limits.record(now=100.0)
    with pytest.raises(assistant.AssistantError, match="wait 3 second"):
        limits.check(config, now=102.0)
    limits.check(config, now=105.0)
    limits.record(now=105.0)
    with pytest.raises(assistant.AssistantError, match="limit of 2"):
        limits.check(config, now=200.0)


def test_daily_cap_counts_per_pacific_day():
    config, provider = settings(daily_limit=2), FakeProvider()
    for _ in range(2):
        assistant.ask("q", {}, [], settings=config, provider=provider, now=NOW)
    with pytest.raises(assistant.AssistantError) as caught:
        assistant.ask("q", {}, [], settings=config, provider=provider, now=NOW)
    assert caught.value.kind == "daily_cap" and len(provider.calls) == 2
    next_day = datetime(2026, 3, 4, 9, 0, tzinfo=timezone.utc)   # 01:00 Pacific on 4 March
    assistant.ask("q", {}, [], settings=config, provider=provider, now=next_day)
    assert assistant.daily_usage(next_day) == 1


def test_chat_log_off_by_default_and_never_contains_key(isolated_assistant):
    assistant.ask("q", {"stock": {"ticker": "AAPL"}}, [], settings=settings(), provider=FakeProvider(), now=NOW)
    assert not (isolated_assistant / "chat_log.jsonl").exists()
    assistant.ask("Why?", {"stock": {"ticker": "AAPL"}}, [], settings=settings(log_chats=True),
                  provider=FakeProvider(), now=NOW)
    text = (isolated_assistant / "chat_log.jsonl").read_text(encoding="utf-8")
    entry = json.loads(text.strip())
    assert entry["question"] == "Why?" and entry["stock"] == "AAPL"
    assert FAKE_KEY not in text


def test_settings_treat_placeholder_key_as_not_configured(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "paste-your-key-here")
    loaded = assistant.load_settings()
    assert not loaded.configured
    with pytest.raises(assistant.AssistantError) as caught:
        assistant.make_provider(loaded)
    assert caught.value.kind == "not_configured"


def test_settings_read_optional_overrides(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    monkeypatch.setenv("ASSISTANT_DAILY_LIMIT", "15")
    monkeypatch.setenv("ASSISTANT_LOG_CHATS", "true")
    monkeypatch.setenv("ASSISTANT_MODEL", "gemini-3.5-flash-lite")
    loaded = assistant.load_settings()
    assert loaded.configured and loaded.daily_limit == 15 and loaded.log_chats
    assert loaded.model == "gemini-3.5-flash-lite"
    assert FAKE_KEY not in repr(assistant.SessionLimits().__dict__)


def test_unsupported_provider_is_explained():
    with pytest.raises(assistant.AssistantError, match="not supported yet"):
        assistant.make_provider(settings(provider="claude"))


# --------------------------------------------------------------------------- Gemini adapter (no network)

class FakeModels:
    """Returns/raises ``outcome`` for every model, or per model when given a dict."""

    def __init__(self, outcome):
        self.outcome, self.calls = outcome, []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        outcome = self.outcome.get(kwargs["model"]) if isinstance(self.outcome, dict) else self.outcome
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def gemini(outcome, models_used=("gemini-test",)):
    provider = assistant.GeminiProvider(FAKE_KEY, list(models_used), 30_000)
    models = FakeModels(outcome)
    provider._client = type("FakeClient", (), {"models": models})()
    return provider, models


def response(text="An answer", finish="STOP", blocked=None):
    from google.genai import types
    return types.GenerateContentResponse(
        candidates=[types.Candidate(content=types.Content(role="model", parts=[types.Part(text=text)]) if text else None,
                                    finish_reason=finish)],
        prompt_feedback=types.GenerateContentResponsePromptFeedback(block_reason=blocked) if blocked else None)


def test_gemini_request_shape_and_answer():
    provider, models = gemini(response("Grounded answer"))
    result = provider.generate("SYSTEM", [{"role": "user", "text": "q1"}, {"role": "assistant", "text": "a1"},
                                          {"role": "user", "text": "q2"}], 2048)
    assert result == {"text": "Grounded answer", "truncated": False, "model": "gemini-test", "fallback_used": False}
    call = models.calls[0]
    assert call["model"] == "gemini-test"
    assert [c.role for c in call["contents"]] == ["user", "model", "user"]
    assert call["config"].system_instruction == "SYSTEM"
    assert call["config"].max_output_tokens == 2048
    assert call["config"].thinking_config.thinking_level.value == "LOW"
    assert not call["config"].tools                          # no tools: the model cannot act


def test_gemini_truncated_answer_is_flagged():
    provider, _ = gemini(response("Partial", finish="MAX_TOKENS"))
    assert provider.generate("S", [{"role": "user", "text": "q"}], 10)["truncated"] is True


@pytest.mark.parametrize("outcome,kind", [
    (response(None, finish="SAFETY"), "blocked"),
    (response("x", blocked="SAFETY"), "blocked"),
    (response(None, finish="STOP"), "empty"),
])
def test_gemini_blocked_or_empty_answers(outcome, kind):
    provider, _ = gemini(outcome)
    with pytest.raises(assistant.AssistantError) as caught:
        provider.generate("S", [{"role": "user", "text": "q"}], 10)
    assert caught.value.kind == kind


def api_error(code, status, message):
    from google.genai import errors
    cls = errors.ClientError if code < 500 else errors.ServerError
    return cls(code, {"error": {"code": code, "status": status, "message": message}})


@pytest.mark.parametrize("error,kind", [
    (api_error(429, "RESOURCE_EXHAUSTED", "Quota exceeded for metric generate_requests_per_day"), "quota"),
    (api_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key. API_KEY_INVALID"), "auth"),
    (api_error(403, "PERMISSION_DENIED", "denied"), "auth"),
    (api_error(404, "NOT_FOUND", "models/gemini-test is not found"), "model"),
    (api_error(400, "INVALID_ARGUMENT", "bad request"), "provider"),
    (api_error(503, "UNAVAILABLE", "This model is currently experiencing high demand."), "busy"),
    (api_error(500, "INTERNAL", "internal"), "provider"),
])
def test_gemini_errors_become_safe_messages(error, kind):
    provider, _ = gemini(error)
    with pytest.raises(assistant.AssistantError) as caught:
        provider.generate("S", [{"role": "user", "text": "q"}], 10)
    assert caught.value.kind == kind
    assert FAKE_KEY not in caught.value.message
    assert "Quota exceeded for metric" not in caught.value.message   # raw provider details are not shown


@pytest.mark.parametrize("failure", [
    api_error(503, "UNAVAILABLE", "high demand"),
    api_error(429, "RESOURCE_EXHAUSTED", "quota"),
])
def test_busy_or_exhausted_model_falls_back_to_backup(failure):
    provider, models = gemini({"gemini-test": failure, "gemini-backup": response("Backup answer")},
                              ("gemini-test", "gemini-backup"))
    result = provider.generate("S", [{"role": "user", "text": "q"}], 10)
    assert result["text"] == "Backup answer"
    assert result["model"] == "gemini-backup" and result["fallback_used"] is True
    assert [call["model"] for call in models.calls] == ["gemini-test", "gemini-backup"]


@pytest.mark.parametrize("failure", [
    api_error(504, "DEADLINE_EXCEEDED", "Deadline expired before operation could complete."),
    api_error(500, "INTERNAL", "internal"),
])
def test_server_side_failure_falls_back_to_backup(failure):
    provider, models = gemini({"gemini-test": failure, "gemini-backup": response("Backup answer")},
                              ("gemini-test", "gemini-backup"))
    result = provider.generate("S", [{"role": "user", "text": "q"}], 10)
    assert result["text"] == "Backup answer" and result["fallback_used"] is True
    assert [call["model"] for call in models.calls] == ["gemini-test", "gemini-backup"]


def test_no_fallback_for_errors_a_backup_cannot_fix():
    provider, models = gemini({"gemini-test": api_error(403, "PERMISSION_DENIED", "denied"),
                               "gemini-backup": response("unused")}, ("gemini-test", "gemini-backup"))
    with pytest.raises(assistant.AssistantError) as caught:
        provider.generate("S", [{"role": "user", "text": "q"}], 10)
    assert caught.value.kind == "auth" and len(models.calls) == 1


def test_all_models_busy_reports_last_error():
    busy = api_error(503, "UNAVAILABLE", "high demand")
    provider, models = gemini(busy, ("gemini-test", "gemini-backup"))
    with pytest.raises(assistant.AssistantError) as caught:
        provider.generate("S", [{"role": "user", "text": "q"}], 10)
    assert caught.value.kind == "busy" and len(models.calls) == 2


def test_answer_reports_the_model_that_actually_replied():
    class Backup(FakeProvider):
        def generate(self, *args):
            return {"text": "ok", "truncated": False, "model": "gemini-backup", "fallback_used": True}
    answer = assistant.ask("q", {"stock": {"ticker": "AAPL"}}, [], settings=settings(), provider=Backup(), now=NOW)
    assert answer["model"] == "gemini-backup" and answer["fallback_used"] is True


def test_default_settings_include_a_backup_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    loaded = assistant.load_settings()
    assert loaded.model == "gemini-3.8-flash"
    assert loaded.fallback_models == ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite")
    monkeypatch.setenv("ASSISTANT_FALLBACK_MODELS", "a, b")
    assert assistant.load_settings().fallback_models == ("a", "b")


def test_gemini_timeout_and_network_failures():
    import httpx2
    provider, _ = gemini(httpx2.ReadTimeout("timed out"))
    with pytest.raises(assistant.AssistantError) as caught:
        provider.generate("S", [{"role": "user", "text": "q"}], 10)
    assert caught.value.kind == "timeout"
    provider, _ = gemini(httpx2.ConnectError("no route"))
    with pytest.raises(assistant.AssistantError) as caught:
        provider.generate("S", [{"role": "user", "text": "q"}], 10)
    assert caught.value.kind == "network"


# --------------------------------------------------------------------------- floating assistant widget

from src import dashboard_assistant as widget

WIDGET_APP = """
import pandas as pd
import streamlit as st
from src.dashboard_assistant import render_assistant_widget
ticker = st.session_state.get("test_ticker", "AAPL")
frame = pd.DataFrame({"Date": pd.to_datetime(["2026-03-02"]), "Ticker": [ticker], "Close": [100.0]})
render_assistant_widget(ticker, frame, {}, "mon")
"""


def widget_app():
    return AppTest.from_string(WIDGET_APP, default_timeout=30).run()


def configured(monkeypatch, provider=None):
    monkeypatch.setenv("GEMINI_API_KEY", FAKE_KEY)
    provider = provider or FakeProvider("MACD is $4.21 and pushes toward Bearish.")
    monkeypatch.setattr(assistant, "make_provider", lambda s: provider)
    monkeypatch.setattr(assistant, "build_facts", lambda ticker, *a, **k: {
        "stock": {"ticker": ticker}, "latest_session": {"latest_saved_session": "2026-03-02"},
        "forecast": {"model_version": "m1"}})
    return provider


def texts(app):
    return " ".join(e.value for e in list(app.markdown) + list(app.caption)) + " " + " ".join(
        str(e.proto.body) for e in app.get("html"))


def test_conversation_state_logic():
    state = widget.new_state()
    first = widget.new_conversation(state)
    assert widget.new_conversation(state) is first                 # an empty chat is reused
    widget.follow_stock(first, "AAPL")
    first["messages"] += [{"role": "user", "text": "Why is AAPL Bearish today?"},
                          {"role": "assistant", "text": "Because...", "stamp": "s", "model": "m"},
                          {"role": "assistant", "text": "quota", "error": True}]
    widget.follow_stock(first, "MSFT")
    assert first["messages"][-1] == {"role": "note", "text": "Now discussing MSFT"}
    assert [m["role"] for m in widget.model_history(first)] == ["user", "assistant"]   # no notes or errors
    second = widget.new_conversation(state)
    assert second is not first and state["current"] == second["id"]
    assert widget.past_conversations(state) == [first]            # empty chats are not listed
    assert widget.title_of(first) == "Why is AAPL Bearish today?"
    first["messages"][0]["text"] = "x" * 80
    assert len(widget.title_of(first)) == widget.TITLE_LENGTH and widget.title_of(first).endswith("…")


def test_closed_widget_shows_only_launcher_with_hover_greeting():
    app = widget_app()
    assert not app.exception
    assert app.button(key="assistant-launch") is not None
    html = texts(app)
    assert "Hi there! How can I help today?" in html and "ma-bubble" in html
    assert len(app.chat_input) == 0                                # panel closed: no chat box


def test_open_panel_without_key_shows_setup_inside_panel():
    app = widget_app()
    app.button(key="assistant-launch").click().run()
    assert not app.exception
    assert "not set up yet" in " ".join(item.value for item in app.info)
    assert len(app.chat_input) == 0
    assert app.button(key="assistant-close") is not None


def test_panel_greeting_suggestion_answer_and_stamp(monkeypatch):
    provider = configured(monkeypatch)
    app = widget_app()
    app.button(key="assistant-launch").click().run()
    html = texts(app)
    assert "Talking about <b>AAPL</b> · data up to 2026-03-02" in html
    assert "Decision-support only, not financial advice" in html
    assert len(app.chat_input) == 1
    app.button(key="assistant-suggest-0").click().run()          # "Explain this stock's current signal."
    assert not app.exception, [e.message for e in app.exception]
    shown = texts(app)
    assert "Explain this stock" in shown and r"\$4.21" in shown
    assert "AAPL · data up to 2026-03-02 · model m1 · fake-model" in shown
    assert "1 of 20 questions used" in shown
    assert provider.calls and FAKE_KEY not in shown


def test_typed_question_history_new_chat_and_reopen(monkeypatch):
    configured(monkeypatch)
    app = widget_app()
    app.button(key="assistant-launch").click().run()
    app.chat_input(key="assistant-input").set_value("How accurate is this model?").run()
    assert "How accurate is this model?" in texts(app)
    app.button(key="assistant-new").click().run()                # fresh chat shows the greeting again
    assert "Hi there! How can I help today?" in texts(app)
    app.button(key="assistant-history").click().run()
    history_text = " ".join(b.label for b in app.button)
    assert "How accurate is this model?" in history_text and "1 answer" in history_text
    state = app.session_state[widget.STATE_KEY]
    first_id = widget.past_conversations(state)[0]["id"]
    app.button(key=f"assistant-open-{first_id}").click().run()
    assert "How accurate is this model?" in texts(app) and len(app.chat_input) == 1
    app.button(key="assistant-close").click().run()
    assert app.button(key="assistant-launch") is not None and len(app.chat_input) == 0


def test_conversation_follows_selected_stock(monkeypatch):
    configured(monkeypatch)
    monkeypatch.setitem(assistant.DEFAULTS, "cooldown_seconds", 0)
    app = widget_app()
    app.button(key="assistant-launch").click().run()
    app.chat_input(key="assistant-input").set_value("Explain the signal").run()
    app.session_state["test_ticker"] = "MSFT"
    app.run()
    assert "Talking about <b>MSFT</b>" in texts(app)
    app.chat_input(key="assistant-input").set_value("And now?").run()
    assert "MSFT · data up to 2026-03-02" in texts(app)
    messages = widget.current_conversation(app.session_state[widget.STATE_KEY])["messages"]
    assert [m["role"] for m in messages] == ["user", "assistant", "note", "user", "assistant"]
    assert messages[2]["text"] == "Now discussing MSFT"
    assert messages[1]["stamp"].startswith("AAPL") and messages[4]["stamp"].startswith("MSFT")


def test_cooldown_blocks_rapid_second_question(monkeypatch):
    configured(monkeypatch)
    app = widget_app()
    app.button(key="assistant-launch").click().run()
    app.chat_input(key="assistant-input").set_value("First").run()
    app.chat_input(key="assistant-input").set_value("Second").run()
    assert "Please wait" in " ".join(item.value for item in app.warning)


def test_friendly_error_is_shown_and_not_kept(monkeypatch):
    class Failing(FakeProvider):
        def generate(self, *args):
            raise assistant.AssistantError("quota", assistant.QUOTA_MESSAGE)
    configured(monkeypatch, Failing())
    app = widget_app()
    app.button(key="assistant-launch").click().run()
    app.chat_input(key="assistant-input").set_value("Hello?").run()
    assert not app.exception
    assert "free Gemini usage limit" in " ".join(item.value for item in app.warning)
    state = app.session_state[widget.STATE_KEY]
    assert widget.current_conversation(state)["messages"] == []   # failed attempt not stored


def test_dashboard_no_longer_has_assistant_tab():
    from pathlib import Path
    source = Path("src/dashboard.py").read_text(encoding="utf-8")
    assert '"Assistant"' not in source and "render_assistant_widget(ticker, frame, metadata, revision)" in source


# --------------------------------------------------------------------------- Stage 9: any listed US stock

def test_facts_for_listed_monitoring_only_stock_use_directory_details(fake_model):
    facts = assistant.build_facts("TSLA", frame("TSLA"), {"listed_after_coverage_start": True}, "mon", now=NOW)
    stock = facts["stock"]
    assert stock["company"] == "Tesla, Inc." and stock["exchange"] == "Nasdaq" and stock["market"] == "United States"
    assert stock["prediction_support"].startswith("applied model")
    assert facts["latest_session"]["history_note"].startswith("listed after 2016")
    assert facts["latest_session"]["saved_trading_sessions"] == 80


def test_rules_cover_other_stocks_applied_model_and_confidence():
    prompt = assistant.system_prompt()
    assert "ask them to select that stock in the sidebar first" in prompt
    assert "Never describe another stock from memory" in prompt
    assert "applied to this stock" in prompt and "not validated for this" in prompt
    assert "exaggerated" in prompt and 'Never describe a forecast as "strong"' in prompt
    assert "Applied model" in assistant.guide_text()


def test_facts_include_risk_outlook_with_its_own_reliability(fake_model):
    facts = assistant.build_facts("AAPL", frame(), {}, "mon", now=NOW, prediction_result=forecast_result())
    outlook = facts["risk_outlook"]
    assert outlook["available"] and outlook["level"] in {"Low", "Medium", "High"}
    assert outlook["reliability"] == "Moderate"                      # evaluated stock
    assert outlook["meaning"].startswith("size of likely daily price swings")
    assert "risk outlook" in assistant.system_prompt() and "Risk outlook" in assistant.guide_text()
