# Market desk: user guide

This guide is for anyone using the **Market desk** dashboard, including user-testing participants, the supervisor and examiners. It explains what each part of the screen means and how to use it. You need no knowledge of programming or trading.

Screenshots were taken on 28 November 2026, so the prices and dates in them will differ from what you see.

> **Important.** Market desk is a university decision-support prototype. It shows information and model estimates. It does **not** tell you to buy or sell, and it cannot predict prices with certainty. Do not use it as financial advice.

## Contents

1. [What Market desk does](#1-what-market-desk-does)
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

## 1. What Market desk does

Market desk shows the daily price history of a stock, together with two forecasts made by a model:

- **Risk outlook.** How much the price is likely to move up or down each day over the next 20 trading days: Low, Medium or High. This was tested as **fairly reliable**.
- **Next trading day direction.** Whether the model leans towards the price going up (**Bullish**) or down (**Bearish**) in the next session. This was tested as **low reliability**, close to a coin toss, and is shown as a secondary signal.

It covers every listed **US** stock (about 5,900) and every **Bursa Malaysia** stock (about 1,060). Five US stocks, Apple, Microsoft, Amazon, Alphabet and NVIDIA, were used to build and test the model. They are marked with a ⭐.

## 2. Opening the dashboard

**Online (private).** Open `https://capstone2-stockmarketdesk.streamlit.app` and sign in with the email address that was invited. Only invited people can open it. If you see "You do not have access", ask the developer to invite your email address.

- The first visit of the day can take up to a minute while the app wakes up and downloads Apple's prices.
- The online copy is for viewing. Its saved files reset when the app restarts.

**On the developer's laptop.** The developer starts it with the command in the [handover guide](handover-guide.md#3-starting-and-stopping-the-dashboard), and it opens at `http://127.0.0.1:8501`.

The page has two parts:

- the **sidebar** on the left, where you choose what to look at. On a phone or narrow window it folds away; open it with the arrow button (**>**) at the top left;
- the **main area** on the right, which shows the chosen stock.

## 3. Choosing a stock

![The stock page for Apple, with the sidebar on the left](images/user-guide/01-stock-page.png)

In the sidebar, from top to bottom:

1. **View.** *Stock* shows one stock in full. *Watchlist* shows your saved stocks side by side (section 7).
2. **Market.** *United States · USD* or *Malaysia (Bursa) · MYR*. Under it, a line says whether that market is open now, for example "Closed · next session Mon 30 Nov".
3. **Exchange** (US) or **Show** (Malaysia). This narrows the list. For Malaysia, *Top 100 (largest)* is the default; choose *All Bursa stocks* to see every one.
4. **Stock.** Click the box and **start typing**. You can type a symbol (TSLA), a company name (Tesla), or for Malaysia a short name, code or company (MAYBANK, 1155 or Malayan Banking). Then pick the stock from the list.

The first time anyone opens a stock, its price history is downloaded. This takes a few seconds and a message confirms it. After that it opens straight away.

When you switch market, the dashboard remembers the last stock you looked at in each market.

## 4. Reading a stock page

Read the page from top to bottom.

**The heading** shows the company name and symbol, and one of two labels:

- ⭐ **Evaluated**: one of the five stocks used to build and test the model;
- **Applied model**: any other stock. The same model is applied to it, and a note says how well it worked when tested on other stocks of that market.

**The freshness label** says whether the saved prices are current:

| Label | Meaning |
| --- | --- |
| Up to date · Completed daily data (green) | The latest finished trading day is saved. |
| Saved data needs a refresh (amber) | Newer trading days exist. Press **Refresh market data** (section 9). |

**The four cards** describe the latest completed trading day: the closing price, the change from the previous day (in money and %), the number of shares traded, and the date.

**Risk Outlook — Next 20 Trading Days.** This is the main forecast.

- **Risk level:** Low, Medium or High.
- **Typical daily price move:** the size of an ordinary day's move, up or down, for example 1.8%. Below it, the stock's own usual move is shown for comparison.
- **Reliability:** how often the risk level was right in testing, compared with guessing. For example, "Correct 57 of 100 times … (random guess: 33)".

![The direction forecast, the responsible-use notice and the tabs](images/user-guide/02-forecast.png)

**Next Trading Day Direction.** This is the secondary forecast.

- **Predicted direction:** Bullish (up) or Bearish (down).
- **Reliability:** always shown honestly. "Low · Correct about 50 of 100 times in testing" means it is close to a coin toss.
- **Exchange trading dates:** the input date (the last finished day the model used) and the target date (the day being forecast).
- **Forecast details:** the model's score for each direction and when the forecast was made.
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

Below the forecasts are seven tabs. Changing tab never changes the forecast.

| Tab | What it shows |
| --- | --- |
| **Overview** | A price chart with volume underneath. Choose a period (1M, 3M, 6M, YTD, 1Y, All or Custom) and *Line* or *Candlestick*. Drag across the chart to zoom; double-click to reset. |
| **Intraday** | Today's prices in five-minute steps during market hours. Press the refresh button for new bars. Auto-refresh (every two minutes) starts **off**. The provider's delay is not verified, so this is not a live trading feed. |
| **Technical indicators** | The price with 5-day and 20-day averages, plus RSI-14 and MACD, two common momentum measures. The first opening for a stock can take about 10 seconds. |
| **Signal history** | Past forecasts and whether they came true (see below). |
| **History** | The daily prices as a table, for the chosen chart period. |
| **Data quality** | Checks run on the downloaded data, and where and when it came from. |
| **About** | The project, its data sources, and data and privacy. |

![Signal history for Apple](images/user-guide/04-signal-history.png)

**Signal history** has two kinds of forecast, never mixed:

- **Recorded forecasts** were saved **before** the day they forecast. They are the honest live record. *Pending* means the target day has not finished yet.
- **Retrospective (post-research)** forecasts were calculated afterwards, for the period after the model was built.

Each summary is shown next to a simple **baseline** ("the price will move the same way as yesterday"), so you can see whether the model does better than that. A handful of recorded forecasts is too few to judge the model; the locked test under *Model information* is the main result.

## 7. Watchlist

To save a stock, press **☆ Add to watchlist** at the top right of its page. The button changes to **★ In watchlist**; press it again to remove the stock.

Choose **View → Watchlist** in the sidebar to see all your saved stocks in one table.

![The Watchlist page](images/user-guide/07-watchlist.png)

- Each row shows the last close, the day's change, whether the data is up to date, the risk outlook and the direction forecast.
- Click (tick) a row to open that stock.
- **Edit watchlist** lets you add or remove several stocks at once. It holds up to 30, and US and Malaysian stocks can be mixed.
- The list starts with the five ⭐ stocks.

**The watchlist is stored in the page's web address** (the part after `?watch=`). Nothing is saved on the server and there is no account. **Bookmark the page** to keep your list, or copy the address to share it.

## 8. The assistant (chat)

The round chat button at the bottom right opens the **Market desk assistant**. It explains the stock you are viewing in plain language, using only the figures on the dashboard.

![The assistant answering "How accurate is this model?"](images/user-guide/05-assistant.png)

- Click a **suggested question**, or type your own (up to 500 characters) and press Enter.
- The label at the top says which stock and which data date it is talking about. Switch stock in the sidebar to talk about another.
- Under each answer, a note says the answer is AI-generated; **check it against the dashboard**.
- The 🕘 button shows earlier conversations from this visit; the ✎ button starts a new chat.
- Limits: 20 questions per visit, a short pause between questions, and a shared daily limit.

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
| Show a direction estimate, honestly labelled as low reliability | Predict prices with certainty; the direction forecast is right only about half the time |
| Explain which indicators drove an estimate | Explain why the market actually moved (news, earnings and events are not used) |
| Keep an honest record of past forecasts | Account for your own situation, costs or taxes |

The data comes from **Yahoo Finance** through the `yfinance` tool and is for personal, non-commercial use. See [Data use and privacy](data-use-and-privacy.md).

## 11. Common questions and problems

| Question or problem | Answer |
| --- | --- |
| The page is blank or shows "Please wait" for a long time | The online app may be waking up. Wait a minute and reload. |
| "You do not have access" (online) | Your email address has not been invited. Ask the developer. |
| A stock says it could not be downloaded | Very new, suspended or rarely traded stocks may have no usable history. Try again later, or choose another stock. |
| "Saved data needs a refresh" | Press **Refresh market data**. |
| The prices differ slightly from another website | Market desk shows **adjusted** prices (corrected for dividends and splits) from completed days. Other sites may show unadjusted or live prices. |
| A ⚠ appears next to a direction forecast | The stock's recent behaviour is far outside what the model was trained on, so the direction forecast is even less dependable. |
| The Technical indicators tab is slow | The first opening for each stock takes about 10 seconds; later openings are quick. |
| The assistant says it has reached a limit | You have used 20 questions in this visit, or the daily limit was reached. Reload the page for a new visit, or try tomorrow. |
| The assistant says it is not set up | The Gemini key is missing on this copy. Everything else still works; tell the developer. |
| My watchlist disappeared | The list lives in the web address. Use the bookmarked address, or add the stocks again. |
| The sidebar is gone | Press the arrow button (**>**) at the top left. |

## 12. Words used on the screen

| Word | Meaning |
| --- | --- |
| **Adjusted price** | A price corrected for dividends and share splits, so that past and present prices can be compared fairly. |
| **Session / trading day** | One day on which the exchange is open. |
| **Bullish / Bearish** | Expecting the price to rise / to fall. |
| **Baseline** | A very simple rule used for comparison, such as "the same direction as yesterday". A useful model should beat it. |
| **Evaluated stock (⭐)** | One of the five US stocks used to build the model and tested in a locked final test. |
| **Applied model** | The same model used on a stock it was not built from. It was tested separately on 50 other US stocks and on Bursa stocks. |
| **Risk level** | How large ordinary daily price moves are expected to be over the next 20 trading days. |
| **Model score** | The model's internal estimate for a direction. It is **not** a probability of being right; a higher score does not mean a safer forecast. |
| **RSI-14** | Relative Strength Index over 14 days: a 0–100 measure of recent gains against losses. |
| **MACD** | Moving Average Convergence Divergence: the gap between a short and a long price average, used to describe momentum. |
| **SMA5 / SMA20** | Simple moving averages: the average closing price over the last 5 or 20 days. |
| **Volume** | The number of shares traded in the day. |
| **Candlestick** | A chart that shows each day's opening, highest, lowest and closing price. Green: closed higher than it opened; red: closed lower. |
