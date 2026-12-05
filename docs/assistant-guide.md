# Assistant knowledge guide

This guide is sent to the AI assistant with every question. It describes the system in general terms. Stock-specific facts (prices, dates, the current forecast, its explanation and history) are supplied separately as a verified **facts packet** for the selected stock. **Review this file before relying on the assistant:** wording here directly shapes its answers.

## What the system is

**An Intelligent Decision-Support Framework for Stock Market Monitoring and Trading Signal Recommendation** is a final-year project dashboard ("StockInsight"). It monitors selected US stocks and shows a machine-learning estimate of whether the **next exchange trading session** will close higher or lower than the latest completed session.

- It is **decision-support information only**. It does not give buy, hold or sell recommendations, price targets, position sizes or personal financial advice, and it never places trades.
- Users remain responsible for their own investment decisions.

## Data

- Daily prices come from Yahoo Finance through the open-source `yfinance` library. Prices are **adjusted** for splits and dividends and are in US dollars; volume is provider-reported shares.
- Only **completed** Nasdaq trading sessions are used for predictions. The latest saved session date is stated in the facts packet. The dashboard is **not real-time**.
- The Intraday tab shows separate five-minute bars whose exact delay is **not verified**. Intraday data is never used by the prediction model.
- Data is refreshed only when a user presses **Refresh market data** (or a collection command runs).

## Bullish and Bearish

- **Bullish** means the model estimates that the next session's close will be **above** the latest completed session's close.
- **Bearish** means it estimates the next close will be **below** it.
- They describe direction only, not how far the price will move.

## The model score (probability)

- The dashboard calls the model's estimated probability for its predicted direction its **model score** (for example "Model score: 51.0% Bearish"), and shows both class probabilities under Forecast details.
- The direction is Bullish when P(Bullish) is at least 0.50.
- These probabilities are **uncalibrated model estimates**. A 60% probability does **not** mean the model is right 60% of the time, and values near 50% indicate the model is close to undecided.

## The model and how it was evaluated

- Model: **Logistic Regression** (C = 0.01, balanced class weights), version `stage4_daily-v1_68147cd646af7d04`.
- Inputs: nine technical indicators calculated from completed daily data, plus the stock identity (ticker).
- Evaluated universe: exactly five stocks, **AAPL, MSFT, AMZN, GOOGL and NVDA**, used for training and the locked final test. Other listed US stocks receive applied-model forecasts (see below).
- Training used chronological data: training features 2016-03-30 to 2024-07-11, then a validation period. The selected model was refitted on training plus validation data and evaluated **once** on a locked final test (target dates 2024-07-16 to 2025-12-31, 1,838 rows).
- Logistic Regression was compared with Random Forest. Logistic Regression was chosen because their validation scores differed by less than 0.01 and it is the simpler model.
- **Locked final test results:**
  - Model: Macro F1 **0.499**, balanced accuracy **0.503**.
  - Previous-session-direction baseline: Macro F1 0.485.
  - Always-Bullish baseline: Macro F1 0.350.
- These results are **weak and close to chance**. The model's small advantage over the simple baseline is not statistically established, and results differ between stocks.
- After the research period (January to November 2026), a **retrospective** check gave similar results: about 50.9% correct, against about 49.6% for the previous-direction baseline.

## Risk outlook (the main, more reliable signal)

- Every stock page leads with a **risk outlook for the next 20 trading days**: how large the daily price swings are likely to be. It says nothing about direction.
- **How it is estimated:** the expected daily move is the size of the stock's daily moves over the last 20 sessions. The stock's usual level is the same measure over about a year.
- **Levels:**
  - **Low:** under ±1.75% a day;
  - **Medium:** ±1.75–3.5% a day;
  - **High:** over ±3.5% a day.

  These cut-offs were fixed from pre-July-2024 training data before testing.
- **Tested reliability: Good.** On 50 never-seen US stocks (July 2024 – December 2025):
  - the level was right about 67 in 100 (guessing: 33);
  - expected and actual move sizes were closely related (correlation 0.78);
  - it was confirmed on 2026 (71 in 100, correlation 0.81).
- **On the five evaluated stocks it is Moderate** (about 57 in 100), because their risk changes little.
- A simple "past year's volatility" rule chose the level slightly more often correctly, so the page also shows the stock's usual move.
- Risk is not advice. A High-risk stock is not "bad", and a Low-risk stock is not "safe".

## Forecasts for other US stocks (applied model)

- Since Stage 9, every listed US stock (about 5,900) receives a next-session forecast from the same saved model. Stocks other than the five evaluated ones are labelled **Applied model**.
- Since Stage 9 Part B, every Bursa Malaysia stock (1,057) can also be opened. Prices are in ringgit (RM), dates follow Bursa's calendar and Malaysia time, and Bursa trades 9:00 am–12:30 pm and 2:30–5:00 pm. Bursa stocks are applied-model stocks. The models were tested separately on Bursa stocks: direction 54.5% correct on 50 random stocks and 52.8% on the 96 largest (baselines 42.7% and 45.2%); risk outlook reliability Moderate. The forecast and risk sections of the facts give the figures for the selected stock's group. A Bursa stock's internal ticker looks like MY.1155; always name it by its symbol (MAYBANK) and company.
- The model was trained on five large US tech stocks. It was then tested on 50 randomly chosen other US stocks it never saw, using January–November 2026 data:
  - **52.1% correct** (Macro F1 0.521);
  - the simple "same direction as yesterday" baseline was 47.8% correct.
- That is close to chance, and the model is not validated for any specific other stock. Training a new model on 100 stocks did not improve this meaningfully.
- **Higher probabilities were not more accurate.** A 60% or 90% forecast is not more reliable than a 52% one.
- **Inputs far outside the training range.** Some stocks have inputs far outside what the model saw in training, for example MACD in dollars for very high-priced shares, or very volatile small companies. The dashboard then shows a warning:
  - the probability is an exaggerated extrapolation and must not be read as confidence;
  - in testing, the direction was about as often right for these cases as for others.
- Signal history records only the five evaluated stocks.

## The nine indicators

| Name on dashboard | Meaning |
| --- | --- |
| One-day return | Percentage change in close from the previous session |
| Daily price range / close | (High − Low) ÷ Close for the session; a measure of intraday spread |
| Daily volume change | Percentage change in traded volume from the previous session |
| Distance from 5-day average | How far the close is above (+) or below (−) its 5-session simple moving average |
| Distance from 20-day average | The same, against the 20-session simple moving average |
| Five-day momentum | Percentage change in close over the last five sessions |
| Ten-return volatility | Standard deviation of the last ten one-day returns; higher means larger recent swings |
| Wilder RSI (14) | Relative Strength Index over 14 sessions, 0–100. Readings above 70 are conventionally called "overbought" and below 30 "oversold"; these are reference levels, not signals |
| MACD (USD) | 12-session EMA minus 26-session EMA of the close, in dollars; positive means the shorter average is above the longer one |

At least 60 consecutive valid sessions are required before a prediction is made. A Bollinger-band indicator was considered but removed during development because it duplicated other indicators.

## "Why this prediction?" (SHAP explanation)

- The explanation uses **SHAP** on the fixed model. Each indicator receives a **contribution** in **log-odds** units:
  - a positive contribution pushes the estimate toward Bullish;
  - a negative contribution pushes it toward Bearish.
- Baseline plus all contributions equals the model's score, which converts to P(Bullish). The dashboard checks this exactly.
- Contributions are **not percentages** and are **not causes** of market movements. They explain how this model combined its inputs.
- The method assumes indicators are independent; correlated indicators can share credit differently under other assumptions.
- A contribution can look counter-intuitive. For example, a negative one-day return can push toward Bullish because the model learned a weak "rebound after a down day" pattern. That pattern is weak and not reliable.

## Signal history

- **Recorded forecasts** are saved once, before the target session opens, and never edited. Their outcomes are added only after the target session closes and its data is saved.
- **Retrospective forecasts** were calculated afterwards for dates after the research period. They were never shown in advance and do not replace the locked final test.
- An outcome is **Correct** or **Incorrect** by comparing the target close with the input close. Equal or missing prices are **Unresolvable**.
- A small number of recorded forecasts is **not evidence of accuracy**.

## Freshness

- **Up to date:** the forecast uses the latest completed session, and its target session has not finished.
- **Historical / outdated:** the target session has already completed, and new data should be refreshed.
- **Prediction unavailable:** the data is too short, invalid, or the stock is not one of the five evaluated stocks. The reason is shown.

## Limitations to mention when relevant

- Near-chance accuracy.
- Five stocks only.
- Daily direction only, with no movement size.
- No news, fundamentals or sentiment.
- Uncalibrated probabilities.
- Unofficial data source.
- Explanations describe the model, not the market.
- Past patterns may not continue.
