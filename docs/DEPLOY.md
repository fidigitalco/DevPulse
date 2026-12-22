# Deploying DevPulse

The repository root contains a `Dockerfile` that builds the React app and serves it from the FastAPI backend, so the
whole product runs as **one container on port 8000** (web app at `/`, API at `/api`, health check at `/api/health`).

## Any Docker host

```bash
docker compose up -d --build
```

Open `http://<server>:8000`. Data (SQLite) is stored in the `devpulse-data` volume and survives restarts and redeploys.

## A plain server with HTTPS (no Coolify)

On any Linux VPS with Docker (`curl -fsSL https://get.docker.com | sh`) and ports 80 and 443 open:

```bash
git clone https://github.com/fidigitalco/Indie-developer-analityc- devpulse
cd devpulse
./deploy/setup.sh
```

The script asks for a domain and an e-mail, writes `.env` (with a generated `DEVPULSE_SECRET_KEY`,
`COOKIE_SECURE=true`, `DOCS_ENABLED=false`), checks DNS and starts DevPulse behind
[Caddy](https://caddyserver.com), which obtains and renews the Let's Encrypt certificate itself
(`docker-compose.https.yml`, `deploy/Caddyfile`). Port 8000 is then no longer published.

- **No domain?** Press Enter at the domain prompt. The site gets a free address such as
  `https://203-0-113-7.sslip.io`, which resolves to the server's IP, with a real certificate. You can
  switch to your own domain later: change `DOMAIN` in `.env` and run the compose command again.
- **With a domain:** create an A record pointing at the server's IP before running the script.
- Updates: `git pull && docker compose -f docker-compose.yml -f docker-compose.https.yml up -d --build`.
- Back up `.env`: it holds the key that decrypts the stored provider credentials.

## PostgreSQL

SQLite on the data volume is fine for one person. For more users, or to use your host's managed
database backups, run on PostgreSQL. The overlay file adds a `postgres` service and points the app at it:

```bash
echo "POSTGRES_PASSWORD=$(openssl rand -hex 24)" >> .env
docker compose -f docker-compose.yml -f docker-compose.postgres.yml up -d --build
```

Migrations run at startup on either database. To bring an existing SQLite installation across
(the target must not have any accounts yet, so do this before signing up on the new database):

```bash
docker compose -f docker-compose.yml -f docker-compose.postgres.yml run --rm devpulse \
  python -m app.cli copy-db --from sqlite:////data/devpulse.db
```

The command migrates both databases to the same version, copies every table and prints the row
counts. Keep the `devpulse-data` volume afterwards: it still holds `secret.key`, which decrypts the
stored credentials (unless you set `DEVPULSE_SECRET_KEY`).

## Coolify / Dokploy

1. Create a new application from the GitHub repository `fidigitalco/Indie-developer-analityc-`
   and select the branch you want to deploy.
2. Build pack: **Dockerfile** (path `Dockerfile`, context `/`). Alternatively choose **Docker Compose** and use
   `docker-compose.yml`.
3. Port: **8000**. Give it its own domain or subdomain (for example `devpulse.example.com`), never the domain of
   another site on the same server; the platform's proxy adds HTTPS.
4. Add a persistent volume mounted at **`/data`** (Compose already declares one).
5. Health check path: `/api/health`. Deploy.

## Environment variables

| Variable | Default in image | Notes |
| --- | --- | --- |
| `DATABASE_URL` | `sqlite:////data/devpulse.db` | Use `postgresql+psycopg://user:pass@host:5432/db` for PostgreSQL (driver included). See "PostgreSQL" below. |
| `SEED_DEMO_DATA` | `true` | Fills a new workspace with clearly labelled demo data. Set `false` for an empty workspace. |
| `STATIC_DIR` | `/app/static` | Folder with the built frontend. Leave empty to run the API only. |
| `CORS_ORIGINS` | empty | Only needed if the frontend is hosted on a different origin. |
| `DEVPULSE_SECRET_KEY` | empty | Fernet key for stored credentials. Set it (and back it up); otherwise a key is generated in `SECRET_KEY_FILE`. |
| `SECRET_KEY_FILE` | `/data/secret.key` | Used only when `DEVPULSE_SECRET_KEY` is empty. Lives on the data volume. |
| `SCHEDULER_ENABLED` | `true` | Daily sync, exchange rates, alerts and digest inside the container. Keep a single replica/worker. |
| `SYNC_INTERVAL_HOURS` | `24` | How often each live integration is synced. |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_TLS`, `SMTP_SSL` | empty | E-mail: alerts, digest and, with `PUBLIC_URL`, password reset and email confirmation. Set these for a public service: without them a forgotten password needs `python -m app.cli reset-password <email>`. |
| `INSIGHTS_PROVIDER`, `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | `rules` | Set `anthropic` and a key for AI insights (paid API). |
| `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET` | empty | "Sign in with Google" for AdMob and Google Ads. Redirect URIs: `<PUBLIC_URL>/api/integrations/admob/oauth/callback` and `…/google_ads/oauth/callback`. With `PUBLIC_URL` it also turns on "Continue with Google" on the sign-in page: see "Signing in with Google and Apple". |
| `APPLE_CLIENT_ID`, `APPLE_TEAM_ID`, `APPLE_KEY_ID`, `APPLE_PRIVATE_KEY` | empty | "Continue with Apple" on the sign-in page. All four and an `https://` `PUBLIC_URL` are needed. |
| `GOOGLE_ADS_DEVELOPER_TOKEN` | empty | Developer token shared by all workspaces; Google has to approve it for Basic access. |
| `TELEGRAM_BOT_TOKEN` | empty | One Telegram bot for daily reports of every workspace. |
| `FREE_APP_LIMIT`, `FREE_HISTORY_DAYS` | `2`, `30` | Limits of the free plan, enforced by the API. |
| `DEFAULT_PLAN` | `free` | `pro` unlocks every module for every workspace (self-hosting). Otherwise `python -m app.cli plan pro --workspace <id>`. |
| `BILLING_STRIPE_SECRET_KEY`, `BILLING_STRIPE_PRICE_ID`, `BILLING_STRIPE_WEBHOOK_SECRET`, `PUBLIC_URL` | empty | Optional Stripe Checkout for the Pro plan; webhook at `/api/billing/webhook` (events `checkout.session.completed` and `customer.subscription.*`). |
| `BILLING_STRIPE_PRICE_ID_YEARLY` | empty | Optional yearly price; adds the monthly/yearly switch on the payment page. |
| `PRO_PRICE_MONTHLY`, `PRO_PRICE_YEARLY`, `PRO_PRICE_CURRENCY` | `900`, `7900`, `USD` | Prices in minor units (900 = 9.00), shown on the payment page only until Stripe is connected. After that the amounts come from Stripe. |
| `LOG_RETENTION_DAYS`, `EVENT_RETENTION_DAYS`, `CRASH_RETENTION_DAYS` | `30`, `180`, `90` | How long SDK logs, events and crashes are kept. |

The full list with comments is in `backend/.env.example`.

The web app reads one optional build-time variable: `VITE_TELEGRAM_BOT_USERNAME` (the support bot's username,
without "@"). Pass it as a build argument (`--build-arg VITE_TELEGRAM_BOT_USERNAME=...`) to show a "Telegram support"
button in Settings → Account; empty = the button is hidden. See `frontend/.env.example`.

## Signing in with Google and Apple

Each button appears on the sign-in and registration pages once its variables are set. `PUBLIC_URL` must be the
address people actually open.

**Google.** In Google Cloud → APIs & Services → Credentials, open the OAuth client of type *Web application* and add
the redirect URI `<PUBLIC_URL>/api/auth/oauth/google/callback`. Only the name and e-mail address are asked for.
Publish the consent screen; while it is in testing, only its test users can sign in.

**Apple** (needs the Apple Developer Program). In Certificates, Identifiers & Profiles:

1. Create a **Services ID**. Its identifier is `APPLE_CLIENT_ID`. Turn on *Sign in with Apple* and configure your
   domain and the return URL `<PUBLIC_URL>/api/auth/oauth/apple/callback`.
2. Create a **key** with *Sign in with Apple*. Its ID is `APPLE_KEY_ID`; `APPLE_TEAM_ID` is shown at the top right.
3. Put the downloaded `.p8` file on one line: `awk 'NF {printf "%s\\n", $0}' AuthKey_XXXX.p8`, as `APPLE_PRIVATE_KEY`.
4. People may hide their address. To reach them, register your sending domain under *Sign in with Apple for Email
   Communication*.

An existing account with the same address is opened, not duplicated. If that address had never been confirmed, the
account's password is removed and its other devices are signed out, because a stranger could have registered it; the
owner can choose a new password in Settings → Account. `ALLOW_REGISTRATION=false` also stops new accounts here.

## Before exposing it publicly

DevPulse requires sign-in: every `/api` route except health, register and login needs a session, and each
account only sees its own workspace. Stored credentials are encrypted and never sent back to the browser.
Before connecting real accounts:

1. Set `DEVPULSE_SECRET_KEY` (a Fernet key) so credentials survive container rebuilds.
2. Set `COOKIE_SECURE=true` (the site is served over HTTPS) and `DOCS_ENABLED=false`.
3. Open the site, create your account, then set `ALLOW_REGISTRATION=false` and redeploy so nobody
   else can sign up.

Basic auth on the proxy is optional extra protection; it is no longer the only barrier.
