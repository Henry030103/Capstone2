# Data use and privacy statement

Stage 11.4, checked 28 November 2026; updated 29 November 2026 for the redesigned stock page (company information, financial statements and logos), and 6 December 2026 for the optional *Continue with Google* sign-in. This statement explains where the dashboard's data comes from, what the terms of each source allow, and what the dashboard stores about its users. It applies to the local copy on the developer's laptop and the private hosted copy at `capstone2-stockmarketdesk.streamlit.app`.

## 1. Data sources and their terms

| Source | Used for | What its terms say | How this project complies |
| --- | --- | --- | --- |
| **Yahoo Finance**, through the open-source `yfinance` library | Daily and five-minute prices and volumes; the Bursa Malaysia stock list (Yahoo's screener); company profile (sector, industry, website, description, executives' names, headquarters) and key statistics; reported income statements (revenue, costs, net income) | The yfinance project states that Yahoo's data is intended for **personal use only**, and that yfinance is not affiliated with or endorsed by Yahoo. Yahoo's Terms of Service grant a personal, non-transferable, revocable licence. No Yahoo term was found that allows public redistribution. | Used for a non-commercial university prototype. **The hosted copy is private:** only invited, signed-in viewers can open it. Downloaded prices (`data/`) are never committed to GitHub. Every page names the source ("Yahoo Finance via yfinance"). No data is sold, exported or offered for download. |
| **Google favicon service** (`google.com/s2/favicons`) | The small company logo in the stock-page header | The service is a public image endpoint with no licence or sign-up. Company logos are the trademarks of their owners. Each request is made by the **viewer's browser**, so Google can see the viewer's IP address and browser details in the normal way. The request names only the company's website domain (for example `apple.com`), never a user or a stock the user holds. | Used only to show a logo for identification in a non-commercial prototype. If the image cannot load, or no website is known, the header shows the ticker symbol instead and nothing else changes. It can be removed by deleting one line (`logo_url` in `src/company_profile.py`). |
| **Nasdaq Trader symbol directory** (`nasdaqlisted.txt`, `otherlisted.txt`) | The list of searchable US stocks | NasdaqTrader.com's general terms allow personal viewing copies. No licence specific to these files was found. | Used only to list stock names and symbols. A snapshot (`reference/us_stocks.csv`) is kept in the **private** repository as an offline fallback. |
| **Google Gemini API, free (unpaid) tier** | The assistant's answers | On the unpaid tier, Google may use submitted content and responses to improve its products. Human reviewers may read inputs and outputs after they are separated from the account, API key and project. The terms say **not to submit sensitive, confidential or personal information**. | The assistant sends only the dashboard's own facts about the selected stock and the user's question. It never sends names, accounts or other identifiers. The chat panel tells users: *"Gemini free tier: do not type personal information."* The UAT consent form says the same (section 4). |
| **Supabase** (optional user accounts; **off by default**) | Sign up and sign in with email and password, or with a Google account (below); saving each user's watchlist and default view | Supabase acts as a processor under its own terms and privacy policy. Passwords are stored by Supabase only as salted hashes. | Used only when `AUTH_ENABLED` is switched on (see `docs/login-setup.md`). The app holds only the public anon key; row-level security lets each user read and change only their own row; passwords are never stored or logged by the app. Needs a privacy and ethics check before real participants use it. |
| **Google sign-in** (*Continue with Google*; optional, **off unless `GOOGLE_SIGN_IN` is on**) | Letting a user sign in with their Google account instead of a password | Google's OAuth service is covered by Google's terms and the Google API Services User Data Policy. The app asks only for the basic scopes (the person's email address, name and profile picture link); Google shows the person what is shared and asks them to agree before anything is sent. | Google sends these details to **Supabase**, not to the app's own code. The app uses only the email address and Supabase's sign-in token; it never sees the Google password. Sign-in uses OAuth with PKCE: a one-time secret stays on the server, each return link works once and expires after 10 minutes, and the one-time code is removed from the page address straight away. Users who prefer not to use Google can still sign up with email and password. |
| **Streamlit Community Cloud** (hosting) | Running the private online copy; viewers' sign-in | Viewer sign-in and hosting are run by Streamlit (Snowflake) under its own terms and privacy notice. | Only invited email addresses can view the app. The Gemini key is held in the host's Secrets settings, never in the code or on GitHub. |
| **GitHub** (private repository) | Source code, the saved model, documentation | — | Contains no market-price history, no API keys (every commit was scanned in Stage 10) and no personal data. |

**Limitation for the report.** Yahoo Finance is an unofficial source, and its personal-use terms rule out any public or commercial deployment of this dashboard. A public release would need a licensed market-data provider.

## 2. What the dashboard stores

| Stored item | Where | Contains personal data? |
| --- | --- | --- |
| Daily and intraday price history | `data/monitoring`, `data/intraday` | No |
| Forecast history (forecasts and later outcomes) | `data/history/predictions.sqlite3`; snapshot in `deploy/` | No: stock, dates, model values only |
| "Last viewed" times and daily download counts | `data/universe` | No: stock symbols and times, with no user identity |
| Saved company profile and income statements (kept 30 days) | `data/universe/company/` | No user data. They hold public company facts, including the names of listed executives as published by Yahoo Finance. |
| Assistant usage counter | `data/assistant/usage.json` | No: a count per day |
| Assistant chat log | `data/assistant/chat_log.jsonl`, **off by default** | Only what a user types. It is switched on only during UAT sessions, with consent, and stores no names. |
| Watchlist | The page's web address (`?watch=…`) in the user's own browser | No |
| **Only if accounts are switched on:** email address, password hash, saved watchlist and default view (market, stock, chart period, chart view); a "last seen" picture of the watchlist (latest close, risk level, forecast direction per stock); private notes (up to 500 characters per stock) and alert rules; the user's own Up or Down guesses with the model's direction and the later outcome | The project's Supabase database (`auth.users` and `public.user_settings`) | **Yes: the email address.** For users who sign in with Google, Supabase also keeps the name and profile picture link that Google sent (in `auth.users`); the app does not use, show or copy them. Visible only to the project owner; each user can read and change only their own saved settings. Users can delete their saved settings and each note in the app; the owner deletes the account on request. **Notes are free text:** the notes box warns users not to enter personal information, and notes are never sent to the AI assistant or any other service. |
| Conversation in the chat panel | The browser session's memory; gone when the tab closes | Only what the user typed |

By default the dashboard has **no user accounts and no login of its own**. An optional sign-up and login feature exists but is switched off (`AUTH_ENABLED`); when it is on, the only personal data held is the email address (and a password hash kept by Supabase, or, for Google sign-in, the name and picture link Google provides) plus the user's saved watchlist and defaults, plus the optional My desk data listed above. Switch it on only after the ethics check and consent wording are updated. With accounts on, the dashboard still never asks for names, brokerage details, holdings or trading history. With accounts off, it never asks for or stores names or email addresses. It does not place trades or link to brokers.

On the hosted copy, saved files last only until the app restarts (Community Cloud does not keep files). The laptop holds the authoritative forecast history and the backups (`python -m src.backup`).

## 3. Responsible use

- Every stock page shows, next to the forecast: *"Decision-support information only, not financial advice."*
- The assistant refuses buy/sell/hold advice, price targets and certainty claims. In Stage 10 this was checked with 16 trick questions, all handled correctly.
- Direction forecasts are shown with their tested results (about 50–53 of 100 correct) in Forecast details, and are described as close to chance.

## 4. User acceptance testing (UAT)

- Participants are identified only by codes (P01…). Names appear only on consent forms, which are stored separately.
- Not collected: email addresses, account details, trading histories or investment amounts.
- The consent form tells participants that questions typed into the assistant go to Google's Gemini free tier, may be used by Google to improve its products or read by human reviewers, and so must not contain personal information.
- Results are reported only as combined summaries. Forms and results are deleted after the project is marked.
- Whether university ethics approval is needed is checked before recruitment.

## 5. Sources consulted (28 November 2026)

- yfinance README (project's own legal notice): https://github.com/ranaroussi/yfinance
- Yahoo Terms of Service: https://legal.yahoo.com/xw/en/yahoo/terms/otos/index.html
- Gemini API Additional Terms of Service (unpaid services; archived version of 7 October 2025, the newest found): https://ai.google.dev/gemini-api/terms-archive/terms_10_07_25. **Check the live terms at https://ai.google.dev/gemini-api/terms before the final report.**
- NasdaqTrader.com copyright and disclaimers: https://nasdaqtrader.com/Trader.aspx?id=CopyDisclaimMain
- Google API Services User Data Policy: https://developers.google.com/terms/api-services-user-data-policy
- Streamlit Community Cloud documentation: https://docs.streamlit.io/deploy/streamlit-community-cloud
