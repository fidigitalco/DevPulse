# DevPulse

A unified revenue and analytics dashboard for indie developers and small studios. It brings
revenue, subscriptions, ad revenue, ad spend, store reviews and app analytics from twelve platforms
into one place, and shows what is left of the income after advertising.

> New workspaces start with clearly labelled demo data. Live connections use read-only keys, stored
> encrypted. The adapters are tested against mocked API responses, so check the first sync of a real account.

## Stack

| Layer    | Technology |
|----------|------------|
| Frontend | React 19, TypeScript, Vite 6, Tailwind CSS 3, Recharts 2, Lucide React, React Router 7 |
| Backend  | Python 3.11+, FastAPI, Pydantic 2, SQLAlchemy 2 |
| Database | SQLite for local development (default), PostgreSQL for production |

The frontend calls the FastAPI backend over REST (`/api/*`). All business logic (metric
calculations, de-duplication, insights) lives in the backend; the frontend only presents data.

## Quick start (one click)

Requirements: [Python 3.11+](https://www.python.org/downloads/) and [Node.js 20+ (LTS)](https://nodejs.org/).

- **Windows:** double-click `start.bat`
- **macOS / Linux:** run `./start.sh`

The first run installs everything (a few minutes). After that the app opens in your
browser at http://localhost:5173. Create an account on the sign-up page: every new account
gets its own workspace with sample data for four demo apps. On Windows a second
window titled "DevPulse API" runs the backend. Keep both windows open while you use the app.

## Deploy with Docker

`docker compose up -d --build` runs the web app and API in one container on port 8000.
See [docs/DEPLOY.md](docs/DEPLOY.md) for Coolify / Dokploy and environment variables.

## Getting started (manual)

Requirements: Python 3.11+ and Node.js 20+.

### 1. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env
uvicorn app.main:app --reload --port 8000
```

On startup the database is migrated to the latest schema with Alembic (a database created
by an older version is upgraded in place, keeping its data). Each account's demo data is
regenerated on its first request of the day, so the demo window always ends today.
API docs: http://localhost:8000/docs (set `DOCS_ENABLED=false` in production)

### 2. Frontend

```bash
cd frontend
npm install
cp .env.example .env
npm run dev
```

Open http://localhost:5173. The Vite dev server proxies `/api` to the backend on port 8000.

### Using PostgreSQL

Set `DATABASE_URL` in `backend/.env`, for example
`postgresql+psycopg://devpulse:devpulse@localhost:5432/devpulse`. The driver (`psycopg`) is
already in `requirements.txt`. Migrations run on startup, or by hand with
`alembic upgrade head` from `backend/`. After changing `app/models.py`, create a migration with
`alembic revision --autogenerate -m "describe the change"` and review it before committing.
To run the backend tests against PostgreSQL, point `TEST_DATABASE_URL` at an empty, throwaway
database (its `public` schema is dropped): `TEST_DATABASE_URL=postgresql+psycopg://… pytest`.
`python -m app.cli copy-db --from <old DATABASE_URL>` copies an existing installation into the
database named by `DATABASE_URL`; Docker setup is in `docs/DEPLOY.md`.

## Authentication and workspaces

- **Accounts:** `POST /api/auth/register`, `/login`, `/logout` and `GET /api/auth/me`. Passwords
  are hashed with scrypt from the Python standard library and must be 10–128 characters long.
- **Sessions:** a random token in an `HttpOnly`, `SameSite=Lax` cookie (`devpulse_session`). The
  database stores only its SHA-256 hash. Sessions expire after 30 days, or after 7 days without
  use, and sign-out revokes them. API clients may send the same token as `Authorization: Bearer`.
  Set `COOKIE_SECURE=true` when serving over HTTPS.
- **Workspaces:** access is granted only by membership (`workspace_members`, role `owner` or
  `member`). Requests act on the user's first workspace, or on the one named by an
  `X-Workspace-Id` header. Resources from another workspace answer 404, and a workspace the user
  is not a member of answers 403. Resetting or removing demo data is owner-only.
- **Protection:** every `/api/*` route except `/api/health`, `/api/auth/register` and
  `/api/auth/login` requires a session. `tests/test_protection.py` checks this for every
  route, including routes added later.
- **CSRF:** besides `SameSite=Lax`, a state-changing request authenticated by the cookie must come
  from an origin listed in `CORS_ORIGINS` (or from the API's own origin).
- **Sign-in throttling:** 10 failed attempts per email and IP within 15 minutes are refused with
  429. The counter is kept in memory, so it applies per API process.
- **Upgrading an older install:** the pre-authentication "Demo Studio" workspace is kept in the
  database, but its user has no password and cannot sign in. New accounts start with their own
  demo workspace.

## Quality checks

```bash
# backend
cd backend && source .venv/bin/activate
ruff check . && ruff format --check .
pytest

# frontend
cd frontend
npm run typecheck
npm run lint
npm run build
```

## Features

- **Dashboard:** six KPIs (total revenue, net revenue, active subscriptions, new customers,
  MRR, revenue growth), each compared with the previous period and shown with a sparkline.
  Also: a revenue chart (total or by source, daily/weekly/monthly), a source breakdown, a
  gross-to-net breakdown, platform comparison, top applications and an insights preview.
- **Global filters:** Today, Last 7 days, Last 30 days, This month, Last month, or a custom
  range, plus a filter by application. Every chart can switch to a data table.
- **Revenue:** gross, net, refunds, commissions, ad earnings and growth. Revenue history,
  sources and deductions charts. Breakdowns by application, source and type, plus a written
  methodology.
- **Subscriptions:** active subscriptions, new subscriptions, cancellations, churn, MRR, ARR,
  ARPU, trend charts, and breakdowns by store and by app.
- **Advertising:** impressions, clicks, CTR, eCPM, estimated earnings, and performance by app.
- **Ad spend (Pro):** spend from Apple Ads, Google Ads, Meta Ads, manual entries or a CSV file next to real
  store income: after ad spend, blended ROAS, cost per install, by channel, app and campaign.
- **Store reviews (Pro):** App Store and Google Play reviews with rating filters and replies.
- **Telegram, Slack and Discord (Pro):** a daily report at the hour you choose, and alerts.
- **Insights:** deterministic, rule-based observations, or (optionally) insights written by
  Claude from aggregated metrics in the user's language, with the rules engine as fallback.
- **Applications:** add, edit and delete apps. Each app has a name, icon, color, platforms,
  category, bundle ID, connection status, revenue and subscriptions, and its own analytics page.
- **Integrations:** live connections to App Store Connect, Google Play Console, RevenueCat, Stripe,
  Paddle, Lemon Squeezy, AdMob, AppLovin MAX, Unity LevelPlay, Apple Ads, Google Ads and Meta Ads with read-only credentials, or demo mode. Credentials are verified with
  the provider, stored encrypted (Fernet) and never returned by the API. A daily background
  sync imports revenue, fees, refunds, subscriptions, ad earnings and downloads; transactions
  reported twice are counted once. Provider apps are linked to DevPulse applications (by
  bundle ID or name) and can be re-linked. Failed syncs mark the integration and notify you.
- **Currencies:** reports convert to the workspace currency with daily ECB reference rates
  (AZN via the official 1.70/USD peg); amounts are stored in their original currency.
- **E-mail:** integration errors, revenue alerts and a Monday digest over any SMTP server,
  in English, Azerbaijani, Turkish or Russian (following the interface language).
- **Audience and quality modules (Pro):** fed by a small SDK ([docs/SDK.md](docs/SDK.md),
  [sdk/js](sdk/js/devpulse.ts)) or plain HTTPS from any platform, with a per-app write-only
  ingest key.
  - **Users:** totals, daily active users and sign-ups, platform, country, sign-in method and
    app-version breakdowns, search and filters, a profile per user (activity, crashes,
    feedback), and erasing personal data.
  - **Premium users:** store subscribers, trials and granted access, conversion, and access
    ending in the next 7 days.
  - **Sources:** new users per acquisition channel and campaign, with retention, sessions and
    conversion to premium. Also lists the top events.
  - **Feedback:** bug reports, ideas and ratings sent from the app, with a status workflow.
  - **Crashes:** grouped by cause, with stack traces, versions and affected users. Groups can
    be resolved, and a new occurrence reopens them.
  - **Logs:** level filter, search, and clearing.
  - **Notifications:** push campaigns through Firebase Cloud Messaging to everyone, premium,
    free or inactive users, with delivery counts.
  - **Account deletions:** counted with the reason the user gave.
- **Plans:** Free shows the dashboard of two applications for the last 30 days (enforced by the API). Pro ($9 a
  month or $79 a year) opens every application, all history, the revenue, subscription, advertising and insight pages, and the modules above. Billing is optional, through Stripe Checkout and webhooks. On your own server, use
  `python -m app.cli plan pro --workspace <id>` or `DEFAULT_PLAN=pro`. SDK data is collected on
  every plan.
- **Operator panel (/admin):** set `SUPERADMIN_EMAILS` to your own email. You then see every
  customer workspace, its plan, apps, live integrations and SDK users, signups per day, and can
  give Pro until a date, set Free, or disable an account.
- **Settings:** profile, workspace, reporting currency, dark, light or system theme,
  notification preferences, and account settings (reset or remove demo data).
- In-app notification center, plus loading, empty and error states on every page.
  Responsive from 360 px up, with keyboard-accessible dialogs and menus.

## Landing page and onboarding

- **Landing page:** visitors who are not signed in see a public page at `/` (features, how it works,
  privacy, Free vs Pro, FAQ, language picker); signed-in users get the dashboard there. It is also at
  `/welcome` for everyone. Text: `frontend/src/landing/` (English, Azerbaijani, Turkish and Russian; other
  languages show English).
- **Setup checklist:** a card at the top of the dashboard ticks each step from the workspace's real
  state: an own (non-demo) app exists, a live integration is `connected`, the SDK has sent data for one
  of your apps, and e-mail alerts are on (this step appears only when SMTP is configured). It hides
  itself when everything is done, or when the user closes it (per workspace, in `localStorage`).
- **First real data:** the first time a live integration has synced, a dialog says which providers
  synced and how many records came in, and offers the workspace owner to remove the demo data still
  mixed in. Shown once per workspace.

## Help, tour and FAQ

- **Guided tour:** opens once per user after the first sign-in and walks through the sidebar sections,
  the filters and the help button. It can be restarted from **Help → Start the tour**. On a phone the
  sidebar steps point at the menu button.
- **"?" on every page:** the page header has a help button that explains the current page: what it
  shows, where its data comes from, which key or code it needs, where to get it and where to add it.
- **Help page (`/help`):** getting-started steps, every page's data sources, each provider key with
  step-by-step instructions, the SDK snippet, server environment variables and a searchable FAQ.
- **Video:** set `VITE_HELP_VIDEO_URL` in `frontend/.env` to a YouTube, Vimeo or Loom link before
  building; it is embedded at the top of the Help page (YouTube through `youtube-nocookie.com`).
  Without it the page offers the tour instead.
- Text lives in `frontend/src/help/` (`en.ts`, `az.ts`). Other languages show the English guide;
  add `<code>.ts` there and register it in `help/index.ts` to translate it.

## Languages

The UI ships in 20 languages: English, Azərbaycan, Türkçe, Русский, Українська, Қазақ, Oʻzbek, Español, Português,
Français, Deutsch, Italiano, Polski, العربية (RTL), فارسی (RTL), हिन्दी, 中文, 日本語, 한국어 and Bahasa Indonesia.

- On the first visit the language is detected from the browser (`navigator.languages`) and then remembered
  (`localStorage['devpulse.lang']`). Users can change it under **Settings → Preferences → Language**.
- Numbers, currencies and dates follow the selected language; Arabic and Persian switch the layout to right-to-left.
- `frontend/src/i18n/locales/en.ts` is the source of truth. Other locales are loaded lazily, and any missing key
  falls back to English. Run `node scripts/check-locales.mjs` (in `frontend/`) to find missing keys or broken
  `{placeholders}`.
- The API keeps English text but also returns translation keys and raw values (`Insight.i18n`,
  `Notification.template` / `params`), so generated insights and notifications are translated in the browser.

## iOS app

`frontend/ios` is a Capacitor shell that opens the hosted DevPulse (`server.url` in
`frontend/capacitor.config.ts`; set `DEVPULSE_APP_URL` to use another server). The icon and launch
screen are drawn by `frontend/resources/icon.swift` (`swift icon.swift icon.png`,
`swift icon.swift splash.png splash`).

```bash
cd frontend
npm run ios:sync   # after changing the config or the icon
npm run ios:open   # Xcode: pick your iPhone and Run (team 487J3W7W6Q)
```

The notification sound plays while the app is open. Background alerts on the phone come from the
Telegram channel (Settings → Notifications); native push needs an APNs key and is not wired yet.

## Project layout

```
backend/
  app/
    api/            REST routers (auth, analytics, applications, integrations, settings)
    auth/           Password hashing, session tokens, sign-in rate limiting
    integrations/   Adapter contract + live adapters (one module per platform)
    services/       analytics.py (metrics), ingestion.py (dedup), sync.py (live sync), notify.py (e-mail),
                    workspaces.py (new-account workspace, daily demo refresh)
    security.py     Credential encryption   scheduler.py  Background jobs   cli.py  Cron commands
    repositories/   Read-side queries scoped by workspace, period, app and active providers
    insights/       InsightProvider protocol, rules engine, optional Claude provider
    demo/           Demo app profiles, deterministic generator, seeding
    models.py       SQLAlchemy schema      schemas.py  Pydantic API models
    migrate.py      Runs Alembic on startup csrf.py     CSRF origin check
    periods.py      Date range resolution  currency.py Currencies, ECB rates, conversion
  migrations/       Alembic migrations (0001 baseline, 0002 authentication, 0003 live integrations)
  tests/            pytest suite (auth, route protection, workspace isolation, migrations,
                    live adapters against mocked APIs, periods, dedup, metric identities, API)
frontend/
  src/
    components/     ui/ (primitives), charts/, layout/, feature components
    context/        Auth (session), workspace (settings, apps, integrations), filters, toasts
    hooks/          useApi, useAnalytics
    lib/            API client, types, formatting, periods
    pages/          One file per route
docs/
  ARCHITECTURE.md   Architecture, data model, integration roadmap, risks
  ANALYTICS.md      Metric definitions and calculation assumptions
```

## Live integrations

| Provider | What is imported | Credentials (read-only) |
| --- | --- | --- |
| App Store Connect | Daily sales (gross, proceeds → fee, refunds), downloads, subscription report (active, MRR); with an Admin key also listing analytics (impressions, product page views, redownloads) | Team API key (Admin, or Sales/Finance without listing analytics): issuer ID, key ID, .p8, vendor number |
| Google Play Console | Monthly earnings (final fees), sales reports as provisional data until earnings arrive, installs | Service account JSON with "View financial data" + reports bucket ID |
| AdMob | Impressions, clicks, estimated earnings per app and day | OAuth client ID/secret + refresh token (admob.readonly) |
| RevenueCat | Current active subscriptions and MRR (history builds up daily) | v2 secret key + project ID |
| Stripe | Charges, refunds, fees; subscription counts and MRR | Restricted key (`rk_…`) |
| Paddle | Transactions, fees, refunds, subscriptions | API key with read access |
| Lemon Squeezy | Orders, refunds, subscriptions (fee estimated) | API key |
| AppLovin MAX | Earnings and impressions per network | Report key |
| Unity LevelPlay | Earnings and impressions per network | Secret key + refresh token |
| Apple Ads | Spend, taps, installs per campaign and day | API client with a private key |
| Google Ads | Cost, clicks, conversions per campaign and day | Google sign-in, or OAuth client + refresh token; developer token |
| Meta Ads | Spend, clicks, installs per campaign and day | System user token (`ads_read`) |

The first sync backfills `INITIAL_BACKFILL_DAYS` (90); later syncs re-read the last three days.
`python -m app.cli sync --all` syncs from the command line. The adapters are tested against
mocked API responses (`backend/tests/test_live.py`, `test_growth.py`); check the first sync result after
connecting a real account. Step-by-step key setup for each provider is in
[docs/CONNECT.md](docs/CONNECT.md); `python -m app.cli diagnose <provider>` is a dry run that
prints the requests, HTTP statuses and report columns (no secrets, nothing written).

## Known limitations

- **No team management UI yet.** Memberships and roles exist in the API and database, but there
  are no invitations yet.
- **Live adapters are verified with mocked APIs only** in this repository; provider report
  formats change occasionally.
- RevenueCat's public API exposes current values only, so its history starts when you connect.
  Google Play's reports contain no subscriber counts; use RevenueCat for those.
- **Demo revenue granularity.** Demo revenue is stored as daily settlement batches per app,
  store and type, not as individual customer transactions.
- Workspace timezone and week-start settings are stored. Charts use calendar days and ISO
  (Monday) weeks.
