"""Floating assistant: bottom-right launcher, hover greeting and right-side chat panel.

The answers come from ``src.assistant`` (facts packet, rules, Gemini adapter).
This module only manages the conversation state and the presentation:

* a round launcher fixed to the bottom-right corner, with a greeting bubble
  shown on hover or keyboard focus;
* a right-side panel (full screen on phones) with a header (history, new chat,
  close), a context chip, the conversation or the greeting with suggested
  questions, a chat box and a disclaimer;
* conversation history for the browser session, so earlier conversations can
  be reopened and read. Nothing is stored on the server or shared between users.

One conversation follows the currently selected stock; when the stock changes
a short note is inserted, and every answer keeps its own stock/date stamp.
"""

from __future__ import annotations

from datetime import datetime
from html import escape
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

from src import assistant


STATE_KEY = "assistant_state"
PANEL_WIDTH = 420
DISPLAY_TIMEZONE = "Asia/Kuala_Lumpur"
TITLE_LENGTH = 48

SETUP_STEPS = """**The assistant is not set up yet.** The rest of the dashboard works normally.

1. Create a free Gemini API key at **aistudio.google.com** → *Get API key* (no billing needed).
2. Open `.streamlit/secrets.toml` and set `GEMINI_API_KEY = "your-key"` (keep the quotes), then save.
3. Restart the app.

The key stays on this computer; `.streamlit/secrets.toml` is excluded from Git."""

STYLES = f"""
<style>
/* ---------- launcher (bottom-right) ---------- */
.st-key-assistant-launcher {{
  position: fixed; right: 28px; bottom: 28px; z-index: 1000030;
  width: auto !important; display: flex; flex-direction: column; align-items: flex-end; gap: 12px;
  pointer-events: none;   /* the hidden bubble area must not block clicks on the dashboard behind it */
}}
.st-key-assistant-launch {{ pointer-events: auto; }}
.st-key-assistant-launcher .ma-bubble {{
  max-width: 300px; padding: 16px 18px; border-radius: 16px; background: #ffffff; color: #16171a;
  border: 1px solid #e1e3e6; box-shadow: 0 12px 32px rgba(22,23,26,.18); position: relative;
  opacity: 0; transform: translateY(8px); pointer-events: none; transition: opacity .18s ease, transform .18s ease;
}}
.st-key-assistant-launcher .ma-bubble::after {{
  content: ""; position: absolute; right: 26px; bottom: -8px; width: 16px; height: 16px;
  background: #ffffff; border-right: 1px solid #e1e3e6; border-bottom: 1px solid #e1e3e6; transform: rotate(45deg);
}}
.st-key-assistant-launcher:hover .ma-bubble,
.st-key-assistant-launcher:focus-within .ma-bubble {{ opacity: 1; transform: translateY(0); }}
.ma-bubble-title {{ font-weight: 700; font-size: 1rem; margin: 0 0 6px; }}
.ma-bubble-text {{ font-size: .86rem; line-height: 1.5; color: #585c63; margin: 0; }}
.st-key-assistant-launch button {{
  width: 64px; height: 64px; min-height: 64px; border-radius: 50%; padding: 0; border: none;
  background: radial-gradient(circle at 30% 25%, #8b9099 0%, #565b64 38%, #2f3238 72%, #16171a 100%);
  box-shadow: 0 10px 26px rgba(22,23,26,.55), inset 0 -6px 12px rgba(0,0,0,.25);
  transition: transform .15s ease, box-shadow .15s ease;
}}
.st-key-assistant-launch button:hover {{ transform: translateY(-2px) scale(1.04); box-shadow: 0 14px 30px rgba(22,23,26,.7); }}
.st-key-assistant-launch button:focus-visible {{ outline: 3px solid #16171a; outline-offset: 3px; }}
.st-key-assistant-launch button span[data-testid="stIconMaterial"] {{ font-size: 30px; color: #ffffff; }}
.st-key-assistant-launch button p {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }}

/* ---------- panel (right side) ---------- */
.st-key-assistant-panel {{
  position: fixed; top: 0; right: 0; bottom: 0; width: {PANEL_WIDTH}px; z-index: 1000040;
  background: #ffffff; border-left: 1px solid #e1e3e6; box-shadow: -14px 0 40px rgba(22,23,26,.16);
  padding: 14px 18px 12px; display: flex; flex-direction: column; gap: 10px; overflow: hidden;
}}
.st-key-assistant-panel > div {{ width: 100%; }}
.st-key-assistant-header {{ align-items: center; justify-content: space-between; flex-wrap: nowrap !important; }}
.st-key-assistant-header button {{ padding: 4px 6px; min-height: 34px; }}
.st-key-assistant-header button p {{ position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }}
.st-key-assistant-header button span[data-testid="stIconMaterial"] {{ font-size: 22px; color: #383b42; }}
.st-key-assistant-header > div:first-child {{ flex: 1 1 auto; }}
.ma-title {{ display: flex; align-items: center; gap: 10px; font-weight: 700; color: #16171a; font-size: 1rem; }}
.ma-avatar {{
  width: 34px; height: 34px; border-radius: 50%; flex: 0 0 auto; display: inline-flex; align-items: flex-end;
  justify-content: center; gap: 3px; padding-bottom: 9px;
  background: radial-gradient(circle at 30% 25%, #8b9099 0%, #565b64 40%, #2f3238 75%, #16171a 100%);
}}
.ma-avatar span {{ display: block; width: 3px; border-radius: 2px; background: #ffffff; }}
.ma-avatar span:nth-child(1) {{ height: 7px; }} .ma-avatar span:nth-child(2) {{ height: 11px; }}
.ma-avatar span:nth-child(3) {{ height: 15px; }}
.ma-avatar.large {{ width: 72px; height: 72px; gap: 5px; padding-bottom: 19px;
  box-shadow: 0 10px 26px rgba(22,23,26,.45); }}
.ma-avatar.large span {{ width: 6px; }} .ma-avatar.large span:nth-child(1) {{ height: 14px; }}
.ma-avatar.large span:nth-child(2) {{ height: 22px; }} .ma-avatar.large span:nth-child(3) {{ height: 30px; }}
.ma-chip {{ display: inline-flex; align-items: center; gap: 6px; padding: 4px 10px; border-radius: 999px;
  border: 1px solid #e1e3e6; background: #f1f2f4; color: #383b42; font-size: .78rem; }}
.ma-chip b {{ color: #16171a; }}
.ma-greeting h3 {{ margin: 14px 0 6px; font-size: 1.25rem; color: #16171a; }}
.ma-greeting p {{ margin: 0 0 6px; color: #585c63; font-size: .9rem; line-height: 1.55; }}
/* The conversation takes all remaining panel height, so the chat box sits at the bottom.
   Streamlit fixes the scroll height on the wrapper around the keyed container. */
.st-key-assistant-panel [data-testid="stLayoutWrapper"]:has(> .st-key-assistant-messages) {{
  flex: 1 1 0% !important; height: auto !important; min-height: 160px; }}
.st-key-assistant-messages {{ height: 100% !important; max-height: none !important; border: none !important; }}
.st-key-assistant-messages [data-testid="stChatMessage"] {{ padding: .55rem .6rem; }}
.ma-note {{ text-align: center; color: #585c63; font-size: .76rem; margin: 4px 0; }}
.ma-note span {{ border: 1px solid #e1e3e6; border-radius: 999px; padding: 2px 10px; }}
.st-key-assistant-panel [data-testid="stChatInput"] {{ margin-top: 2px; }}
.ma-footer {{ color: #585c63; font-size: .72rem; line-height: 1.4; margin: 0; }}
[class*="st-key-assistant-suggest-"] button {{ text-align: left; justify-content: flex-start; border-radius: 12px; }}
[class*="st-key-assistant-open-"] button {{ text-align: left; justify-content: flex-start; width: 100%;
  border-radius: 12px; padding: 10px 14px; }}
[class*="st-key-assistant-open-"] button div,
[class*="st-key-assistant-open-"] button p {{ text-align: left; justify-content: flex-start; width: 100%; }}
[class*="st-key-assistant-suggest-"] button div,
[class*="st-key-assistant-suggest-"] button p {{ text-align: left; }}

@media (max-width: 767px) {{
  .st-key-assistant-panel {{ width: 100vw; padding: 12px; }}
  .st-key-assistant-launcher {{ right: 16px; bottom: 16px; }}
  .st-key-assistant-launcher .ma-bubble {{ display: none; }}
}}
</style>
"""

# On large screens the dashboard makes room for the open panel. Below 1500 px the
# panel overlays the right side instead, so the summary cards are never squeezed.
OPEN_STYLES = f"""
<style>
@media (min-width: 1500px) {{
  [data-testid="stMainBlockContainer"] {{ padding-right: calc({PANEL_WIDTH}px + 1.5rem) !important; }}
}}
</style>
"""


# --------------------------------------------------------------------------- conversation state (pure logic)

def new_state() -> dict:
    return {"open": False, "view": "chat", "conversations": [], "current": None, "counter": 0, "pending": None}


def new_conversation(state: dict, now: datetime | None = None) -> dict:
    """Start a conversation, reusing the current one when it is still empty."""
    current = current_conversation(state)
    if current is not None and not current["messages"]:
        return current
    state["counter"] += 1
    conversation = {"id": f"c{state['counter']}", "messages": [], "ticker": None,
                    "created": (now or datetime.now(ZoneInfo(DISPLAY_TIMEZONE))).isoformat(timespec="minutes")}
    state["conversations"].append(conversation)
    state["current"] = conversation["id"]
    return conversation


def current_conversation(state: dict) -> dict | None:
    return next((c for c in state["conversations"] if c["id"] == state.get("current")), None)


def _shown(ticker: str) -> str:
    """Display symbol: 'MAYBANK' for the internal Bursa ticker 'MY.1155'; US tickers unchanged."""
    if not ticker or not str(ticker).upper().startswith("MY."):
        return ticker
    from src import universe
    return universe.display_symbol(ticker)


def follow_stock(conversation: dict, ticker: str) -> None:
    """Note a stock change inside an ongoing conversation."""
    if conversation["messages"] and conversation.get("ticker") and conversation["ticker"] != ticker:
        conversation["messages"].append({"role": "note", "text": f"Now discussing {_shown(ticker)}"})
    conversation["ticker"] = ticker


def title_of(conversation: dict) -> str:
    first = next((m["text"] for m in conversation["messages"] if m["role"] == "user"), "New conversation")
    return first if len(first) <= TITLE_LENGTH else first[: TITLE_LENGTH - 1].rstrip() + "…"


def past_conversations(state: dict) -> list[dict]:
    """Conversations with at least one message, most recent first."""
    return [c for c in reversed(state["conversations"]) if c["messages"]]


def model_history(conversation: dict) -> list[dict]:
    return [m for m in conversation["messages"] if m["role"] in ("user", "assistant") and not m.get("error")]


# --------------------------------------------------------------------------- callbacks

def _state() -> dict:
    if STATE_KEY not in st.session_state:
        st.session_state[STATE_KEY] = new_state()
    return st.session_state[STATE_KEY]


def _sign_in_hint() -> str:
    try:
        from src import dashboard_account
        return " (sign in for more)" if dashboard_account.is_guest() else ""
    except Exception:  # noqa: BLE001
        return ""


def _limits() -> assistant.SessionLimits:
    if "assistant_limits" not in st.session_state:
        st.session_state["assistant_limits"] = assistant.SessionLimits()
    return st.session_state["assistant_limits"]


def _open() -> None:
    state = _state()
    state["open"], state["view"] = True, "chat"
    if current_conversation(state) is None:
        new_conversation(state)


def _close() -> None:
    _state()["open"] = False


def _new_chat() -> None:
    state = _state()
    new_conversation(state)
    state["view"] = "chat"


def _show_history() -> None:
    state = _state()
    state["view"] = "chat" if state["view"] == "history" else "history"


def _resume(conversation_id: str) -> None:
    state = _state()
    state["current"], state["view"] = conversation_id, "chat"


def _ask(question: str) -> None:
    _state()["pending"] = question


# --------------------------------------------------------------------------- rendering

def _escape_markdown(text: str) -> str:
    """Show dollar amounts literally instead of as Streamlit math formulas.

    Markdown images in an answer are shown as text, never loaded: an image link could otherwise
    make the viewer's browser contact an outside website (Stage 10 security check, defect D-01).
    Raw HTML is already shown as text because Streamlit's markdown does not render it.
    """
    return text.replace("$", r"\$").replace("![", r"!\[")


def _avatar(size: str = "") -> str:
    return f'<span class="ma-avatar {size}" aria-hidden="true"><span></span><span></span><span></span></span>'


def _data_date(frame: pd.DataFrame) -> str:
    if isinstance(frame, pd.DataFrame) and not frame.empty and "Date" in frame:
        return pd.Timestamp(frame["Date"].max()).date().isoformat()
    return "no saved data"


def _show(message: dict) -> None:
    if message["role"] == "note":
        st.html(f'<p class="ma-note"><span>{escape(message["text"])}</span></p>')
        return
    with st.chat_message("assistant" if message["role"] == "assistant" else "user"):
        if message.get("error"):
            st.warning(message["text"])
            return
        st.markdown(_escape_markdown(message["text"]))
        if message["role"] == "assistant":
            note = " · Answer shortened at the length limit." if message.get("truncated") else ""
            st.caption(f"{message['stamp']} · {message['model']} · AI-generated: check it against the dashboard{note}")


def _answer(question: str, conversation: dict, ticker: str, frame: pd.DataFrame, metadata: dict,
            revision: str, settings: assistant.Settings) -> dict:
    limits = _limits()
    try:
        limits.check(settings)
        assistant.validate_question(question, settings)
        with st.spinner("Thinking… checking the dashboard data"):
            facts = assistant.build_facts(ticker, frame, metadata, revision)
            limits.record()
            reply = assistant.ask(question, facts, model_history(conversation), settings=settings)
        return {"role": "assistant", **reply}
    except assistant.AssistantError as error:
        return {"role": "assistant", "text": error.message, "error": True, "kind": error.kind}
    except Exception as error:  # noqa: BLE001 - the assistant must never crash the dashboard
        return {"role": "assistant", "text": f"The assistant failed unexpectedly ({type(error).__name__}). "
                                             "Please try again.", "error": True, "kind": "unexpected"}


def _launcher(ticker: str) -> None:
    with st.container(key="assistant-launcher"):
        st.html(
            '<div class="ma-bubble" role="tooltip">'
            '<p class="ma-bubble-title">👋 Hi there! How can I help today?</p>'
            f'<p class="ma-bubble-text">I can explain {escape(_shown(ticker))}\'s forecast, what drives it, the indicators, '
            'data dates and how the model was evaluated. Where would you like to start?</p></div>'
        )
        st.button("Open the StockInsight assistant", key="assistant-launch", icon=":material/forum:",
                  on_click=_open)


def _header() -> None:
    state = _state()
    with st.container(key="assistant-header", horizontal=True, vertical_alignment="center", gap="small"):
        st.html(f'<div class="ma-title">{_avatar()}<span>StockInsight assistant</span></div>')
        st.button("History", key="assistant-history", icon=":material/history:", type="tertiary",
                  on_click=_show_history, help="Earlier conversations in this session")
        st.button("New chat", key="assistant-new", icon=":material/edit_square:", type="tertiary",
                  on_click=_new_chat, help="Start a new conversation")
        st.button("Close", key="assistant-close", icon=":material/close:", type="tertiary",
                  on_click=_close, help="Close the assistant")
    if state["view"] == "history":
        st.caption("Conversations from this browser session")


def _history_view() -> None:
    state = _state()
    conversations = past_conversations(state)
    st.button("Back to chat", key="assistant-back", icon=":material/arrow_back:", type="tertiary",
              on_click=_resume, args=(state["current"],))
    if not conversations:
        st.info("No earlier conversations yet. They stay available until this page is refreshed or closed.")
    for conversation in conversations:
        answered = sum(m["role"] == "assistant" and not m.get("error") for m in conversation["messages"])
        created = conversation["created"].replace("T", " ")[:16]
        current = " · current" if conversation["id"] == state["current"] else ""
        st.button(f"{title_of(conversation)}  \n{created} · {_shown(conversation.get('ticker') or '')} · "
                  f"{answered} answer{'s' if answered != 1 else ''}{current}",
                  key=f"assistant-open-{conversation['id']}", on_click=_resume, args=(conversation["id"],),
                  width="stretch")
    st.caption("History is kept only in this browser tab and is never shared with other users.")


def _greeting(ticker: str) -> None:
    st.html(
        f'<div class="ma-greeting">{_avatar("large")}<h3>👋 Hi there! How can I help today?</h3>'
        f'<p>I explain what the dashboard shows for <b>{escape(_shown(ticker))}</b>: the next-session forecast, why the '
        'model leans that way, indicator values, data dates, signal history and how the model was tested.</p></div>'
    )
    for index, question in enumerate(assistant.SUGGESTED_QUESTIONS):
        st.button(question, key=f"assistant-suggest-{index}", on_click=_ask, args=(question,))


def render_assistant_widget(ticker: str, frame: pd.DataFrame, metadata: dict, revision: str) -> None:
    """Render the launcher (closed) or the panel (open). Safe to call on every page."""
    st.html(STYLES)
    state = _state()
    if not state["open"]:
        _launcher(ticker)
        return
    st.html(OPEN_STYLES)
    settings = assistant.load_settings()
    with st.container(key="assistant-panel"):
        _header()
        if state["view"] == "history":
            _history_view()
            return
        st.html(f'<span class="ma-chip">Talking about <b>{escape(_shown(ticker))}</b> · data up to '
                f'{escape(_data_date(frame))}</span>')
        if not settings.configured:
            st.info(SETUP_STEPS)
            return
        conversation = current_conversation(state) or new_conversation(state)
        messages_box = st.container(height=460, key="assistant-messages", autoscroll=True, border=False)
        typed = st.chat_input(f"Ask about {_shown(ticker)}'s forecast, indicators or data…",
                              max_chars=settings.max_question_chars, key="assistant-input")
        question = typed or state.pop("pending", None)
        state["pending"] = None
        with messages_box:
            if question:
                follow_stock(conversation, ticker)
            elif not conversation["messages"]:
                conversation["ticker"] = ticker
            if not conversation["messages"] and not question:
                _greeting(ticker)
            for message in conversation["messages"]:
                _show(message)
            if question:
                user_message = {"role": "user", "text": question.strip(), "ticker": ticker}
                _show(user_message)
                reply = _answer(question, conversation, ticker, frame, metadata, revision, settings)
                if not reply.get("error"):       # failed attempts are shown once but not kept
                    conversation["messages"].extend([user_message, reply])
                _show(reply)
        st.html(
            f'<p class="ma-footer">{_limits().count} of {settings.session_question_limit} questions used'
            f'{_sign_in_hint()} · '
            'Answers use only the dashboard\'s saved data · Decision-support only, not financial advice · '
            'Gemini free tier: do not type personal information.</p>'
        )
