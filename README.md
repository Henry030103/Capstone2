# StockInsight

**An Intelligent Decision-Support Framework for Stock Market Monitoring and Trading Signal Recommendation**

A final year capstone project by Tan Hong Zhang.

StockInsight is a web dashboard for following **US** and **Bursa Malaysia** stocks. It shows each stock's price history, how risky it is likely to be over the next 20 trading days, a next-day direction estimate with an explanation, company information and an AI assistant, all in plain language.

> **Not financial advice.** StockInsight is a university decision-support prototype. It does not tell you to buy or sell, it does not place trades, and it cannot predict prices with certainty.

![The StockInsight home page](docs/images/user-guide/12-home.png)

## Contents

- [What you can do](#what-you-can-do)
- [How well the forecasts work](#how-well-the-forecasts-work)
- [How it works](#how-it-works)
- [Technology](#technology)
- [Run it on your computer](#run-it-on-your-computer)
- [Online version](#online-version)
- [Testing](#testing)
- [Project structure](#project-structure)
- [Data, privacy and limitations](#data-privacy-and-limitations)
- [Documentation](#documentation)

## What you can do

### Find a stock

Choose a market (**United States · USD** or **Malaysia (Bursa) · MYR**), then type a symbol, company name or Bursa code, such as `TSLA`, `Tesla`, `MAYBANK` or `1155`. About 5,900 US stocks and 1,060 Bursa stocks are searchable. A stock's history is downloaded the first time it is opened.

### Read the stock page

![The stock page for Apple](docs/images/user-guide/01-stock-page.png)

| Part of the page | What it tells you |
| --- | --- |
| Price header | Latest adjusted closing price, the day's change and whether the saved data is up to date |
| At a glance | The risk level and the predicted direction in two short boxes |
| Price chart | Line or candlestick chart with volume, over 1M, 3M, 6M, YTD, 1Y, all time or a custom range |
| Period tiles | Price change from 1 day up to 5 years and all saved time |
| Key facts today | Short facts worked out from saved prices, such as the 52-week range and unusual volume |
| **Risk outlook** (main forecast) | Low, Medium or High daily price movement expected over the next 20 trading days |
| **Next trading day direction** (secondary) | Bullish (up) or Bearish (down), with the main drivers behind it |
| Why this prediction? | A SHAP chart showing which indicators pushed the estimate up or down |

![The risk outlook and direction forecast](docs/images/user-guide/02-forecast.png)

### Explore the eight tabs

| Tab | Contents |
| --- | --- |
| **Overview** | Biggest drop in 5 years, company information, key statistics, revenue and profit charts |
| **What if** | What an amount invested on a past date would be worth now, and how far it fell on the way |
| **Intraday** | Five-minute prices during market hours, with manual or optional auto-refresh |
| **Technical indicators** | Indicator summary dial, 5-day and 20-day averages, RSI-14 and MACD |
| **Signal history** | Past forecasts and whether they came true, compared with a simple baseline |
| **History** | Daily prices as a table |
| **Data quality** | Checks on the downloaded data, and where and when it came from |
| **About** | The project, data sources and privacy |

### Keep a watchlist

Save up to 30 US and Malaysian stocks and compare them side by side. A summary card counts how many are Low, Medium and High risk. The list is kept in the page address, so you can bookmark it without an account.

![The Watchlist page](docs/images/user-guide/07-watchlist.png)

### Ask the assistant

A chat button on every page opens an assistant that explains the selected stock using only the dashboard's own figures. It refuses buy, sell or hold advice, price targets and guarantees. It uses Google's Gemini free tier, so do not type personal information.

### Optional account

When accounts are switched on, you can sign up with email or Google. Signed-in users get:

- financial charts and Signal history;
- a watchlist and default view saved to the account;
- **My desk**: your own alerts, private notes, changes since your last visit and your Up or Down calls scored against the model;
- 20 assistant questions per visit instead of 5.

See the [user guide](docs/user-guide.md) for a full walkthrough with screenshots.

## How well the forecasts work

The **risk outlook** is the more useful forecast. The **direction forecast is close to chance** and should not be relied on by itself.

| Test | Result | Comparison |
| --- | --- | --- |
| Risk level, 50 unseen US stocks | **67% correct**, correlation 0.78 | 33% by guessing |
| Risk level, Bursa stocks | 67% on the largest, 56% on random stocks | 33% by guessing |
| Direction, 50 unseen US stocks (2026) | 52.1% correct | 47.8% for "same direction as yesterday" |
| Direction, 50 random Bursa stocks | 54.5% correct | 42.7% baseline |
| Direction, 96 largest Bursa stocks | 52.8% correct | 45.2% baseline |
| Direction, locked final test (five stocks) | Macro F1 0.499 | 0.485 previous direction, 0.350 majority class |

- For the five large technology stocks used to build the model, risk reliability is only **Moderate**.
- A simple "past year's volatility" rule chose the US risk level slightly more often (73%) than the method used here.
- A higher model score does **not** mean a direction forecast is more likely to be right.

Details: [risk outlook results](docs/risk-outlook-results.md), [generalisation results](docs/generalisation-results.md), [Bursa results](docs/stage9-partb-results.md) and [final model results](docs/stage4-results.md).

## How it works

```text
Yahoo Finance ──► download and validate ──► versioned daily data
                                                   │
                        ┌──────────────────────────┼─────────────────────────┐
                        ▼                          ▼                         ▼
                 Risk outlook              Direction model            Charts, indicators,
          (recent size of price moves)  (Logistic Regression + SHAP)   facts and history
                        └──────────────────────────┼─────────────────────────┘
                                                   ▼
                                  Streamlit dashboard and AI assistant
```

**Risk outlook.** The standard deviation of the last 20 daily returns estimates the typical daily move over the next 20 trading days: Low is under 1.75% a day, Medium 1.75% to 3.5%, and High over 3.5%. The method and cut-offs were fixed before the formal test.

**Direction model.** Logistic Regression (`C=0.01`, balanced class weights) using nine price and volume indicators plus the ticker, trained on Apple, Microsoft, Amazon, Alphabet and NVIDIA. It was chosen over Random Forest and simple baselines using time-ordered validation that prevents future data leaking into training. Research data covers 2016 to 2025 and the final test was run once.

**Forecast record.** Each forecast saved before its target day is scored only after that day closes. Forecasts calculated afterwards are labelled separately and never mixed in.

**Assistant.** It receives a "facts packet" built from saved data, a reviewed [knowledge guide](docs/assistant-guide.md) and fixed rules.

## Technology

| Area | Tools |
| --- | --- |
| Language | Python 3.13 |
| Web app | Streamlit, Plotly |
| Data | yfinance, pandas, pyarrow, pandas_market_calendars |
| Machine learning | scikit-learn, SHAP |
| AI assistant | Google Gemini API |
| Accounts (optional) | Supabase |
| Storage | Parquet files and SQLite |
| Testing | pytest |

## Run it on your computer

You need **Python 3.13 (64-bit)**, **Git** and an internet connection. The commands are for Windows PowerShell.

1. Download the code. Use a short folder path, because Windows limits path length.

   ```powershell
   git clone https://github.com/Henry030103/Capstone2.git C:\Capstone2
   ```

2. Go to the folder.

   ```powershell
   cd C:\Capstone2
   ```

3. Create the environment.

   ```powershell
   py -3.13 -m venv .venv
   ```

4. Install the packages.

   ```powershell
   .venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

5. Start the dashboard.

   ```powershell
   .venv\Scripts\python.exe -m streamlit run app.py
   ```

Open the address shown in the terminal, usually `http://localhost:8501`. Press **Ctrl+C** to stop.

Price data is not stored in this repository, so the first time you open a stock takes a few seconds while it downloads. The trained model is included, so no training is needed.

### Optional settings

Put these in `.streamlit/secrets.toml`, which Git ignores. Never commit this file.

| Feature | Setup |
| --- | --- |
| AI assistant | `GEMINI_API_KEY = "your-key"` |
| Accounts and My desk | Follow [login setup](docs/login-setup.md) |

Everything else works without them.

## Online version

`https://capstone2-stockmarketdesk.streamlit.app`

The online copy is **private**: only invited email addresses can open it. The first visit after it has been idle can take up to a minute, and its saved files reset when it restarts.

## Testing

The project has over 1,000 automated tests covering data validation, leakage prevention, forecasts, pages, security and accessibility. Tests use synthetic data, and some are skipped when local research data is absent.

```powershell
.venv\Scripts\python.exe -m pytest -q
```

User acceptance testing materials, including the System Usability Scale questionnaire, are in [docs/uat](docs/uat/README.md).

## Project structure

| Path | Purpose |
| --- | --- |
| `app.py` | Entry point of the web app |
| `src/` | Program code; `dashboard*.py` files draw the screens |
| `config/` | Stocks, markets, calendars and model settings |
| `models/` | The trained model and its evaluation evidence |
| `tests/` | Automated tests |
| `reports/` | Saved evaluation and test reports |
| `docs/` | Guides, methods and results for each stage |
| `reference/` | Offline copies of the stock lists |
| `deploy/` | Forecast history used by the online copy |
| `scripts/` | Daily forecast recording job |

## Data, privacy and limitations

- Prices and company figures come from **Yahoo Finance** through the unofficial `yfinance` library, for personal, non-commercial use. A public release would need a licensed data provider.
- Prices are **adjusted** for dividends and share splits, so they can differ from other websites.
- Daily data covers finished trading days. Intraday data has an unverified delay and is not a live trading feed.
- Forecasts use price and volume only, not news, earnings or events.
- Company figures can be missing, especially for some Malaysian stocks. Nothing is estimated.
- With accounts off, no names or email addresses are stored.

Full details: [data use and privacy](docs/data-use-and-privacy.md).

## Documentation

| Document | For |
| --- | --- |
| [User guide](docs/user-guide.md) | How to use the dashboard |
| [Handover guide](docs/handover-guide.md) | Setup, routine jobs, backup and troubleshooting |
| [Data use and privacy](docs/data-use-and-privacy.md) | Sources, terms and stored data |
| [Demonstration script](docs/demo-script.md) | Presenting the project |
| [Development roadmap](docs/development-roadmap.md) | How the project was staged |
| [Stage 10 results](docs/stage10-results.md) | System testing and defects fixed |
| [Stage 11 results](docs/stage11-results.md) | Deployment |

The method and results for each earlier stage are also in [docs](docs/).
