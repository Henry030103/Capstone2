# StockInsight: user guide

This guide is for anyone using the **StockInsight** dashboard, including user-testing participants, the supervisor and examiners. It explains what each part of the screen means and how to use it. You need no knowledge of programming or trading.

Screenshots were taken on 29 November 2026, so the prices and dates in them will differ from what you see.

> **Important.** StockInsight is a university decision-support prototype. It shows information and model estimates. It does **not** tell you to buy or sell, and it cannot predict prices with certainty. Do not use it as financial advice.

## Contents

1. [What StockInsight does](#1-what-stockinsight-does)
2. [Opening the dashboard](#2-opening-the-dashboard)
3. [Choosing a stock](#3-choosing-a-stock)
4. [Reading a stock page](#4-reading-a-stock-page)
5. [Why this prediction?](#5-why-this-prediction)
6. [The tabs](#6-the-tabs)
7. [Watchlist](#7-watchlist)
8. [The assistant (chat)](#8-the-assistant-chat)
9. [Keeping data up to date](#9-keeping-data-up-to-date)
10. [What the dashboard can and cannot tell you](#10-what-the-dashboard-can-and-cannot-tell-you)
11. [Common questions and problems](#11-common-questions-and-problems)
12. [Words used on the screen](#12-words-used-on-the-screen)
13. [Optional: accounts and My desk](#13-optional-accounts-and-my-desk)

## 1. What StockInsight does

StockInsight shows the daily price history of a stock, together with two forecasts made by a model:

- **Risk outlook.** How much the price is likely to move up or down each day over the next 20 trading days: Low, Medium or High. This was tested as **fairly reliable**.
- **Next trading day direction.** Whether the model leans towards the price going up (**Bullish**) or down (**Bearish**) in the next session. It is shown as a secondary signal; the test results are in the **?** next to its title.

Each stock page also shows the price and how it has changed over time, a **Key facts** card, **company information**, **key statistics** and **financial charts** (revenue and profit). Gauges show the risk level, the direction estimate and a summary of technical indicators at a glance.

It covers every listed **US** stock (about 5,900) and every **Bursa Malaysia** stock (about 1,060). Five US stocks, Apple, Microsoft, Amazon, Alphabet and NVIDIA, were used to build and test the model. They are marked with a ⭐.

## 2. Opening the dashboard

**Online (private).** Open `https://capstone2-stockmarketdesk.streamlit.app` and sign in with the email address that was invited. Only invited people can open it. If you see "You do not have access", ask the developer to invite your email address.

- The first visit of the day can take up to a minute while the app wakes up and downloads Apple's prices.
- The online copy is for viewing. Its saved files reset when the app restarts.

**On the developer's laptop.** The developer starts it with the command in the [handover guide](handover-guide.md#3-starting-and-stopping-the-dashboard), and it opens at `http://127.0.0.1:8501`.

![The StockInsight home page: the top bar, the hero and the start of Markets at a glance](images/user-guide/12-home.png)

**The home page.** The first time you open StockInsight in a browser tab, you see the home page. It shows:

- what StockInsight does, with buttons to **Get started for free** (create an account) or **Explore as guest**. When accounts are switched off there is a single **Open the dashboard** button instead;
- **Markets at a glance**: the latest completed session for Apple, Microsoft, Amazon, Alphabet, NVIDIA and Maybank, each with a small 40-day price line. Press **Open AAPL** (or any other) to go straight to that stock;
- a short *How it works* and the project's tested results.

After you leave the home page it stays out of the way for the rest of the visit. Press **Home** in the top bar to come back to it. Signed-in members go straight to the dashboard.

The top bar runs across the top of every page: **Home**, **Stock**, **Watchlist** and, when accounts are on, **My desk**, with **Log in** and **Get started** (or your menu, once signed in) at the top right. On a phone or narrow window the page links fold into a **Menu** button next to Log in.

The dashboard has two parts:

- the **sidebar** on the left, where you choose the market and the stock. On a phone or narrow window it folds away; open it with the arrow button (**»**) at the top left. On a phone the Stock page reminds you of this just under the stock name;
- the **main area** on the right, which shows the chosen stock.

## 3. Choosing a stock

![The stock page for Apple, with the sidebar on the left](images/user-guide/01-stock-page.png)

In the sidebar, from top to bottom:

1. **View.** *Stock* shows one stock in full. *Watchlist* shows your saved stocks side by side (section 7). *My desk* appears only when accounts are switched on (section 13).
2. **Market.** *United States · USD* or *Malaysia (Bursa) · MYR*. Under it, a line says whether that market is open now, for example "Closed · next session Mon 30 Nov".
3. **Exchange** (US) or **Show** (Malaysia). This narrows the list. For Malaysia, *Top 100 (largest)* is the default; choose *All Bursa stocks* to see every one.
4. **Stock.** Click the box and **start typing**. You can type a symbol (TSLA), a company name (Tesla), or for Malaysia a short name, code or company (MAYBANK, 1155 or Malayan Banking). Then pick the stock from the list.

The first time anyone opens a stock, its price history is downloaded. This takes a few seconds and a message confirms it. After that it opens straight away.

When you switch market, the dashboard remembers the last stock you looked at in each market.

## 4. Reading a stock page

Read the page from top to bottom.

**The heading** shows the company **logo** (or the ticker symbol if no logo is available), the company name, and its symbol and exchange. Under it is one of two labels:

- ⭐ **Evaluated**: one of the five stocks used to build and test the model;
- **Applied model**: any other stock. The same model is applied to it, and a note says how well it worked when tested on other stocks of that market.

**The freshness label** says whether the saved prices are current:

| Label | Meaning |
| --- | --- |
| Up to date (green) | The latest finished trading day is saved. |
| Older data · press Refresh market data (amber) | Newer trading days exist. Press **Refresh market data** (section 9). |

Next to the label, *Prices up to* gives the date of the latest saved prices. When and where the data was downloaded is listed in the **Data quality** tab.

**The price** is shown large, with the change from the previous trading day in money and %, in green (up) or red (down). The line under it gives the date of that closing price. Prices are *adjusted* closing prices (section 12).

**At a glance.** Right under the price, two boxes give the short answers: the **risk** for the next 20 trading days (for example *Low, moves about 1.2% a day*) and the **direction** for the next trading day (for example *↓ Bearish (down)*), with how often the direction was right in testing. The full panels further down explain both.

**The price chart** sits directly under the price. Choose a period (1M, 3M, 6M, YTD, 1Y, All or Custom) and *Line* or *Candlestick*. The line and its shading are green when the price rose over the chosen period and red when it fell. Volume (shares traded) is shown underneath. Drag across the chart to zoom; double-click (double-tap on a phone) to reset. On a phone the chart toolbar is hidden so it does not cover the chart title.

**The period tiles** under the chart show how much the price has changed over 1 day, 5 days, 1 month, 3 months, 6 months, year to date, 1 year, 5 years and all saved time. Green is a rise and red a fall. A tile reads **n/a** when the saved history does not go back far enough, so it never guesses.

![The price tiles and the Key facts card](images/user-guide/08-tiles-and-key-facts.png)

**Key facts today** is a card with one short fact at a time, such as the latest move, the 52-week range, how big recent daily moves have been, trading volume against normal, and how far the price is from its 20- and 200-day averages. Use the **‹ Previous fact** and **Next fact ›** buttons to move between facts. The facts are worked out only from the saved daily prices. They are **not news** and **not advice**.

**Risk Outlook — Next 20 Trading Days.** This is the main forecast, drawn as a dial with three zones (Low, Medium, High). The needle's position follows the size of the expected daily move.

- **Risk level:** Low, Medium or High.
- **Typical daily price move:** the size of an ordinary day's move, up or down, for example 1.8%. Below it, the stock's own usual move is shown for comparison.
- **Reliability:** Good or Moderate, based on how well the risk level matched what happened in testing. The test results are in the **?** next to the title.

![The risk and direction dials, the responsible-use notice and the tabs](images/user-guide/02-forecast.png)

**Next Trading Day Direction.** This is the secondary forecast, shown as a dial split into two halves: red on the left for down, green on the right for up. The predicted half is coloured and the needle points to it; the other half is grey.

- **Predicted direction:** Bullish (up) or Bearish (down). **The needle shows the direction only, not how confident the model is.** The model's score is not a measure of confidence (see section 12). The test results are in the **?** next to the title.
- **Why this forecast:** the top three drivers behind this forecast, each with ↑ (pushes the forecast up) or ↓ (pushes it down). The full list is under **Why this prediction?**
- **For trading day:** the day being forecast, and the last finished trading day whose prices the model used. The exact input and target dates are also under **Forecast details**.
- **Forecast details:** the model's score for each direction, when the forecast was made, and how it did in testing (52 of 100 correct on 50 other US stocks).
- **Model information:** the model's test results.

The line starting **"Decision-support information only, not financial advice"** is always shown under the forecast. It is a reminder that these are model estimates.

Hover over or tap any **ⓘ** or **?** icon for a short explanation.

## 5. Why this prediction?

Open **Why this prediction?** under the direction forecast to see which indicators pushed the model's estimate up or down.

![The explanation chart: green bars push towards Bullish, red bars towards Bearish](images/user-guide/03-explanation.png)

- **Green bars** pushed the estimate towards **Bullish**; **red bars** pushed it towards **Bearish**. Longer bars mattered more.
- Two sentences name the **strongest push** each way, with the indicator's value.
- The table lists every indicator, its value and its contribution.

This explains **how the model reached its estimate**. It does not explain why the price actually moves, and it does not make the forecast more reliable.

## 6. The tabs

Below the forecasts are eight tabs. Changing tab never changes the forecast.

| Tab | What it shows |
| --- | --- |
| **Overview** | The **Biggest drop in 5 years** card (section 6.4), then **Company info** (sector, industry, CEO, headquarters, employees, website and a short description), **Key stats** and **Financials** (section 6.1). |
| **What if** | **What if I had bought?** Choose a past date and an amount to see what it would be worth today and how rough the ride was (section 6.4). |
| **Intraday** | Today's prices in five-minute steps during market hours. Press the refresh button for new bars. Auto-refresh (every two minutes) starts **off**. The provider's delay is not verified, so this is not a live trading feed. |
| **Technical indicators** | An **Indicator summary** dial (section 6.2), then the price with 5-day and 20-day averages, plus RSI-14 and MACD, two common momentum measures. The first opening for a stock can take about 10 seconds. |
| **Signal history** | Past forecasts and whether they came true (see below). |
| **History** | The daily prices as a table, for the chosen chart period. |
| **Data quality** | Checks run on the downloaded data, and where and when it came from. |
| **About** | The project, its data sources, and data and privacy. |

### 6.1 Overview: company information, key statistics and financials

![Company information and key statistics](images/user-guide/09-company-info.png)

- **Company info** and **Key stats** (market value, dividend yield, price-to-earnings ratio, earnings per share, net income, revenue, shares available to trade and beta) come from **Yahoo Finance**. Revenue and net income are the latest **trailing twelve months (TTM)**. A value Yahoo does not provide reads **Not available**; nothing is estimated.
- This information describes the company. **It is not used by the forecasting model.**

![The Financials section (shown as a signed-in member sees it)](images/user-guide/10-financials.png)

- **Performance** shows revenue (grey bars) and net income (green bars; red for a loss) for recent years, with the **net margin** (net income as a % of revenue) as a line. Choose *Annual* or *Quarterly* above the charts.
- **Revenue to profit conversion** is a waterfall for the latest period: it starts at revenue, subtracts costs and taxes step by step, and ends at net income. Banks do not report some lines (such as gross profit), so those steps are left out and a subtotal worked out from reported lines is marked "implied".
- If Yahoo has no statements for a stock, a message says so. The rest of the page is unaffected.

### 6.2 Technical indicators: the summary dial

![The indicator summary dial and its five readings](images/user-guide/11-indicator-summary.png)

The **Indicator summary** counts five simple readings on the latest saved day (price against its 20-day average, 5-day against 20-day average, RSI-14, MACD and 5-day momentum). Each is **Bullish**, **Bearish** or **Neutral**, and the dial shows their balance from *Strongly bearish* to *Strongly bullish*. **This is separate from the Next Trading Day Direction forecast, so the two can disagree.** It describes where the indicators sit now; it is not a forecast.

### 6.3 Signal history

![Signal history for Apple (shown as a signed-in member sees it)](images/user-guide/04-signal-history.png)

**Signal history** has two kinds of forecast, never mixed:

- **Recorded forecasts** were saved **before** the day they forecast. They are the honest live record. *Pending* means the target day has not finished yet.
- **Retrospective (post-research)** forecasts were calculated afterwards, for the period after the model was built.

Each summary is shown next to a simple **baseline** ("the price will move the same way as yesterday"), so you can see whether the model does better than that. A handful of recorded forecasts is too few to judge the model; the locked test under *Model information* is the main result.

### 6.4 Biggest drop in 5 years and "What if I had bought?"

Both look only at what already happened to the stock's saved daily closing prices (adjusted for splits and dividends). They do **not** predict anything, and past results do not predict the future.

- **Biggest drop in 5 years** (top of the Overview tab) shows the stock's **worst fall** in the last five years, the **previous recovery from low to high** (how long the price took to climb from its lowest point back to the earlier high), and the **biggest dip in a typical year**. A line underneath turns the worst fall into money: for every 1,000 invested, what it would have shown at the lowest point. A stock with less than about a year of saved prices shows a short note instead.
- **What if I had bought?** (the **What if** tab) asks for a **Bought on** date and an **Amount**. It shows what that amount would be worth on the last saved day, the **worst point on the way** (the lowest value and when), and the **longest wait to break even** (the longest stretch below the amount you put in). If the date is not a trading day, the next trading day's closing price is used. Fees, taxes and the exact price a real order would have received are ignored.

## 7. Watchlist

To save a stock, press **☆ Add to watchlist** at the top right of its page. The button changes to **★ In watchlist**; press it again to remove the stock.

Press **Watchlist** in the top bar to see all your saved stocks in one table.

![The Watchlist page](images/user-guide/07-watchlist.png)

- **Your watchlist at a glance** sits above the table. It counts how many of your stocks have Low, Medium and High risk, shows the mix as a coloured bar, and adds one plain sentence (for example, which stock is the most volatile). It uses the same risk levels as the table, so it adds no new forecast. A stock that has not been downloaded yet is left out, and the card says so.
- Each row shows the direction forecast and the risk outlook first (so they fit on a phone screen), then the last close, the day's change, the company name and whether the data is up to date (*Up to date* or *Older data*). On a phone, swipe the table sideways to see the rest. **What the columns mean** above the table explains each column.
- The page opens in a second or two: each stock's forecast is saved after it is first worked out, and worked out again only when the stock's prices or the model change.
- Click (tick) a row to open that stock.
- **Edit watchlist** lets you add or remove several stocks at once. It holds up to 30, and US and Malaysian stocks can be mixed.
- The list starts with the five ⭐ stocks.

**The watchlist is stored in the page's web address** (the part after `?watch=`). Nothing is saved on the server and, by default, there is no account (an optional account that saves the list for you is described in section 13). **Bookmark the page** to keep your list, or copy the address to share it.

## 8. The assistant (chat)

The round chat button at the bottom right opens the **StockInsight assistant**. It explains the stock you are viewing in plain language, using only the figures on the dashboard.

![The assistant answering "How accurate is this model?"](images/user-guide/05-assistant.png)

- Click a **suggested question**, or type your own (up to 500 characters) and press Enter.
- The label at the top says which stock and which data date it is talking about. Switch stock in the sidebar to talk about another.
- Under each answer, a note says the answer is AI-generated; **check it against the dashboard**.
- The 🕘 button shows earlier conversations from this visit; the ✎ button starts a new chat.
- Limits: 20 questions per visit, a short pause between questions, and a shared daily limit. If accounts are switched on (section 13), visitors who have not signed in get 5 questions per visit.

The assistant will **not** give buy, sell or hold advice, price targets or guarantees. It politely refuses such questions.

> **Privacy.** Questions are sent to Google's Gemini service (free tier). Google may use them to improve its products and people may read them. **Do not type personal information** such as your name, accounts or investments.

## 9. Keeping data up to date

Prices are saved after each trading day; nothing updates by itself on the stock page.

![A Malaysian stock whose saved data needs a refresh](images/user-guide/06-malaysia.png)

When the label says **Saved data needs a refresh**, press **Refresh market data** (top right). The dashboard downloads the latest history, checks it, and replaces the saved copy only if the new data passes the checks. Your old data is kept if anything goes wrong.

- After a refresh, the same stock can be refreshed again after **5 minutes**.
- If a download fails, a message explains why. Press **Try again** later.
- The forecasts update automatically after a refresh.

## 10. What the dashboard can and cannot tell you

| It can | It cannot |
| --- | --- |
| Show a stock's daily price and volume history, checked for errors | Give real-time prices (daily data is from finished trading days; intraday delay is not verified) |
| Estimate how much a stock is likely to move each day (fairly reliable in testing) | Tell you whether to buy, sell or hold |
| Show a direction estimate, with its test results in Forecast details | Predict prices with certainty; the direction forecast is right only about half the time |
| Explain which indicators drove an estimate | Explain why the market actually moved (news, earnings and events are not used) |
| Show company facts and reported financial figures from Yahoo Finance | Guarantee those figures are complete or current; they can be delayed or missing, and they are not used by the model |
| Keep an honest record of past forecasts | Account for your own situation, costs or taxes |

The data comes from **Yahoo Finance** through the `yfinance` tool and is for personal, non-commercial use. See [Data use and privacy](data-use-and-privacy.md).

## 11. Common questions and problems

| Question or problem | Answer |
| --- | --- |
| The page is blank or shows "Please wait" for a long time | The online app may be waking up. Wait a minute and reload. |
| "You do not have access" (online) | Your email address has not been invited. Ask the developer. |
| A stock says it could not be downloaded | Very new, suspended or rarely traded stocks may have no usable history. Try again later, or choose another stock. |
| "Saved data needs a refresh" | Press **Refresh market data**. |
| The prices differ slightly from another website | StockInsight shows **adjusted** prices (corrected for dividends and splits) from completed days. Other sites may show unadjusted or live prices. |
| A ⚠ appears next to a direction forecast | The stock's recent behaviour is far outside what the model was trained on, so the direction forecast is even less dependable. |
| The Technical indicators tab is slow | The first opening for each stock takes about 10 seconds; later openings are quick. |
| The assistant says it has reached a limit | You have used 20 questions in this visit, or the daily limit was reached. Reload the page for a new visit, or try tomorrow. |
| The assistant says it is not set up | The Gemini key is missing on this copy. Everything else still works; tell the developer. |
| My watchlist disappeared | The list lives in the web address. Use the bookmarked address, or add the stocks again. |
| The sidebar is gone | Press the arrow button (**»**) at the top left. |
| The company logo is missing (a circle with the ticker is shown instead) | Logos load from a public icon service. If it is unavailable or the company's website is unknown, the ticker is shown. Nothing else is affected. |
| A key statistic says **Not available**, or the Financials section says statements are unavailable | Yahoo Finance did not provide that figure for this stock. This is common for some Malaysian stocks. Nothing is estimated. |
| A period tile says **n/a** | The saved history does not go back that far. |
| The indicator summary says Strongly bullish but the direction forecast says Bearish | They are different things (section 6.2). The summary describes current indicators; the forecast is the model's estimate for the next day. |

## 12. Words used on the screen

| Word | Meaning |
| --- | --- |
| **Adjusted price** | A price corrected for dividends and share splits, so that past and present prices can be compared fairly. |
| **Session / trading day** | One day on which the exchange is open. |
| **Bullish / Bearish** | Expecting the price to rise / to fall. |
| **Baseline** | A very simple rule used for comparison, such as "the same direction as yesterday". A useful model should beat it. |
| **Evaluated stock (⭐)** | One of the five US stocks used to build the model and tested in a locked final test. |
| **Applied model** | The same model used on a stock it was not built from. It was tested separately on 50 other US stocks and on Bursa stocks. |
| **Worst fall (drawdown)** | The biggest drop from a price high to the lowest point after it, as a percentage. |
| **Risk level** | How large ordinary daily price moves are expected to be over the next 20 trading days. |
| **Model score** | The model's internal estimate for a direction. It is **not** a probability of being right; a higher score does not mean a safer forecast. |
| **RSI-14** | Relative Strength Index over 14 days: a 0–100 measure of recent gains against losses. |
| **MACD** | Moving Average Convergence Divergence: the gap between a short and a long price average, used to describe momentum. |
| **SMA5 / SMA20** | Simple moving averages: the average closing price over the last 5 or 20 days. |
| **Volume** | The number of shares traded in the day. |
| **Dial (gauge)** | A half-circle with a needle. For the risk outlook the needle follows the expected daily move; for the direction forecast the dial has just two halves (down, up) and the needle only shows which one was predicted. |
| **TTM** | Trailing twelve months: the most recent four reported quarters added together. |
| **Net margin** | Net income divided by revenue, as a percentage. |
| **Waterfall chart** | A chart that starts at one figure and shows each step up or down until it reaches the final figure. |
| **Candlestick** | A chart that shows each day's opening, highest, lowest and closing price. Green: closed higher than it opened; red: closed lower. |

## 13. Optional: accounts and My desk

Signing in is **optional and switched off by default**. When the developer switches it on, an **Account** box appears at the top of the sidebar. You can use the dashboard without an account, but signed-in users also get:

| Feature | Guest | Signed in |
| --- | --- | --- |
| Prices, chart, tiles, key facts, dials, forecasts, company info and key stats | yes | yes |
| **Financial charts** and the **Signal history** tab | locked | yes |
| **Watchlist** | kept in the page address only | saved to your account, so it follows you to any device |
| **Default view** (market, stock, chart period and chart view) | no | saved with *Save current view as my default* |
| **Assistant questions per visit** | 5 | 20 |
| **My desk** (top bar) | locked | yes |

**Creating an account.** Press **Get started** at the top right. A full page opens with *Create your account*. Enter your email and a password of at least 8 characters, tick the box about how your data is used, and press *Create account*. Confirm the email you receive, then press **Log in** at the top right and sign in. After signing in, the round button with your initial at the top right opens your menu: My desk, Watchlist, Save current view as my default, and Sign out. If the app shows **Continue with Google** above the email boxes, you can instead press it and pick your Gmail account: no separate password is needed, and the first time it also creates your account. *Forgot password?* on the log in page emails you a reset link. Your password is handled by the Supabase service and is never stored by StockInsight. Refreshing the browser tab signs you out; signing in again restores your saved watchlist and defaults.

![The Create your account page, with Sign up with Google above the email form](images/user-guide/13-sign-up.png)

![The Log in page, with Continue with Google above the email form](images/user-guide/15-log-in.png)

![My desk before signing in: a Members only notice](images/user-guide/14-my-desk.png)

**My desk** gathers things that only make sense for you:

- **Alerts** from your own rules, for example "AAPL: the risk level is High". Set rules under **My notes and alerts** on a stock page: a private note (up to 500 characters; do not enter personal information), *alert me when the risk level is High* and *alert me when a one-day move is larger than X%*. Alerts appear when you open My desk; nothing is emailed.
- **Since your last visit** lists what changed in your watchlist (price, risk level, direction forecast). Press **Mark all as seen** to count changes from now.
- **You vs the model.** On a stock page, under the direction forecast, press **I think Up** or **I think Down** to make your own call for the next trading day. After that day closes, My desk scores your call against the real result and against the model's forecast. A higher close than the previous session counts as Up; unchanged days are not scored. This is for learning, not advice, and a few days is too short to judge how well a forecast does.
- **Watchlist at a glance** with your notes.

To remove your saved data, open your menu (the round button with your initial) and use *Delete my saved settings*. Ask the developer if you want your account deleted completely. See [Data use and privacy](data-use-and-privacy.md) for exactly what is stored.
