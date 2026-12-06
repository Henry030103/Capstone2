# Login and user accounts: setup guide

Optional feature, **off by default**. With it off, the dashboard behaves exactly as before: no login box and nothing stored about visitors. Turn it on only after the privacy and ethics checks in section 5.

## 1. What it gives users

| | Guest (not signed in) | Signed in |
| --- | --- | --- |
| Prices, chart, period tiles, key facts, gauges, company info, key stats | yes | yes |
| Forecasts, risk outlook, explanations, technical indicators, history | yes | yes |
| **Financial charts** (performance, revenue to profit) | no | yes |
| **Signal history** tab | no | yes |
| **Watchlist** | kept in the page address only | **saved to the account**, restored on any device |
| **Default view** (market, stock, chart period, chart view) | no | saved, applied at sign in |
| **AI assistant questions per visit** | 5 | 20 |
| **My desk** page | locked | alerts, what changed, your scorecard, watchlist at a glance |
| **You vs the model**: your own Up or Down call for the next trading day | a teaser only | one call per stock and day, scored after the close |
| **My notes and alerts** on each stock | no | private note, "alert me when risk is High", "alert me when a one-day move is larger than X%" |

How the My desk features work:
- **Since your last visit:** press *Mark all as seen* on My desk to save a picture of your watchlist (latest close, risk level, forecast direction). Next time it lists what changed. Alerts and the changes list appear when you open My desk; nothing is emailed, because the app only runs while someone has it open.
- **You vs the model:** your call is saved with the model's direction at that moment. When the target day's close is in the saved data, My desk scores it (a higher adjusted close than the previous session counts as Up; unchanged days are not scored). It is for learning, not advice.
- **Notes and alert rules:** stored per stock in your account; the note is limited to 500 characters and the box warns users not to enter personal information.

Sign-in itself is handled by Supabase Auth: email and password, and optionally **Continue with Google** (section 7). The app never sees or stores a password beyond sending it to Supabase over HTTPS.

## 2. One-time Supabase setup (you do this; about 10 minutes)

1. Go to https://supabase.com and create a free account and a new project (choose a region near you, for example Singapore). Write the database password somewhere safe. The app never needs it.
2. In the project: **SQL Editor -> New query**, paste the whole of `docs/supabase-setup.sql`, and **Run**. It creates three tables (`user_settings`, `user_stock_notes`, `user_guesses`), all with row-level security (each user can only reach their own rows). The file is safe to run again.
3. **Authentication -> Providers -> Email**: keep *Confirm email* **on**. Under **Authentication -> Sign In / Providers** set the minimum password length to **8**.
4. **Authentication -> URL Configuration**: set *Site URL* to `https://capstone2-stockmarketdesk.streamlit.app` (so confirmation and reset links come back to the app). Add `http://localhost:8501` under *Redirect URLs* for local testing.
5. **Project Settings -> API**: copy the **Project URL** and the **anon public** key. (Never use the `service_role` key anywhere in this project.)

**Email limits.** Supabase's built-in email sender is meant for testing and allows only a few confirmation emails per hour. For about eight UAT participants either use your own SMTP service (Authentication -> SMTP Settings), spread sign-ups out, or create the participants' accounts yourself in the dashboard (Authentication -> Users -> Add user, tick *Auto Confirm User*). Check Supabase's current limits before relying on this.

## 3. Switch it on

Add these three lines to **`.streamlit/secrets.toml`** (this file is ignored by Git, so it stays on your laptop):

```toml
AUTH_ENABLED = "true"
SUPABASE_URL = "https://YOUR-PROJECT-ID.supabase.co"
SUPABASE_ANON_KEY = "your-anon-public-key"
```

For the online copy, paste the same three lines into **Streamlit Community Cloud -> your app -> Settings -> Secrets**, then reboot the app.

Do not paste these values into chat, commits or documents. To switch accounts off again, set `AUTH_ENABLED = "false"` (or delete the line). Nothing else changes.

## 4. Check it works

1. Open the app. The top bar shows **Log in** and **Get started** at the top right.
2. *Create account* with your own email, tick the privacy box, then confirm the email you receive.
3. *Sign in*. You should see "Signed in as ...", the **Financials** section and the **Signal history** tab unlocked.
4. Add or remove a stock in the watchlist, sign out, sign in again (or use another browser): the watchlist comes back.
5. In Supabase **Table Editor -> user_settings** you should see one row for your user.
6. Open **My desk** in the sidebar's *View* control. On a stock page make an Up or Down call, then save a note and an alert rule under *My notes and alerts*. Check that `user_guesses` and `user_stock_notes` each show a row for you only, and that a second account sees none of them.

Things to know:
- Refreshing the browser tab signs the user out (the sign-in token lives only in the tab's memory, never in the address or a cookie). Signing in again restores the saved watchlist and defaults.
- A user can remove their saved settings from the sidebar (*Delete my saved settings*). Deleting the sign-in account itself is done by you in Supabase (**Authentication -> Users**).

## 5. Before real people use it

- **Privacy and ethics.** Accounts store email addresses, which the project did not hold before. Ask your supervisor whether this needs an update to your ethics approval, and update the UAT consent form if participants will create accounts. The statement in `docs/data-use-and-privacy.md` already describes what is stored.
- **Supabase terms and data location.** The free plan keeps data in the region you chose. Mention Supabase as a processor in the report.
- **Keep it private.** The online app stays invite-only because of the Yahoo terms. Login does not replace that.

## 6. Technical notes

- Code: `src/accounts.py` (Supabase client), `src/dashboard_account.py` (forms, Google button and member-only helpers).
- Tests: `tests/test_accounts.py` and `tests/test_dashboard_account.py` use an in-memory fake of Supabase (`tests/fake_supabase.py`); they never touch the network or create real accounts. Row-level security is also checked there, but only the real database proves the SQL: always do the check in section 4.
- Only the public *anon* key is used. All data access happens with the signed-in user's own token, so row-level security is what protects each user's row.

## 7. Optional: Continue with Google

Adds a **Continue with Google** button (and **Sign up with Google**) above the email form, so people can sign in with their Gmail account without making a password. It stays hidden until you finish these steps and set `GOOGLE_SIGN_IN = "true"`, so it never shows a button that does not work yet.

**A. Google Cloud (about 10 minutes)**

1. Go to https://console.cloud.google.com and create a project (for example *StockInsight*).
2. **Google Auth Platform -> Overview -> Get started**: app name *StockInsight*, your support email, audience **External**, your contact email, agree and create. Add your own Gmail under **Audience -> Test users** for a first try.
   - **Keep it in Testing.** Add every person who will use Google sign-in under **Audience -> Test users** (up to 100). This matches the invite-only app: whoever you invite on Streamlit, add the same Gmail here. People not on the list can still sign up with email and password. Publishing (*In production*) is only needed for a public app, and Google then requires a public privacy-policy page (and may ask you to prove you own the linked web address); it is free, but not worth it while the app is private. Leave the logo empty: adding one triggers a Google review.
3. **Google Auth Platform -> Clients -> Create client**: type **Web application**.
   - *Authorized JavaScript origins*: `https://capstone2-stockmarketdesk.streamlit.app` and `http://localhost:8501`
   - *Authorized redirect URIs*: the Supabase callback, `https://YOUR-PROJECT-ID.supabase.co/auth/v1/callback` (Supabase shows this exact address on its Google provider page).
4. Copy the **Client ID** and **Client secret**. Do not paste them into chat, commits or documents.

**B. Supabase (about 2 minutes)**

1. **Authentication -> Sign In / Providers -> Google**: switch it on and paste the Client ID and Client secret. Save.
2. **Authentication -> URL Configuration -> Redirect URLs**: add `https://capstone2-stockmarketdesk.streamlit.app/**` and `http://localhost:8501/**` (the `/**` lets the app add its one-time ticket to the return address).

**C. Switch the button on**

Add one line to `.streamlit/secrets.toml` and to the online app's **Settings -> Secrets**, then reboot:

```toml
GOOGLE_SIGN_IN = "true"
```

Optional: if Google ever returns people to the wrong address, also add `APP_URL = "https://capstone2-stockmarketdesk.streamlit.app"` (online) so the app does not have to work out its own address.

**D. Check it works**

Open **Log in**, press **Continue with Google**, choose your account. You come back to the dashboard with "Signed in as ...". In Supabase **Authentication -> Users** the user shows *Google* as the provider. Signing in with Google and with email/password under the same address gives the same account (Supabase links them when the email is confirmed).

**How it is kept safe (PKCE).** When the button is drawn, the server makes a one-time secret and sends Supabase only its SHA-256 fingerprint. The secret stays in the server's memory under a random ticket that rides along in the return address. When Google sends the visitor back with a one-time code, the server swaps code + secret for a normal sign-in. Each ticket works once and expires after 10 minutes, and the code is removed from the address straight away, so a copied or old link cannot be reused. The app never sees the Google password. Tests: `tests/test_google_sign_in.py`.
