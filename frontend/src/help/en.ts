import type { HelpContent } from './types'

const INTEGRATIONS = 'Integrations → provider card → Connect'
const SDK_PLACE = 'Applications → your app → SDK (ingest key), then the SDK calls in your app'

export const SDK_CODE = `// 1. Copy sdk/js/devpulse.ts into your app (React Native, web, Node 18+).
import { DevPulse } from './devpulse'

// 2. Endpoint = your DevPulse address + /api/ingest/v1
//    Key = Applications → your app → SDK → ingest key (dpk_…)
const devpulse = new DevPulse({
  endpoint: 'https://devpulse.example.com/api/ingest/v1',
  key: 'dpk_…',
})

// 3. Users, Premium users, Sources
devpulse.identify('user-123', {
  email: 'user@example.com',
  source: 'instagram',                 // first source is kept
  premium: { active: true, source: 'store' },
})

// 4. Sessions and events
devpulse.track('session_start')

// 5. Logs, Crashes, Feedback
devpulse.log('error', 'Upload failed', { context: 'upload' })
devpulse.crash(error)
devpulse.feedback('The app freezes', { category: 'bug', rating: 2 })

// Kotlin, Swift, Flutter, Unity, a backend: plain HTTPS
// POST /api/ingest/v1/<identify|events|logs|crash|feedback|push-token|delete-user>
// Header: X-DevPulse-Key: dpk_…   (see docs/SDK.md)`

const en: HelpContent = {
  onboarding: {
    title: 'Set up DevPulse',
    progress: '{done} of {total} done',
    hide: 'Hide',
    done: 'Done',
    steps: {
      app: { title: 'Add your app', body: 'Name, platforms and bundle ID.', action: 'Add an app' },
      integration: { title: 'Connect a store or ad account', body: 'App Store, Google Play, AdMob, RevenueCat or Stripe.', action: 'Connect' },
      sdk: { title: 'Receive data from the SDK', body: 'Users, sources, crashes, logs and feedback.', action: 'Get the key' },
      alerts: { title: 'Turn on e-mail alerts', body: 'Weekly digest, anomalies and sync errors.', action: 'Open Settings' },
    },
    real: {
      title: 'Your real data has arrived',
      body: '{providers} synced. From now on the dashboard shows your own numbers, refreshed every day.',
      records: '{n} records imported in the latest sync.',
      demoLeft: 'Demo apps are still mixed in with your numbers. Remove them to see only your own data.',
      memberNote: 'Ask the workspace owner to remove the demo data in Settings.',
      removeDemo: 'Remove demo data',
      keep: 'Keep for now',
      removed: 'Demo data removed',
      open: 'See my dashboard',
    },
  },
  ui: {
    pageTitle: 'Help & guide',
    pageDesc: 'What each page shows, where its data comes from, and which keys go where',
    startTour: 'Start the tour',
    videoTitle: 'Video walkthrough',
    videoNone: 'Take the two-minute tour of the interface, or read the guide below.',
    setupTitle: 'Getting started',
    setupDesc: 'Four steps from demo data to your own numbers.',
    pagesTitle: 'Pages',
    pagesDesc: 'What each page is for and what it needs.',
    whatIsHere: 'What is here',
    dataFrom: 'Where the data comes from',
    colSource: 'Source',
    colNeeds: 'What you need',
    colWhereGet: 'Where to get it',
    colWhereAdd: 'Where to add it',
    proBadge: 'Pro',
    keysTitle: 'Keys & APIs',
    keysDesc:
      'Every provider key is pasted on the Integrations page. It is checked with the provider, stored encrypted on your server and never shown again. Read-only keys are enough.',
    feeds: 'Fills',
    youNeed: 'You need',
    howToGet: 'How to get it',
    pasteIn: 'Where to paste it',
    docs: 'Provider docs',
    sdkTitle: 'DevPulse SDK (code in your app)',
    guideLink: 'Step-by-step guide: what to send from your app or server, and when',
    sdkDesc:
      'The audience and quality pages are filled by your own app, not by the stores. Each application has an ingest key that can only add data, so it is safe to ship inside the app.',
    envTitle: 'Server settings (backend/.env)',
    envDesc:
      'Set on the server, never in the browser: in backend/.env when running locally, or in your hosting panel’s environment variables (Docker, Coolify, Dokploy). Restart the API after changing them.',
    colVariable: 'Variable',
    colPurpose: 'What it does',
    faqTitle: 'Frequently asked questions',
    faqSearch: 'Search the questions',
    faqEmpty: 'No question matches. Try another word.',
    pageHelp: 'About this page',
    openFullHelp: 'Open the full guide',
    noPageHelp: 'There is no guide for this page yet.',
    tourNext: 'Next',
    tourBack: 'Back',
    tourSkip: 'Skip tour',
    tourDone: 'Done',
    tourStepOf: '{n} of {total}',
    onThisPage: 'On this page',
    copyCode: 'Copy',
    copied: 'Copied',
    openPage: 'Open page',
  },

  tour: [
    {
      title: 'Welcome to DevPulse',
      body: 'DevPulse puts the revenue, subscriptions, ads and users of all your apps in one place: App Store, Google Play, AdMob, RevenueCat, Stripe and your own app. This short tour shows where everything is. Until you connect your accounts, pages show clearly labelled demo data.',
    },
    {
      target: 'nav.overview',
      title: 'Dashboard',
      body: 'Your daily starting point: gross and net revenue, MRR, ad earnings and the trend across all apps.',
    },
    {
      target: 'nav.analytics',
      title: 'Money analytics',
      body: 'Revenue (gross, refunds, commissions, net), Subscriptions (MRR, churn), Advertising (AdMob eCPM, CTR) and Insights, which point out what changed. These come from the store and ad accounts you connect.',
    },
    {
      target: 'nav.audience',
      title: 'Audience (Pro)',
      body: 'Users, Premium users, Sources and push Notifications. The stores do not share this, so it comes from the DevPulse SDK inside your app.',
    },
    {
      target: 'nav.quality',
      title: 'Quality (Pro)',
      body: 'Feedback, Crashes and Logs sent by your app through the same SDK.',
    },
    {
      target: 'nav.workspace',
      title: 'Start here',
      body: 'Add your apps under Applications, connect App Store Connect, Google Play, AdMob, RevenueCat or Stripe under Integrations, and set language, theme and e-mail alerts in Settings.',
    },
    {
      target: 'filters',
      title: 'Filters',
      body: 'Pick an application and a date range. Every number on the page follows them and is compared with the previous period of the same length.',
    },
    {
      target: 'page-help',
      title: 'Help on every page',
      body: 'This button explains the page you are on: what it shows, where the data comes from and which key it needs.',
    },
    {
      target: 'nav.help',
      title: 'Guide and FAQ',
      body: 'The full guide: every key and where to get it, the SDK code, server settings and answers to common questions. You can restart this tour from there.',
    },
  ],

  setup: [
    {
      title: '1. Add your applications',
      body: 'Name, platforms and bundle ID. Store data is linked to them later.',
      to: '/applications',
      action: 'Open Applications',
    },
    {
      title: '2. Connect stores and ad accounts',
      body: 'App Store Connect, Google Play, AdMob, RevenueCat, Stripe. Read-only keys; the first sync loads 90 days.',
      to: '/integrations',
      action: 'Open Integrations',
    },
    {
      title: '3. Add the SDK to your app',
      body: 'Copy the ingest key and the snippet from Applications → app → SDK. It fills Users, Premium, Sources, Feedback, Crashes and Logs.',
      to: '/applications',
      action: 'Get the ingest key',
    },
    {
      title: '4. Turn on alerts',
      body: 'Weekly digest, revenue anomalies and sync errors by e-mail (needs SMTP on the server).',
      to: '/settings',
      action: 'Open Settings',
    },
  ],

  pages: [
    {
      path: '/',
      title: 'Dashboard',
      what: 'One-screen summary of how all your apps earn: is revenue growing, and from where.',
      contains: [
        'KPIs: gross revenue, net revenue, MRR, active subscriptions, ad earnings, growth vs. the previous period',
        'Revenue trend by day, week or month',
        'Revenue by source (store, ads, Stripe) and by application',
      ],
      data: [
        {
          source: 'Stores, web payments and ad networks',
          needs: 'Read-only API keys (see Keys & APIs)',
          whereGet: 'Each provider’s console',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'RevenueCat (optional)',
          needs: 'Secret API key v2 + Project ID',
          whereGet: 'RevenueCat → Project settings → API keys',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/revenue',
      title: 'Revenue',
      what: 'Where the money comes from and how much the stores keep.',
      contains: [
        'Gross → refunds → commissions → net waterfall',
        'Revenue by store and by application',
        'Subscriptions vs. one-time purchases vs. ads',
      ],
      data: [
        {
          source: 'App Store Connect',
          needs: 'Issuer ID, Key ID, .p8 private key, vendor number',
          whereGet: 'App Store Connect → Users and Access → Integrations → App Store Connect API',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'Google Play Console',
          needs: 'Service account JSON key + Cloud Storage bucket ID (pubsite_prod_rev_…)',
          whereGet: 'Google Cloud Console (service account) + Play Console → Download reports → Financial',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'Stripe',
          needs: 'Restricted API key (rk_live_…)',
          whereGet: 'Stripe Dashboard → Developers → API keys → Create restricted key',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/subscriptions',
      title: 'Subscriptions',
      what: 'Recurring revenue health: growth, cancellations and what a subscriber is worth.',
      contains: ['MRR and ARR', 'Active, new and cancelled subscriptions', '30-day churn rate and ARPU'],
      data: [
        {
          source: 'App Store Connect / Google Play / Stripe',
          needs: 'The same keys as Revenue',
          whereGet: 'See Keys & APIs',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'RevenueCat',
          needs: 'Secret API key v2 (sk_…, read-only) + Project ID (proj…)',
          whereGet: 'RevenueCat → Project settings → API keys',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/advertising',
      title: 'Advertising',
      what: 'What in-app ads earn and how well they perform.',
      contains: ['Estimated earnings', 'Impressions, clicks, CTR', 'eCPM by application'],
      data: [
        {
          source: 'AdMob',
          needs: 'OAuth client ID + client secret, refresh token, Publisher ID (pub-…)',
          whereGet: 'Google Cloud Console (AdMob API + OAuth client), OAuth Playground (refresh token), AdMob → Settings',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/ad-spend',
      title: 'Ad spend',
      pro: true,
      what: 'What your ads cost and what is left of your income after them. After ad spend = net revenue − ad spend; it is not net profit.',
      contains: ['Ad spend, after ad spend, blended ROAS, cost per install', 'Spend by channel, application and campaign', 'Manual spend and CSV import for channels without an integration'],
      data: [
        {
          source: 'Apple Ads, Google Ads, Meta Ads',
          needs: 'Read-only API access',
          whereGet: 'See Keys & APIs',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'Other channels',
          needs: 'The amount, or a CSV with date and spend columns',
          whereGet: 'Your ad manager’s export',
          whereAdd: 'Ad spend → Add spend / Import CSV',
        },
      ],
    },
    {
      path: '/insights',
      title: 'Insights',
      what: 'Plain-language notes on what changed versus the previous period, so you do not have to dig through charts.',
      contains: ['Revenue up/down, concentration in one app', 'Rising cancellations, refund rate', 'Ad earnings and MRR changes, fastest-growing app'],
      data: [
        {
          source: 'Built-in rules (default)',
          needs: 'Nothing, works on the data you already have',
          whereGet: '—',
          whereAdd: '—',
        },
        {
          source: 'AI insights (optional)',
          needs: 'Anthropic API key',
          whereGet: 'console.anthropic.com → API keys (paid API)',
          whereAdd: 'Server: INSIGHTS_PROVIDER=anthropic and ANTHROPIC_API_KEY in backend/.env',
        },
      ],
    },
    {
      path: '/users',
      title: 'Users',
      pro: true,
      what: 'The people using your apps: who they are, how they signed in, when they were last active.',
      contains: ['User list with search and filters', 'Country, language, device, app version', 'Profile with events; erase personal data'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'Ingest key (dpk_…) + identify() and track("session_start") calls',
          whereGet: 'Applications → your app → SDK',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/premium',
      title: 'Premium users',
      pro: true,
      what: 'Who pays, who is on a trial and whose access ends soon.',
      contains: ['Paying, trial and granted users', 'Access ending soon', 'Paid conversion: store subscribers only, trials and granted access not counted'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'identify() with premium: { active, source: store | trial | grant, until }',
          whereGet: 'Your app knows the subscription state (StoreKit, Play Billing, RevenueCat)',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/sources',
      title: 'Sources',
      pro: true,
      what: 'Where new users come from and which channels keep and convert them.',
      contains: ['New users by channel (Instagram, TikTok, store search, ads, referral…)', 'Retention and premium conversion per channel'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'identify() with source and campaign (the first value is kept)',
          whereGet: 'Your install attribution: UTM link, referral code, onboarding question',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/push',
      title: 'Notifications',
      pro: true,
      what: 'Send push notifications to everyone, premium, free or inactive users.',
      contains: ['Compose and send', 'Audience selection', 'Delivery history'],
      data: [
        {
          source: 'Firebase Cloud Messaging',
          needs: 'Firebase service account JSON',
          whereGet: 'Firebase console → Project settings → Service accounts → Generate new private key',
          whereAdd: 'Applications → your app → SDK → Push notifications',
        },
        {
          source: 'DevPulse SDK',
          needs: 'FCM token sent to /push-token after the user allows notifications',
          whereGet: 'Firebase Messaging SDK in your app',
          whereAdd: 'Your app code',
        },
      ],
    },
    {
      path: '/reviews',
      title: 'Store reviews',
      pro: true,
      what: 'What people write about your apps in the stores, with replies.',
      contains: ['Average rating and rating distribution', 'Filters by rating, store and unanswered', 'Reply from DevPulse (workspace owner)'],
      data: [
        {
          source: 'App Store Connect',
          needs: 'The same API key, with the App Manager or Customer Support role',
          whereGet: 'App Store Connect → Users and Access → Integrations',
          whereAdd: INTEGRATIONS,
        },
        {
          source: 'Google Play Console',
          needs: 'Google Play Android Developer API enabled + “Reply to reviews” permission',
          whereGet: 'Google Cloud Console, Play Console → Users and permissions',
          whereAdd: INTEGRATIONS,
        },
      ],
    },
    {
      path: '/feedback',
      title: 'Feedback',
      pro: true,
      what: 'Bug reports, ideas and ratings sent from inside your apps.',
      contains: ['Messages by category: bug, idea, question, praise', 'Ratings 1–5', 'Reply by e-mail when the user left one'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'feedback(message, { category, rating, email })',
          whereGet: 'A feedback form in your app',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/crashes',
      title: 'Crashes',
      pro: true,
      what: 'Crashes and fatal errors, grouped by cause.',
      contains: ['Crash groups with count and affected users', 'Stack trace, device, app version', 'Resolve; a new occurrence reopens'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'crash(error) from your global error handler',
          whereGet: 'Your app’s error handler (ErrorUtils, Thread handler, FlutterError.onError)',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/logs',
      title: 'Logs',
      pro: true,
      what: 'Log lines your apps send, newest first, kept 30 days.',
      contains: ['Filter by level, app and text', 'Context and data of each line'],
      data: [
        {
          source: 'DevPulse SDK',
          needs: 'log(level, message, { context, data })',
          whereGet: 'Your app code',
          whereAdd: SDK_PLACE,
        },
      ],
    },
    {
      path: '/applications',
      title: 'Applications',
      what: 'The apps DevPulse tracks. Store data is linked to them, and each has its own SDK key.',
      contains: ['Add, edit, archive apps', 'Per-app revenue and metrics', 'SDK tab: ingest key, quick-start code, push settings'],
      data: [
        {
          source: 'You',
          needs: 'Name, platforms, category, bundle ID (e.g. com.company.app)',
          whereGet: 'Your Xcode / Android project',
          whereAdd: 'Applications → Add application',
        },
      ],
    },
    {
      path: '/integrations',
      title: 'Integrations',
      what: 'Where DevPulse gets store, subscription and ad data. Connect, re-sync, disconnect, or use demo mode.',
      contains: ['One card per provider with status and last sync', 'Connect with read-only keys', 'Link each provider app to a DevPulse application', 'Records received, imported and duplicates skipped'],
      data: [
        {
          source: 'All 12 providers',
          needs: 'See Keys & APIs below',
          whereGet: 'Each provider’s console',
          whereAdd: 'This page (workspace owner only)',
        },
      ],
    },
    {
      path: '/settings',
      title: 'Settings',
      what: 'Your profile, workspace, plan and preferences.',
      contains: ['Name, password, language, theme', 'E-mail alerts: weekly digest, anomalies, sync errors', 'Plan and billing, demo data'],
      data: [
        {
          source: 'SMTP (for e-mails)',
          needs: 'SMTP host, port, user, password, from address',
          whereGet: 'Your mail provider (most have a free tier)',
          whereAdd: 'Server: SMTP_* in backend/.env',
        },
        {
          source: 'Stripe Billing (for the Pro plan, optional)',
          needs: 'Secret key, price ID, webhook secret',
          whereGet: 'Stripe Dashboard → Products / Developers → Webhooks',
          whereAdd: 'Server: BILLING_STRIPE_* in backend/.env',
        },
      ],
    },
  ],

  credentials: [
    {
      id: 'app_store_connect',
      name: 'App Store Connect',
      feeds: 'Dashboard, Revenue, Subscriptions (iOS / macOS)',
      needs: ['Issuer ID', 'Key ID', '.p8 private key (whole file, with BEGIN/END lines)', 'Vendor number'],
      steps: [
        'App Store Connect → Users and Access → Integrations → App Store Connect API → Team Keys → generate a key. Admin gives everything (also listing analytics); Finance or Sales is enough for sales and subscriptions.',
        'Copy the Issuer ID (above the list) and the Key ID. Download the .p8 file; it can be downloaded only once.',
        'Payments and Financial Reports → the vendor number is at the top left.',
      ],
      whereAdd: 'Integrations → App Store Connect → Connect',
      note: 'Daily reports appear the next day (Pacific time). The first sync loads 90 days and takes a few minutes.',
    },
    {
      id: 'google_play_console',
      name: 'Google Play Console',
      feeds: 'Dashboard, Revenue, Subscriptions (Android)',
      needs: ['Service account JSON key', 'Cloud Storage bucket ID (pubsite_prod_rev_…)'],
      steps: [
        'Google Cloud Console → IAM & Admin → Service accounts → create one → Keys → Add key → JSON. Download the file.',
        'Play Console → Users and permissions → Invite new users → the service account’s e-mail → permissions “View app information and download bulk reports” and “View financial data”.',
        'Play Console → Download reports → Financial → Copy Cloud Storage URI (gs://pubsite_prod_rev_…).',
      ],
      whereAdd: 'Integrations → Google Play Console → Connect',
      note: 'A new service account can take 24–48 hours before Google lets it read the bucket. A 403 until then is normal: wait and retry.',
    },
    {
      id: 'admob',
      name: 'AdMob',
      feeds: 'Dashboard, Advertising',
      needs: ['OAuth client ID', 'OAuth client secret', 'Refresh token', 'Publisher ID (pub-…)'],
      steps: [
        'Google Cloud Console → APIs & Services → Library → enable AdMob API.',
        'OAuth consent screen → External → add your Google account as a test user → scope https://www.googleapis.com/auth/admob.readonly.',
        'Credentials → OAuth client ID → Web application, redirect URI https://developers.google.com/oauthplayground.',
        'developers.google.com/oauthplayground → gear → Use your own OAuth credentials → scope admob.readonly → Authorize → Exchange code → copy the refresh token.',
        'AdMob → Settings → Account information → Publisher ID.',
      ],
      whereAdd: 'Integrations → AdMob → Connect',
      note: 'While the consent screen is in Testing, Google expires the refresh token after 7 days. Publish it (In production) to keep it working.',
    },
    {
      id: 'revenuecat',
      name: 'RevenueCat',
      feeds: 'Dashboard, Subscriptions (MRR, active subscriptions)',
      needs: ['Secret API key v2 (sk_…, read-only)', 'Project ID (proj…)'],
      steps: ['RevenueCat → Project settings → API keys → new v2 secret key with read-only access.', 'The Project ID is in the project settings.'],
      whereAdd: 'Integrations → RevenueCat → Connect',
      note: 'Transactions reported by both a store and RevenueCat are counted once.',
      docsUrl: 'https://www.revenuecat.com/docs/api-v2',
    },
    {
      id: 'stripe',
      name: 'Stripe',
      feeds: 'Dashboard, Revenue, Subscriptions (web / desktop)',
      needs: ['Restricted API key (rk_live_… or rk_test_…)'],
      steps: ['Stripe Dashboard → Developers → API keys → Create restricted key.', 'Give it Read access to Balance, Charges, Subscriptions and Prices. Nothing else.'],
      whereAdd: 'Integrations → Stripe → Connect',
      note: 'A full secret key (sk_…) is refused on purpose: DevPulse only needs to read.',
      docsUrl: 'https://docs.stripe.com/keys#create-restricted-api-secret-key',
    },
    {
      id: 'paddle',
      name: 'Paddle',
      feeds: 'Dashboard, Revenue, Subscriptions (web sales)',
      needs: ['API key'],
      steps: [
        'Paddle → Developer tools → Authentication → New API key, with read access to transactions, adjustments, subscriptions and products.',
      ],
      whereAdd: 'Integrations → Paddle → Connect',
    },
    {
      id: 'lemon_squeezy',
      name: 'Lemon Squeezy',
      feeds: 'Dashboard, Revenue, Subscriptions (web sales)',
      needs: ['API key', 'Store ID (optional)'],
      steps: [
        'Lemon Squeezy → Settings → API, created in live mode.',
      ],
      whereAdd: 'Integrations → Lemon Squeezy → Connect',
      note: 'Lemon Squeezy does not report its fee, so it is estimated with the public rate: 5% + 50¢ per sale.',
    },
    {
      id: 'apple_ads',
      name: 'Apple Ads',
      feeds: 'Dashboard, Ad spend',
      needs: ['Client ID', 'Team ID', 'Key ID', 'Ad account ID (org ID)', 'Private key (.pem)'],
      steps: [
        'ads.apple.com → Account settings → User management: invite a user with the “API Account Read Only” role, then sign in as that user.',
        'Create the private key on your computer: openssl ecparam -genkey -name prime256v1 -noout -out private-key.pem',
        'Create the public key: openssl ec -in private-key.pem -pubout -out public-key.pem. Paste it under Account settings → API and save.',
        'Copy the client ID, team ID and key ID shown there, and paste private-key.pem below.',
      ],
      whereAdd: 'Integrations → Apple Ads → Connect',
    },
    {
      id: 'google_ads',
      name: 'Google Ads',
      feeds: 'Dashboard, Ad spend',
      needs: ['Google sign-in, or OAuth client and refresh token', 'Developer token', 'Customer ID (optional)'],
      steps: [
        'Google Ads manager account → Admin → API Center: copy the developer token. Google has to approve it for “Basic access” before it can read real accounts.',
        'console.cloud.google.com: enable the “Google Ads API” and create an OAuth client ID (Web application) with the redirect URI https://developers.google.com/oauthplayground.',
        'developers.google.com/oauthplayground → gear icon → your own credentials → scope https://www.googleapis.com/auth/adwords → Authorize → copy the refresh token.',
      ],
      whereAdd: 'Integrations → Google Ads → Connect',
      note: 'When the server has its own Google client and developer token, “Sign in with Google” is all you need.',
    },
    {
      id: 'meta_ads',
      name: 'Meta Ads (Facebook, Instagram)',
      feeds: 'Dashboard, Ad spend',
      needs: ['Ad account ID', 'System user token with ads_read'],
      steps: [
        'developers.facebook.com → create an app of type Business and add “Marketing API”.',
        'business.facebook.com → Settings → System users: add one and assign it your ad account.',
        'Generate token → choose the app → permission ads_read → expiry Never → copy it.',
      ],
      whereAdd: 'Integrations → Meta Ads → Connect',
    },
    {
      id: 'applovin_max',
      name: 'AppLovin MAX',
      feeds: 'Dashboard, Advertising',
      needs: ['Report Key'],
      steps: [
        'AppLovin dashboard → Account → General → Keys → Report Key.',
      ],
      whereAdd: 'Integrations → AppLovin MAX → Connect',
      note: 'AppLovin MAX and LevelPlay report every network they mediate. AdMob’s part is left out of them while AdMob is connected, because AdMob reports the same money.',
    },
    {
      id: 'levelplay',
      name: 'Unity LevelPlay',
      feeds: 'Dashboard, Advertising',
      needs: ['Secret key', 'Refresh token'],
      steps: [
        'LevelPlay → My account → API credentials.',
      ],
      whereAdd: 'Integrations → Unity LevelPlay → Connect',
    },
  ],

  sdk: {
    steps: [
      'Applications → your app → SDK: copy the ingest key (dpk_…). It only adds data to that app; if it leaks, press New key.',
      'JavaScript / React Native / web: copy sdk/js/devpulse.ts from the repository into your app. Other platforms: plain HTTPS POST with the X-DevPulse-Key header (docs/SDK.md has Kotlin, Swift and Flutter examples).',
      'Call identify() on sign-in, track("session_start") on launch, and crash / log / feedback where they happen.',
      'Once the first data arrives, the SDK card shows the user count and when data last came in. Data is collected on every plan; the pages that show it are Pro.',
    ],
    code: SDK_CODE,
  },

  env: [
    { name: 'DATABASE_URL', purpose: 'Database. SQLite by default; PostgreSQL for production.', example: 'postgresql+psycopg://user:pass@host:5432/devpulse' },
    { name: 'DEVPULSE_SECRET_KEY', purpose: 'Encrypts stored provider keys. Set it and back it up before connecting real accounts.' },
    { name: 'COOKIE_SECURE', purpose: 'true when served over HTTPS.', example: 'true' },
    { name: 'ALLOW_REGISTRATION', purpose: 'false once your own account exists, so nobody else can sign up.', example: 'false' },
    { name: 'SEED_DEMO_DATA', purpose: 'Fill new workspaces with labelled demo data.', example: 'true' },
    { name: 'SYNC_INTERVAL_HOURS', purpose: 'How often live integrations sync.', example: '24' },
    { name: 'SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM', purpose: 'E-mail alerts and weekly digest (optional).' },
    { name: 'PUBLIC_URL', purpose: 'Public address of this server. Together with SMTP it turns on password reset and email confirmation links.', example: 'https://devpulse.example.com' },
    { name: 'GOOGLE_OAUTH_CLIENT_ID, GOOGLE_OAUTH_CLIENT_SECRET', purpose: '“Sign in with Google” for AdMob and Google Ads (optional).' },
    { name: 'GOOGLE_ADS_DEVELOPER_TOKEN', purpose: 'Google Ads developer token shared by all workspaces, so users do not need their own (optional).' },
    { name: 'TELEGRAM_BOT_TOKEN', purpose: 'One Telegram bot for everyone, from @BotFather. Without it each user adds their own (optional).' },
    { name: 'FREE_APP_LIMIT, FREE_HISTORY_DAYS', purpose: 'Limits of the free plan.', example: '2, 30' },
    { name: 'INSIGHTS_PROVIDER, ANTHROPIC_API_KEY', purpose: 'AI insights instead of the built-in rules (optional, paid API).', example: 'anthropic' },
    { name: 'BILLING_STRIPE_SECRET_KEY, BILLING_STRIPE_PRICE_ID, BILLING_STRIPE_WEBHOOK_SECRET, PUBLIC_URL', purpose: 'Sell the Pro plan with Stripe Billing (optional).' },
    { name: 'DEFAULT_PLAN', purpose: 'pro unlocks every module for every workspace (self-hosting for yourself).', example: 'pro' },
    { name: 'SUPERADMIN_EMAILS', purpose: 'Emails of the people who run this DevPulse. They get the Admin page: every customer, and giving or taking Pro.', example: 'you@example.com' },
    { name: 'VITE_HELP_VIDEO_URL', purpose: 'Frontend (frontend/.env, at build time): a YouTube, Vimeo or Loom link shown as the video on this page.', example: 'https://www.youtube.com/watch?v=…' },
  ],

  faq: [
    {
      q: 'Why do I see “Demo data”?',
      a: 'Until you connect a provider, every workspace shows generated sample data for four fictional apps so you can explore. Connecting a real account replaces demo data for that provider. You can remove demo data in Settings, or set SEED_DEMO_DATA=false on the server.',
    },
    {
      q: 'Which page needs which key?',
      a: 'Dashboard, Revenue and Subscriptions: App Store Connect, Google Play, RevenueCat, Stripe, Paddle or Lemon Squeezy. Advertising: AdMob, AppLovin MAX or LevelPlay. Ad spend: Apple Ads, Google Ads or Meta Ads. Store reviews: App Store Connect and Google Play. Users, Premium, Sources, Feedback, Crashes, Logs: the DevPulse SDK in your app. Notifications: SDK + Firebase service account. Insights work on whatever you have. Each page’s “?” button shows its exact sources.',
    },
    {
      q: 'Where do I paste the keys?',
      a: 'Provider keys: Integrations → the provider’s card → Connect (workspace owner only). SDK ingest key and Firebase JSON: Applications → your app → SDK. Server settings (SMTP, AI, billing): backend/.env or your hosting panel. Never put secrets in frontend/.env: VITE_* values are public.',
    },
    {
      q: 'Is it safe to give DevPulse my keys?',
      a: 'Use read-only keys (Finance/Sales role, restricted Stripe key, read-only RevenueCat key). Keys are checked with the provider, encrypted on the server with DEVPULSE_SECRET_KEY and never sent back to the browser. Figures leave DevPulse only through what you turn on: Telegram, Slack or Discord reports, e-mail, and AI insights.',
    },
    {
      q: 'Google Play says 403 / permission denied.',
      a: 'A newly invited service account can take 24–48 hours before Google lets it read the reports bucket. If it still fails, check both Play Console permissions and that the bucket ID starts with pubsite_prod_rev_. Then run the dry-run check on the server:',
      code: 'docker compose exec devpulse python -m app.cli diagnose google_play_console',
    },
    {
      q: 'AdMob stopped syncing after a week.',
      a: 'The OAuth consent screen is still in Testing, so Google expired the refresh token after 7 days. Publish the consent screen (In production) and create a new refresh token, then reconnect.',
    },
    {
      q: 'Why is yesterday missing or today small?',
      a: 'Stores publish daily reports the next day; Google Play earnings arrive monthly (DevPulse estimates the current month from sales with a 15% fee). The sync runs every SYNC_INTERVAL_HOURS (24 by default). Use “Sync now” on Integrations to fetch immediately.',
    },
    {
      q: 'The same purchase appears in App Store and RevenueCat. Is it counted twice?',
      a: 'No. Each transaction has a store transaction ID that must be unique per workspace. Store reports are imported first, so the RevenueCat copy is skipped. The Integrations page shows how many duplicates were skipped.',
    },
    {
      q: 'Users, Crashes or Logs are empty.',
      a: 'These pages are filled only by the SDK in your app. Check that the key belongs to the right application, that the endpoint ends with /api/ingest/v1, and that identify() / track() are actually called. The SDK card shows the user count and the last data time once anything arrives. They are also Pro pages: on the free plan they are locked even if data is collected.',
    },
    {
      q: 'Is the ingest key a secret?',
      a: 'No. It can only add data to one application and cannot read anything, so it is safe inside the app. If someone abuses it, press New key: the old key stops working at once.',
    },
    {
      q: 'How do I unlock the Pro pages?',
      a: 'Upgrade from Settings when Stripe Billing is configured. If you host DevPulse for yourself, set DEFAULT_PLAN=pro on the server, or set one workspace’s plan from backend/:',
      code: 'python -m app.cli plan                      # list workspaces and their ids\npython -m app.cli plan pro --workspace 1',
    },
    {
      q: 'Is “after ad spend” my net profit?',
      a: 'No. It is net revenue minus what your ads cost. Taxes, salaries, servers and other costs are not included. Blended ROAS compares all revenue of the period with ad spend, not only revenue that came from ads.',
    },
    {
      q: 'What does the free plan include?',
      a: 'Every integration and the dashboard of two apps for the last 30 days. Data of your other apps and older days is still collected, so it is there when you upgrade.',
    },
    {
      q: 'How do I get the daily report in Telegram, Slack or Discord?',
      a: 'Settings → Notifications → Telegram, Slack and Discord → Add channel. Telegram opens a bot: press Start. For Slack and Discord paste an incoming webhook address. Then choose the hour, and press “Send now” to see a sample.',
    },
    {
      q: 'How do I get e-mail alerts?',
      a: 'Set SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD and SMTP_FROM on the server (any SMTP provider works), restart the API, then choose the alerts in Settings → Notifications.',
    },
    {
      q: '“The DevPulse backend is not running”',
      a: 'The web app needs the API. Start it in a separate terminal, or run ./start.sh (start.bat on Windows), which starts both:',
      code: 'cd backend\nsource .venv/bin/activate\nuvicorn app.main:app --reload --port 8000',
    },
    {
      q: 'How are the numbers calculated?',
      a: 'Net = gross − refunds − commissions. Ad earnings are already net of Google’s share. Churn is cancellations ÷ active subscriptions at the start, scaled to 30 days. Each period is compared with the window of equal length right before it. Full definitions: docs/ANALYTICS.md.',
    },
    {
      q: 'How do I add a video to this page?',
      a: 'Record a walkthrough, upload it to YouTube (unlisted is fine), Vimeo or Loom, and put the link in frontend/.env, then rebuild the frontend:',
      code: 'VITE_HELP_VIDEO_URL=https://www.youtube.com/watch?v=…',
    },
  ],
}

export default en
