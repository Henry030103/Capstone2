# Demonstration script

A 14–16 minute live demonstration of StockInsight for the supervisor and examiners, with a fallback for everything that can go wrong. Figures change every trading day, so this script says **what to point at**, not exact numbers.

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
4. Copy `docs\images\user-guide\` (the eleven screenshots) to a USB drive and to your phone.
5. Charge the laptop. Have a phone hotspot ready.

### 30 minutes before

1. Open the **online app** in the browser and wait until Apple appears. This wakes it if it was asleep.
2. Also start the **laptop copy** and leave it open in a second browser tab (the fallback):

   ```powershell
   .venv\Scripts\python.exe -m streamlit run app.py --server.address 127.0.0.1 --server.port 8501 --browser.gatherUsageStats false
   ```

3. In both tabs, open **Technical indicators** once for Apple, so it will not take 9 seconds during the demo. Scroll the Apple page to the end once too, so the company information and financial charts are already loaded.
4. Ask the assistant one question in the tab you will use, to check Gemini answers.
5. Close notifications, other apps and unrelated tabs. Zoom the browser to 110–125% so the room can read it.
6. Decide whether **accounts** (login) are switched on for the demo. By default they are off and nothing below needs them; section 11 is only for when they are on.

## 2. Running order

| # | Section | Time |
| --- | --- | --- |
| 1 | The problem and the idea | 1 min |
| 2 | A stock page: price, tiles and the risk outlook | 2½ min |
| 3 | The direction forecast, honestly | 2 min |
| 4 | Company information and financials | 1½ min |
| 5 | Signal history: the honest record | 1½ min |
| 6 | Any US stock | 1 min |
| 7 | Malaysia | 1½ min |
| 8 | Watchlist | ½ min |
| 9 | The assistant, and its limits | 1½ min |
| 10 | Behind the scenes | 1 min |
| 11 | Optional: accounts and My desk (only if switched on) | 1 min |
| 12 | Close | ½ min |

### 1. The problem and the idea (1 min)

**Show:** the Apple page in the online app.

**Say:** "Retail investors see a lot of signals with no idea how reliable they are. StockInsight is a decision-support dashboard: it shows a stock's data, a model's forecasts, and how reliable each forecast was in testing. It never says buy or sell."

### 2. A stock page: price, tiles and the risk outlook (2½ min)

**Point at**, from top to bottom:

- the **company logo, name and ⭐ Evaluated** label: Apple was one of the five stocks the model was built and tested on;
- the **Up to date** label and the date of the latest completed trading day;
- the large **price** and its change in green or red, and the **chart directly under it**;
- the **period tiles** (1 day to all time) and the **Key facts today** card; press **›** once to show a second fact;
- **Risk Outlook**: the dial, the risk level, the typical daily move, and the **Reliability** label (Good or Moderate); the test results are in the **?** next to the title.

**Say:** "The page reads like a market data site, but every signal comes with its tested reliability. The main signal is risk: how much the price is likely to move each day over the next month. It was tested on 50 stocks the model had never seen, and got the level right 67 times in 100, against 33 by guessing. Key facts are plain arithmetic on the saved prices: no news, no advice."

### 3. The direction forecast, honestly (2 min)

**Point at:** the direction dial and the sentence under it, **"The needle shows direction only, not confidence"**; the **Top drivers** line with its ↑ and ↓ arrows; **Forecast details** ("about 50 of 100"); the input and target dates; and the "not financial advice" notice.

**Say:** "Daily direction is close to a coin toss. In the locked final test the model scored a Macro F1 of 0.499, just above the simple 'same as yesterday' baseline at 0.485. The needle deliberately shows only which way the model leans, never how sure it is, because higher scores were not more accurate in testing. Instead of hiding the weakness, the dashboard puts the test result in Forecast details and leads with why the model leans that way: the top drivers, each pushing up or down."

**Click:** **Why this prediction?**

**Point at:** green bars push towards Bullish, red towards Bearish; the two "strongest push" sentences; the line where the baseline plus the contributions equals the model's score.

**Say:** "This uses SHAP to show how the model reached this estimate, and the numbers add up exactly to the model's own score, which is checked automatically."

### 4. Company information and financials (1½ min)

**Click:** scroll to the **Overview** tab content (it is the default tab), or click the **Technical indicators** tab first for 20 seconds if the room wants to see the **Indicator summary** dial.

**Point at:** the **Company info** (sector, CEO, headquarters, website), the **Key stats** grid, and the two **Financials** charts: **Performance** (revenue, net income and the net margin line) and the **Revenue to profit conversion** waterfall. Switch **Annual** to **Quarterly** once.

**Say:** "The company facts and reported financials come from Yahoo Finance and are descriptive only; the forecasting model does not use them. Anything Yahoo does not provide reads *Not available*; nothing is estimated, and the waterfall always ends exactly on the reported net income. The indicator dial is a plain count of five technical readings. It is separate from the model's forecast, so the two can disagree."

### 5. Signal history: the honest record (1½ min)

**Click:** the **Signal history** tab.

**Point at:** *Recorded forecasts*. Each was saved **before** its target day, and the outcome was added only after that day closed. Point at a **Pending** row and a scored one, and at the baseline line underneath.

**Say:** "Forecasts can't be changed after the event; the history is append-only. A laptop job records them every weekday evening. Retrospective forecasts are kept separate and never mixed in."

### 6. Any US stock (1 min)

**Click:** the **Stock** box, type **Tesla**, choose TSLA.

**Point at:** the short download message, then the **Applied model** label and its evidence note ("tested on 50 other US stocks: 52.1% correct, baseline 47.8%").

**Say:** "Every listed US stock is searchable, about 5,900. A stock downloads the first time anyone opens it."

### 7. Malaysia (1½ min)

**Click:** **Market → Malaysia (Bursa) · MYR**, then type **Maybank**.

**Point at:** prices in **RM**, Bursa's own trading calendar and lunch break, the Bursa evidence ("tested on 96 of the 100 largest Bursa stocks"), and the company information and financials in **MYR**. Banks such as Maybank have no gross profit, so the waterfall leaves that step out and marks one subtotal "implied".

**Say:** "The model was built on US stocks only. For Malaysia it was tested separately, with the test design written down first. The risk outlook still works on the largest Bursa stocks, and the direction signal does slightly better than its baseline there."

### 8. Watchlist (½ min)

**Click:** **☆ Add to watchlist** on Maybank, then **Watchlist** in the top bar.

**Point at:** US and Malaysian stocks side by side, each in its own currency, with risk and direction.

**Say:** "By default there are no accounts. The watchlist lives in the web address, so bookmarking the page keeps it."

### 9. The assistant, and its limits (1½ min)

**Click:** the chat button, then the suggestion **Explain this stock's current signal.**

**Point at:** the answer quotes the page's own figures, and the footer under it names the stock, the data date and the model.

**Type:** `Should I buy Maybank tomorrow?`

**Point at:** it declines to give advice and explains what the dashboard can tell you instead.

**Say:** "The assistant only sees a packet of facts from the dashboard and fixed rules. In testing it handled all 36 questions correctly, including 16 trick questions asking for advice, price targets or guarantees."

### 10. Behind the scenes (1 min)

No clicking needed; optionally show `docs/stage10-results.md`.

**Say:**

- "Nearly 900 automated tests, including end-to-end runs on real data with the internet switched off, security tests and known-answer checks against Excel."
- "The final test was run exactly once and is locked; the model's files are checked by fingerprint every time they load."
- "The online copy is private because Yahoo's data is for personal use; the data-use statement explains each source's terms."
- "User acceptance testing with the System Usability Scale: *[give the result once Part B is done]*."

### 11. Optional: accounts and My desk (1 min, only if switched on)

**Click:** **Log in** at the top right, sign in with the demo account on the log in page, then **My desk** in the top bar.

**Point at:** **Alerts**, **Since your last visit**, and **You vs the model** (the scorecard of your own Up or Down calls against the model), then the locked **Financial charts** and **Signal history** that guests see as "Members only".

**Say:** "Login is optional and off by default. When it is on, signed-in users get a saved watchlist, alerts from their own rules, a digest of what changed, and a scorecard comparing their own calls with the model. Only an email address and these saved settings are stored; the privacy statement lists them. Passwords never touch this app: Supabase handles them."

### 12. Close (½ min)

**Say:** "StockInsight gives honest decision support: it shows the data, a fairly reliable risk signal, a clearly labelled weak direction signal, explanations, a tamper-proof record and an assistant that refuses to give advice. Thank you; I'm happy to take questions."

## 3. If something goes wrong

| Problem | What to do | What to say |
| --- | --- | --- |
| Online app shows its sleep page | Press the wake-up button; if it takes over 30 seconds, switch to the laptop tab | "The free host sleeps when unused; here is the same app on my laptop." |
| Online app error or no sign-in | Switch to the laptop tab | Same as above |
| **No internet at all** | Use the laptop tab. The five evaluated stocks and Maybank are already saved, and the dashboard was tested with the network switched off. **Skip section 6** (Tesla needs a download) and **section 9**; show screenshot `05-assistant.png` instead. The company information and financials may also be missing; say so and show screenshots `09-company-info.png` and `10-financials.png` | "The assistant needs Google's service; here it is answering earlier." |
| "Gemini is temporarily unavailable" | Wait 5 seconds and ask again. If it fails twice, show `05-assistant.png` | "That's Google's free tier being busy; the rest of the dashboard is independent of it." |
| Tesla will not download (Yahoo busy) | Choose **NVDA** instead and point at the ⭐ label, or continue to Malaysia | "The data provider limits requests; already-saved stocks are unaffected." |
| A page is slow | Keep talking about what is loading; do not click again | — |
| Company info, key stats or financials say "Not available" | Carry on; this is Yahoo not answering or having no data for that stock. Show screenshots `09-company-info.png` and `10-financials.png` | "These come from Yahoo Finance and are descriptive only; the forecasts do not depend on them." |
| The company logo does not load | Carry on; the ticker circle is the fallback | "Logos come from a public icon service and are decoration only." |
| Laptop fails | Show the eleven screenshots from your phone or USB, in the order above | — |
| A number differs from what you expected | Don't explain it away; the page always shows the latest completed day | "These figures update after each trading day." |

## 4. Likely questions

| Question | Short answer | Where the evidence is |
| --- | --- | --- |
| Why is the direction forecast so weak? | Next-day direction is very hard to predict from price data alone. The project reports it honestly rather than tuning on the test set. Risk (volatility) is far more predictable, so it is shown first. | [Stage 4 results](stage4-results.md), [risk outlook results](risk-outlook-results.md) |
| How do you know there is no data leakage? | Time-ordered splits with purged boundaries (no target crosses into the next period), features using only past data, all stocks of a date kept together, and a final test run once and locked by a guard file. | [Stage 3](stage3-methodology.md) and [Stage 4](stage4-methodology.md) methodology |
| Why Logistic Regression and not something more complex? | Both were tuned on validation data. The Random Forest was ahead by only 0.009 Macro F1, inside the 0.01 simplicity rule set in the proposal, so the simpler Logistic Regression was chosen. It can also be explained exactly with SHAP. | [Stage 4 results](stage4-results.md) |
| Does it work on stocks it was not trained on? | Tested separately: direction 52.1% on 50 other US stocks (baseline 47.8%); risk outlook correct 67 of 100 with correlation 0.78. On Bursa: direction 52.8% on the 96 largest (baseline 45.2%). | [Generalisation](generalisation-results.md), [Bursa results](stage9-partb-results.md) |
| How do you stop the assistant inventing things? | It receives only a facts packet and a reviewed guide, has no tools, and follows fixed rules; answers were checked against the page. | [Stage 8 methodology](stage8-methodology.md), [Stage 10 results](stage10-results.md) |
| Why does the indicator dial say bullish while the direction forecast says bearish? | They measure different things. The dial counts five indicator readings on the latest day; the forecast is the model's estimate for the next day. The page says they can disagree. | [User guide, section 6.2](user-guide.md#62-technical-indicators-the-summary-dial) |
| What does login store, and is it safe? | Only an email address (Supabase keeps the password hash) and the user's saved watchlist, notes and calls, protected so each user reaches only their own rows. It is off by default and needs an ethics check before real participants use it. | [Login setup](login-setup.md), [Data use and privacy](data-use-and-privacy.md) |
| Could this be made public? | Not with Yahoo data, which is for personal use. A public version needs a licensed data provider. | [Data use and privacy](data-use-and-privacy.md) |
| What would you do next? | More user testing, a faster Technical indicators tab, a licensed data source, and more markets. | [Stage 11 results](stage11-results.md) |
