# Connecting your own accounts

Every key is entered on the **Integrations** page of your own DevPulse deployment. It is
validated against the provider, stored encrypted on your server and never shown again. Only the
workspace owner can connect or disconnect an integration. Before connecting real accounts, follow
"Before exposing it publicly" in `docs/DEPLOY.md` (`DEVPULSE_SECRET_KEY`, `COOKIE_SECURE=true`, and
`ALLOW_REGISTRATION=false` once your account exists).

After connecting, run the dry-run check on the server. It prints every request the adapter
made (method, host, path, HTTP status), the column headers of downloaded report files and what
would be imported. It writes nothing and prints no secrets, so the output is safe to share
when something does not match:

```bash
docker compose exec devpulse python -m app.cli diagnose google_play_console
docker compose exec devpulse python -m app.cli diagnose admob --days 30
docker compose exec devpulse python -m app.cli diagnose app_store_connect --days 7
```

Without Docker: `cd backend && python -m app.cli diagnose <provider>`. Each block starts with the
workspace it belongs to; add `--workspace <id>` to check a single workspace.

## Google Play Console

1. Google Cloud Console → create (or choose) a project → **IAM & Admin → Service accounts**
   → create a service account → **Keys → Add key → JSON**. Download the file.
2. Play Console → **Users and permissions → Invite new users** → the service account's
   e-mail → account permissions **View app information and download bulk reports** and
   **View financial data, orders and cancellation survey responses**.
3. Play Console → **Download reports → Financial** → **Copy Cloud Storage URI**. It looks like
   `gs://pubsite_prod_rev_0123456789/`. Paste it (or just `pubsite_prod_rev_…`) as the bucket ID.
4. Paste the whole JSON file into **Service account JSON key**.

Notes:
- A newly invited service account can take **up to 24–48 hours** before the bucket allows it.
  Until then validation fails with 403 — wait and retry, the setup is not wrong.
- Earnings files appear monthly (early the following month). For the current month DevPulse
  uses sales reports with an estimated 15% fee until earnings arrive.
- No Google Cloud billing is needed: reading this bucket is free.

## AdMob

The AdMob website has **no "OAuth client" or API key page** — AdMob's reporting API only works
with Google sign-in, and the OAuth client that asks for it is made in Google Cloud Console.

**Easiest: Sign in with Google.** When the server has `GOOGLE_OAUTH_CLIENT_ID` and
`GOOGLE_OAUTH_CLIENT_SECRET` set, the AdMob dialog shows **Sign in with Google**: pick the Google
account of your AdMob account, allow read-only access, done. The publisher ID is found
automatically. The server operator sets this up once:

1. Google Cloud Console → enable **AdMob API** in a project.
2. **OAuth consent screen** → External → app name, support e-mail → scope
   `https://www.googleapis.com/auth/admob.readonly` → **Publish app** (in *Testing* only test users
   can sign in and refresh tokens expire after 7 days; `admob.readonly` is a sensitive scope, so a
   public service needs Google's verification).
3. **Credentials → Create credentials → OAuth client ID → Web application**, authorized redirect
   URI `<PUBLIC_URL>/api/integrations/admob/oauth/callback` (for development also
   `http://localhost:5173/api/integrations/admob/oauth/callback`).
4. Put the client ID and secret into `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET`.

**Without it: your own OAuth client.**

1. Google Cloud Console (any project) → **APIs & Services → Library** → enable **AdMob API**.
2. **APIs & Services → OAuth consent screen** → External → add your Google account as a test
   user → add the scope `https://www.googleapis.com/auth/admob.readonly`.
3. **Credentials → Create credentials → OAuth client ID → Web application**, authorized
   redirect URI `https://developers.google.com/oauthplayground`. Note the client ID and secret.
4. Open <https://developers.google.com/oauthplayground> → gear icon → **Use your own OAuth
   credentials** → enter the client ID/secret → in "Input your own scopes" enter
   `https://www.googleapis.com/auth/admob.readonly` → **Authorize APIs** with the Google account
   that owns the AdMob account → **Exchange authorization code for tokens** → copy the
   **refresh token**.
5. Optional: AdMob → **Settings → Account information** → **Publisher ID** (`pub-…`). Left
   empty, it is read from the account the refresh token belongs to.

Notes:
- While the consent screen is in **Testing** status, Google expires refresh tokens after
  **7 days**; DevPulse then shows the integration as *Error* and e-mails you. Either publish the
  consent screen ("In production"; an unverified app only shows a warning to you) or create a new
  refresh token and reconnect.
- Earnings are estimates in your AdMob reporting currency.

## App Store Connect

1. App Store Connect → **Users and Access → Integrations → App Store Connect API → Team Keys**
   → generate a key. **Admin** gives everything: sales, subscriptions, and App Store listing
   analytics (impressions, product page views, redownloads). **Finance** or **Sales** is enough
   for sales and subscriptions only; the listing analytics then stay empty.
2. Note the **Issuer ID** (above the list) and the **Key ID**; download the `.p8` file — it can
   be downloaded only once.
3. **Payments and Financial Reports** → the **vendor number** is shown at the top left.
4. Paste the whole `.p8` file, including the `BEGIN`/`END` lines.

Notes:
- Daily reports are published the next day (Pacific time); the last day may be missing.
- The first sync downloads one report per day for 90 days and takes a few minutes.
- Listing analytics: with an Admin key DevPulse asks Apple once per app for ongoing analytics
  reports. Apple produces the first ones **1–2 days later** and keeps each daily report for 35
  days, so impressions and page views start from about a month back and appear after the next
  daily sync. `diagnose app_store_connect` prints a note when the key's role does not allow this.
- "Commissions & taxes" is customer price minus proceeds: Apple's commission plus the VAT or
  sales tax Apple collects in the customer's country.

## RevenueCat

1. RevenueCat → your project → **Project settings → API keys → + New secret API key**.
2. Choose version **V2** and give read-only access to **Charts & metrics** (overview) and
   **Project configuration** (projects). v1 keys and the public SDK keys (`appl_…`, `goog_…`) do
   not work with API v2.
3. Paste the key (`sk_…`). The **project ID** is optional: with the projects permission DevPulse
   finds it; otherwise paste `proj…` or the project's dashboard address.

Notes:
- RevenueCat's API gives *current* values (active subscriptions, MRR). History starts on the day
  you connect and grows with each daily sync.
- A 403 means the key lacks one of the permissions above; DevPulse names the missing one.

## Store reviews

Reviews come with the keys above, once those are allowed to read them:

- **App Store Connect:** the key needs the **App Manager**, **Customer Support** or **Admin** role.
- **Google Play:** enable the **Google Play Android Developer API** in the service account's Google Cloud
  project and give the account the **Reply to reviews** permission in Play Console. Google returns only
  reviews of the last week, so DevPulse's list grows from the day you connect.

Without them the sync still succeeds; only the reviews stay empty.

## Paddle and Lemon Squeezy

- **Paddle (Billing):** Developer tools → Authentication → New API key, with *read* access to transactions,
  adjustments, subscriptions and products.
- **Lemon Squeezy:** Settings → API → create a key in live mode. The store ID (Settings → Stores) is
  optional. Lemon Squeezy does not report its fee, so it is estimated at 5% + 50¢ per sale.

## Apple Ads

1. [ads.apple.com](https://ads.apple.com) → **Account settings → User management** → invite a user with the
   **API Account Read Only** role and sign in as that user.
2. Create a key pair:

   ```bash
   openssl ecparam -genkey -name prime256v1 -noout -out private-key.pem
   openssl ec -in private-key.pem -pubout -out public-key.pem
   ```

3. **Account settings → API** → paste `public-key.pem` → save. Copy the **client ID**, **team ID** and **key ID**.
4. In DevPulse paste those, the campaign group's **org ID** and the whole `private-key.pem`.

## Google Ads

**Sign in with Google** appears when the server has `GOOGLE_OAUTH_CLIENT_ID` / `GOOGLE_OAUTH_CLIENT_SECRET`
and `GOOGLE_ADS_DEVELOPER_TOKEN`. The operator sets this up once:

1. A Google Ads **manager account** → **Admin → API Center** → developer token → apply for **Basic access**
   (a new token can only read test accounts).
2. In the Google Cloud project used for AdMob, enable the **Google Ads API**, add the scope
   `https://www.googleapis.com/auth/adwords` to the consent screen, and the redirect URI
   `<PUBLIC_URL>/api/integrations/google_ads/oauth/callback` to the OAuth client.

Otherwise each user enters a developer token, an OAuth client and a refresh token made in the
[OAuth 2.0 Playground](https://developers.google.com/oauthplayground) with the `adwords` scope.

## Meta Ads

1. [developers.facebook.com](https://developers.facebook.com) → create a **Business** app → add **Marketing API**.
2. Business settings → **System users** → add one and assign it the ad account.
3. **Generate token** → the app → permission `ads_read` → expiry *Never*.
4. Paste the token and the ad account ID (the number after `act=` in Ads Manager).

## AppLovin MAX and Unity LevelPlay

- **AppLovin MAX:** Account → General → Keys → **Report Key**.
- **LevelPlay:** My account → API credentials → **Secret key** and **Refresh token**.

## Other ad channels

**Ad spend → Add spend** for one amount over some days, or **Import CSV** for an export of TikTok, Reddit or
any other ad manager. Only a date and a spend column are required; `campaign`, `app`, `currency`,
`impressions`, `clicks` and `installs` are read when present.

## Telegram, Slack and Discord

**Settings → Notifications → Add channel** (workspace owner). Telegram: open the bot and press Start. Slack:
an *Incoming Webhook* address (`https://hooks.slack.com/…`). Discord: channel settings → Integrations →
Webhooks. Addresses are stored encrypted. **Send now** sends yesterday's report at once.

## Tracked links (where users come from)

**Sources → Tracked links → New link** gives a short link (`<your address>/go/abc1234`) to paste
anywhere as text: Instagram bio, TikTok, a Telegram post, an ad. On a click DevPulse counts it and
sends the visitor to the store of their phone:

- **Google Play** gets an install referrer `utm_source=<source>&utm_campaign=<campaign>`. Read it
  on first launch with the [Play Install Referrer library](https://developer.android.com/google/play/installreferrer/library)
  and send both as `source` / `campaign` in `identify` — this is exact.
- **App Store** gets the campaign token `ct=<link code>`, which App Store Connect also shows under
  *Sources → Campaigns*. iOS does not hand it to the app, so DevPulse credits the first *new* user
  that identifies from the same network within 48 hours of a click (an estimate; the IP address is
  never stored, only a keyed hash of it).
- A `source` the app reports itself always wins.
