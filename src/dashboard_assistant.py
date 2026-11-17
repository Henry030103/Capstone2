"""Assistant tab: grounded questions about the selected stock's dashboard data."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src import assistant


SETUP_STEPS = """**The assistant is not set up yet.** The rest of the dashboard works normally.

1. Create a free Gemini API key at **aistudio.google.com** → *Get API key* (no billing needed).
2. Open `.streamlit/secrets.toml` in this project and set
   `GEMINI_API_KEY = "your-key"` (keep the quotes), then save.
3. Restart the app.

The key stays on this computer; `.streamlit/secrets.toml` is excluded from Git."""


def _escape(text: str) -> str:
    """Show dollar amounts literally instead of as Streamlit math formulas."""
    return text.replace("$", r"\$")


def _limits() -> assistant.SessionLimits:
    if "assistant_limits" not in st.session_state:
        st.session_state["assistant_limits"] = assistant.SessionLimits()
    return st.session_state["assistant_limits"]


def _conversation(ticker: str) -> list[dict]:
    chats = st.session_state.setdefault("assistant_chats", {})
    return chats.setdefault(ticker, [])


def _show(message: dict) -> None:
    with st.chat_message("assistant" if message["role"] == "assistant" else "user"):
        if message.get("error"):
            st.warning(message["text"])
            return
        st.markdown(_escape(message["text"]))
        if message["role"] == "assistant":
            note = " · Answer shortened at the length limit." if message.get("truncated") else ""
            st.caption(f"{message['stamp']} · {message['model']} · AI-generated: check it against the "
                       f"dashboard{note}")


def _answer(question: str, ticker: str, frame: pd.DataFrame, metadata: dict, revision: str,
            settings: assistant.Settings) -> dict:
    conversation = _conversation(ticker)
    limits = _limits()
    try:
        limits.check(settings)
        assistant.validate_question(question, settings)
        with st.spinner("Checking the dashboard data and preparing an answer..."):
            facts = assistant.build_facts(ticker, frame, metadata, revision)
            limits.record()
            reply = assistant.ask(question, facts, [m for m in conversation if not m.get("error")],
                                  settings=settings)
        return {"role": "assistant", **reply}
    except assistant.AssistantError as error:
        return {"role": "assistant", "text": error.message, "error": True, "kind": error.kind}
    except Exception as error:  # noqa: BLE001 - the tab must never crash the dashboard
        return {"role": "assistant", "text": f"The assistant failed unexpectedly ({type(error).__name__}). "
                                             "Please try again.", "error": True, "kind": "unexpected"}


def render_assistant(ticker: str, frame: pd.DataFrame, metadata: dict, revision: str) -> None:
    st.subheader("Assistant")
    st.caption(
        "Ask about this stock's dashboard: the forecast, its explanation, indicators, data dates, signal history "
        "or how the model was evaluated. Answers use only the dashboard's saved data. They are not financial "
        "advice and cannot change the forecast."
    )
    settings = assistant.load_settings()
    if not settings.configured:
        st.info(SETUP_STEPS)
        return
    st.caption(
        f"Powered by Google Gemini ({settings.model}; backup {', '.join(settings.fallback_models) or 'none'}; "
        "free tier). Google may use free-tier questions to improve its products, so do not type personal "
        "information."
    )
    conversation = _conversation(ticker)
    controls = st.columns([3, 1], gap="small", vertical_alignment="center", wrap=True)
    with controls[0]:
        suggestion = st.pills("Try asking", list(assistant.SUGGESTED_QUESTIONS), key=f"assistant_pills_{ticker}",
                              selection_mode="single", default=None)
    with controls[1]:
        if st.button("Clear chat", key=f"assistant_clear_{ticker}", width="stretch", disabled=not conversation):
            conversation.clear()
            st.rerun()
    chat_box = st.container()          # the conversation always sits above the input box
    typed = st.chat_input(f"Ask about {ticker}...", max_chars=settings.max_question_chars,
                          key=f"assistant_input_{ticker}")
    question = typed
    if suggestion and st.session_state.get(f"assistant_last_pill_{ticker}") != suggestion:
        question = question or suggestion
    st.session_state[f"assistant_last_pill_{ticker}"] = suggestion
    with chat_box:
        for message in conversation:
            _show(message)
        if question:
            user_message = {"role": "user", "text": question.strip()}
            _show(user_message)
            reply = _answer(question, ticker, frame, metadata, revision, settings)
            if not reply.get("error"):
                conversation.extend([user_message, reply])
            _show(reply)
    used = _limits().count
    st.caption(f"{used} of {settings.session_question_limit} questions used in this session · "
               f"{settings.cooldown_seconds:.0f}-second pause between questions")
