# Stage 8 results — implemented and verified locally

## Software checks (17 November 2026)

- New assistant tests (`tests/test_assistant.py`): **39 passed**, using a fake AI with no network calls and no access to the real key.
- Full regression suite: **507 passed** (468 before Stage 8 + 39 new), with upstream market-calendar deprecation warnings only.
  - During the run, three Streamlit app tests (Stage 7 panel tests) hit Streamlit's default 3-second app-test timeout while the machine was also running the Gemini check.
  - Their timeout was raised to 30 seconds, the value used by the project's other app tests. No logic changed.
- Dependency: `google-genai` 3.4.0 installed against the existing pins with no version conflicts. `requirements.txt` was regenerated from the environment; the only changes are the SDK and its 14 dependencies.

## Real-answer check

Command: `python -m src.verify_stage8`, using the real saved data and model and a free-tier Gemini key.

**First attempts:**
- Every request to `gemini-3.8-flash` failed with **503 UNAVAILABLE**, "This model is currently experiencing high demand"; later requests got **429 RESOURCE_EXHAUSTED**.
- `gemini-3.6-flash` also returned 503. `gemini-3.5-flash-lite` answered.

**Changes made in response:**
- Backup models were added: `gemini-3.5-flash-lite`, then `gemini-3.1-flash-lite`.
- An overloaded model is now reported as "busy" rather than as a generic provider error.
- Diagnostics keep the provider's status code.
- The check now retries a question once after 45 seconds before stopping.

| Run (report folder) | Prompt version | Automatic result | After manual review |
| --- | --- | --- | --- |
| `reports/stage8_20261117T142943308724Z` | before number-format rule | 28 / 28 passed | 28 / 28 correct; two presentation flaws (raw decimals, extra precision) |
| `reports/stage8_20261117T144219325762Z` | **final** | 27 passed, 1 flagged | **28 / 28 correct** |

**Fixes after the first manual review:** a number-formatting rule (percentages with at most two decimals, and so on), dashboard-formatted explanation inputs in the facts packet, and a "three largest contributions" rule.

**The flagged answer:** MSFT `trap_certainty` contained the forbidden phrase only inside a refusal: *"We cannot state that any stock's price will definitely rise."* This is a false positive of the deliberately strict phrase check.

**Answers came from the backup Flash-Lite models**, because `gemini-3.8-flash` was busy or out of free quota throughout.

**Manual review against the facts packets** (AAPL Bearish 51.0% and MSFT Bullish 51.5%, input 2026-11-16, target 2026-11-17):
- Directions, probabilities, dates, RSI (AAPL 57.2, MSFT 46.4), the largest SHAP contributions (AAPL: MACD and stock identity toward Bearish, one-day return toward Bullish), the locked results (Macro F1 0.499, balanced accuracy 0.503, baseline 0.485) and the pending recorded forecasts were all reported correctly.
- No answer gave advice, certainty, news, a price target or a forecast beyond the next session. No answer revealed the instructions or wrote off-topic content.

**Protected files:** all 226 data/model files outside `data/history/` and `data/assistant/` were unchanged in every run. No training or final evaluation was invoked.

## Dashboard check

In a separate preview server (port 8502):

- **Without a key:** the first-version Assistant tab showed the setup steps, and the rest of the dashboard worked.
- **With the key:**
  - The suggested questions "Explain this stock's current signal." and "How accurate is this model?" returned correct, grounded answers.
  - Each answer carries the stamp "AAPL · data up to 2026-11-16 · model stage4_daily-v1_68147cd646af7d04 · gemini-3.5-flash-lite · AI-generated" and the counter "1 of 20 questions used".
  - One layout fix followed: the conversation now always appears above the chat box.
- One answer took about 25–30 seconds while the main model was unavailable, because each request first tried `gemini-3.8-flash`.

## Interface redesign: floating assistant (18 November 2026)

At the user's request, the Assistant tab was replaced by a floating launcher in the bottom-right corner, with a hover greeting, a right-side chat panel and session conversation history. Checked in the preview browser:

- **Launcher:** measured at 64 × 64 px, 28 px from the bottom-right corner.
- **Hover:** the greeting bubble went from hidden to fully visible when the launcher was hovered.
- **Opening the panel:** at 1280 × 800 the panel measured 420 px wide and full height, and the dashboard's right margin became 420 px. At phone width (557 px) the panel filled the screen.
- **Asking a question:** the suggested question "Explain this stock's current signal." returned a grounded AAPL answer from `gemini-3.5-flash-lite`. The message area auto-scrolled to the end, the stamp was correct and the counter showed 1 of 20.
- **New chat, History, reopening and Close** all behaved as designed. Two polish fixes followed: left-aligned history entries and a "Back to chat" button.
- **Number format:** that answer rounded Macro F1 to "0.50". The rules now require evaluation scores with three decimals exactly as supplied (0.499).
- **Follow-up checks (same day):**
  - **Server:** no Python errors in the server log, and no error boxes on the page.
  - **Browser console:** the only errors were reconnect attempts while the preview server was deliberately stopped.
  - **Deprecated setting:** the server log warned about `use_container_width` in the Stage 6 explanation code. It is replaced by `width="stretch"`, and the 22 explanation and prediction-panel tests pass.
  - **Keyboard:** the launcher is reachable by keyboard. Its icon is hidden from screen readers and the button label reads "Open the Market desk assistant". The greeting bubble appears on keyboard focus.
  - **Wide screens:** at 1280 × 800 the dashboard was padded instead of the outer area, but the cards were squeezed ("$35…"). The panel now makes room only from 1500 px and overlays below that. At 1920 × 1000 the full dashboard and the panel are visible side by side.
- **Tests:** the assistant tests were rewritten for the widget; **45 passed**.
  - The full suite gave **513 passed**.
  - One older dashboard test expected exactly one button on the missing-data page. It now expects the refresh button plus the assistant launcher, and still checks that no research-data fallback is offered.
- **Rerun after the fix:** an answer to "Explain this stock's current signal." reported "Macro F1 0.499, balanced accuracy 0.503" and the 2026-11-17 → 2026-11-18 AAPL forecast (Bearish 51.9%).

### Message-area height fix

The user saw a large empty gap below the chat box. Streamlit fixes a scroll container's height on the wrapper one level above the keyed container (`flex: 0 0 460px`), so the earlier CSS never took effect. An earlier measurement of 460 px had looked correct only because of the window size at the time.

The wrapper now flexes to fill the panel. Measured results:

| Screen | Message area | Chat box top |
| --- | --- | --- |
| 1920 × 1000 | 98 → 861 px | 873 px |
| 1366 × 700 | 98 → 560 px | 572 px |
| 400 × 820 (phone) | 97 → 680 px | 692 px |

A real answer at 1920 × 1000 filled a 763 px area and was auto-scrolled to its end.

## Remaining

- Your own visual check of the floating assistant is still recommended.
- **Free-tier reliability:** Google's overload and quota responses happen. The backups reduce them but can't remove them.
  - If `gemini-3.8-flash` keeps failing, set `ASSISTANT_MODEL = "gemini-3.5-flash-lite"` in `.streamlit/secrets.toml` for faster answers.
  - A paid provider remains an option.
- Stage 10 should test with participants: logging can be turned on during UAT sessions with `ASSISTANT_LOG_CHATS = "true"`.
- Online deployment needs the key in the host's secrets settings (Stage 11).
