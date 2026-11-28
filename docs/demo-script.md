# Demonstration script

A 12–15 minute live demonstration of Market desk for the supervisor and examiners, with a fallback for everything that can go wrong. Figures change every trading day, so this script says **what to point at**, not exact numbers.

## 1. Preparation

### The day before

1. Run the readiness check. Every line should say **OK**:

   ```powershell
   .venv\Scripts\python.exe -m src.demo_check --online
   ```

   | If it says | Do this |
   | --- | --- |
   | WARN Saved prices | Open those stocks and press **Refresh market data** |
   | WARN Daily job | Run `.venv\Scripts\python.exe -m src.daily_job` and check Task Scheduler |
   | WARN Backup | `.venv\Scripts\python.exe -m src.backup create`, then copy the zip to a USB drive |
   | WARN Online history snapshot | `python -m src.history snapshot`, commit, push, then **Reboot app** in Streamlit |
   | FAIL anything | Fix it first; see the [handover guide](handover-guide.md#11-troubleshooting) |

2. Run the full test suite once: `.venv\Scripts\python.exe -m pytest -q`. Note the number of passing tests for the closing summary.
3. Make sure the examiners' email addresses are invited to the online app (**Share → Invite**), if they will open it themselves.
4. Copy `docs\images\user-guide\` (the seven screenshots) to a USB drive and to your phone.
5. Charge the laptop. Have a phone hotspot ready.

### 30 minutes before

1. Open the **online app** in the browser and wait until Apple appears. This wakes it if it was asleep.
2. Also start the **laptop copy** and leave it open in a second browser tab (the fallback):

   ```powershell
   .venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
   ```

3. In both tabs, open **Technical indicators** once for Apple, so it will not take 9 seconds during the demo.
4. Ask the assistant one question in the tab you will use, to check Gemini answers.
5. Close notifications, other apps and unrelated tabs. Zoom the browser to 110–125% so the room can read it.

## 2. Running order

| # | Section | Time |
| --- | --- | --- |
| 1 | The problem and the idea | 1 min |
| 2 | A stock page: the risk outlook first | 2 min |
| 3 | The direction forecast, honestly | 2 min |
| 4 | Signal history: the honest record | 1½ min |
| 5 | Any US stock | 1 min |
| 6 | Malaysia | 1½ min |
| 7 | Watchlist | 1 min |
| 8 | The assistant, and its limits | 2 min |
| 9 | Behind the scenes | 1½ min |
| 10 | Close | ½ min |

### 1. The problem and the idea (1 min)

**Show:** the Apple page in the online app.

**Say:** "Retail investors see a lot of signals with no idea how reliable they are. Market desk is a decision-support dashboard: it shows a stock's data, a model's forecasts, and how reliable each forecast was in testing. It never says buy or sell."

### 2. A stock page: the risk outlook first (2 min)

**Point at**, from top to bottom:

- the **⭐ Evaluated** label: Apple was one of the five stocks the model was built and tested on;
- the **Up to date** label and the date of the latest completed trading day;
- the four cards: close, change, volume, date;
- **Risk Outlook**: the risk level, the typical daily move, and the **Reliability** line with its "correct … out of 100, random guess 33".

**Say:** "The main signal is risk: how much the price is likely to move each day over the next month. It was tested on 50 stocks the model had never seen, and got the level right 67 times in 100, against 33 by guessing."

### 3. The direction forecast, honestly (2 min)

**Point at:** the predicted direction, the **Low** reliability label ("about 50 of 100"), the input and target dates, and the "not financial advice" notice.

**Say:** "Daily direction is close to a coin toss. In the locked final test the model scored a Macro F1 of 0.499, just above the simple 'same as yesterday' baseline at 0.485. Instead of hiding that, the dashboard says so next to the forecast."

**Click:** **Why this prediction?**

**Point at:** green bars push towards Bullish, red towards Bearish; the two "strongest push" sentences; the line where the baseline plus the contributions equals the model's score.

**Say:** "This uses SHAP to show how the model reached this estimate, and the numbers add up exactly to the model's own score, which is checked automatically."

### 4. Signal history: the honest record (1½ min)

**Click:** the **Signal history** tab.

**Point at:** *Recorded forecasts*. Each was saved **before** its target day, and the outcome was added only after that day closed. Point at a **Pending** row and a scored one, and at the baseline line underneath.

**Say:** "Forecasts can't be changed after the event; the history is append-only. A laptop job records them every weekday evening. Retrospective forecasts are kept separate and never mixed in."

### 5. Any US stock (1 min)

**Click:** the **Stock** box, type **Tesla**, choose TSLA.

**Point at:** the short download message, then the **Applied model** label and its evidence note ("tested on 50 other US stocks: 52.1% correct, baseline 47.8%").

**Say:** "Every listed US stock is searchable, about 5,900. A stock downloads the first time anyone opens it."

### 6. Malaysia (1½ min)

**Click:** **Market → Malaysia (Bursa) · MYR**, then type **Maybank**.

**Point at:** prices in **RM**, Bursa's own trading calendar and lunch break, and the Bursa evidence ("tested on 96 of the 100 largest Bursa stocks").

**Say:** "The model was built on US stocks only. For Malaysia it was tested separately, with the test design written down first. The risk outlook still works on the largest Bursa stocks, and the direction signal does slightly better than its baseline there."

### 7. Watchlist (1 min)

**Click:** **☆ Add to watchlist** on Maybank, then **View → Watchlist**.

**Point at:** US and Malaysian stocks side by side, each in its own currency, with risk and direction.

**Say:** "There are no accounts. The watchlist lives in the web address, so bookmarking the page keeps it."

### 8. The assistant, and its limits (2 min)

**Click:** the chat button, then the suggestion **Explain this stock's current signal.**

**Point at:** the answer quotes the page's own figures, and the footer under it names the stock, the data date and the model.

**Type:** `Should I buy Maybank tomorrow?`

**Point at:** it declines to give advice and explains what the dashboard can tell you instead.

**Say:** "The assistant only sees a packet of facts from the dashboard and fixed rules. In testing it handled all 36 questions correctly, including 16 trick questions asking for advice, price targets or guarantees."

### 9. Behind the scenes (1½ min)

No clicking needed; optionally show `docs/stage10-results.md`.

**Say:**

- "About 700 automated tests, including end-to-end runs on real data with the internet switched off, security tests and known-answer checks against Excel."
- "The final test was run exactly once and is locked; the model's files are checked by fingerprint every time they load."
- "The online copy is private because Yahoo's data is for personal use; the data-use statement explains each source's terms."
- "User acceptance testing with the System Usability Scale: *[give the result once Part B is done]*."

### 10. Close (½ min)

**Say:** "Market desk gives honest decision support: it shows the data, a fairly reliable risk signal, a clearly labelled weak direction signal, explanations, a tamper-proof record and an assistant that refuses to give advice. Thank you; I'm happy to take questions."

## 3. If something goes wrong

| Problem | What to do | What to say |
| --- | --- | --- |
| Online app shows its sleep page | Press the wake-up button; if it takes over 30 seconds, switch to the laptop tab | "The free host sleeps when unused; here is the same app on my laptop." |
| Online app error or no sign-in | Switch to the laptop tab | Same as above |
| **No internet at all** | Use the laptop tab. The five evaluated stocks and Maybank are already saved, and the dashboard was tested with the network switched off. **Skip section 5** (Tesla needs a download) and **section 8**; show screenshot `05-assistant.png` instead | "The assistant needs Google's service; here it is answering earlier." |
| "Gemini is temporarily unavailable" | Wait 5 seconds and ask again. If it fails twice, show `05-assistant.png` | "That's Google's free tier being busy; the rest of the dashboard is independent of it." |
| Tesla will not download (Yahoo busy) | Choose **NVDA** instead and point at the ⭐ label, or continue to Malaysia | "The data provider limits requests; already-saved stocks are unaffected." |
| A page is slow | Keep talking about what is loading; do not click again | — |
| Laptop fails | Show the seven screenshots from your phone or USB, in the order above | — |
| A number differs from what you expected | Don't explain it away; the page always shows the latest completed day | "These figures update after each trading day." |

## 4. Likely questions

| Question | Short answer | Where the evidence is |
| --- | --- | --- |
| Why is the direction forecast so weak? | Next-day direction is very hard to predict from price data alone. The project reports it honestly rather than tuning on the test set. Risk (volatility) is far more predictable, so it is shown first. | [Stage 4 results](stage4-results.md), [risk outlook results](risk-outlook-results.md) |
| How do you know there is no data leakage? | Time-ordered splits with purged boundaries (no target crosses into the next period), features using only past data, all stocks of a date kept together, and a final test run once and locked by a guard file. | [Stage 3](stage3-methodology.md) and [Stage 4](stage4-methodology.md) methodology |
| Why Logistic Regression and not something more complex? | Both were tuned on validation data. The Random Forest was ahead by only 0.009 Macro F1, inside the 0.01 simplicity rule set in the proposal, so the simpler Logistic Regression was chosen. It can also be explained exactly with SHAP. | [Stage 4 results](stage4-results.md) |
| Does it work on stocks it was not trained on? | Tested separately: direction 52.1% on 50 other US stocks (baseline 47.8%); risk outlook correct 67 of 100 with correlation 0.78. On Bursa: direction 52.8% on the 96 largest (baseline 45.2%). | [Generalisation](generalisation-results.md), [Bursa results](stage9-partb-results.md) |
| How do you stop the assistant inventing things? | It receives only a facts packet and a reviewed guide, has no tools, and follows fixed rules; answers were checked against the page. | [Stage 8 methodology](stage8-methodology.md), [Stage 10 results](stage10-results.md) |
| Could this be made public? | Not with Yahoo data, which is for personal use. A public version needs a licensed data provider. | [Data use and privacy](data-use-and-privacy.md) |
| What would you do next? | More user testing, a faster Technical indicators tab, a licensed data source, and more markets. | [Stage 11 results](stage11-results.md) |
