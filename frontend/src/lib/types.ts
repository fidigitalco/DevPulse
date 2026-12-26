// Mirrors backend/app/schemas.py. Money is integer minor units plus a currency code.

export type Preset = 'today' | '7d' | '30d' | 'this_month' | 'last_month' | '1m' | '3m' | '6m' | '9m' | '12m' | 'custom'
export type Granularity = 'day' | 'week' | 'month'
export type Platform = 'ios' | 'android' | 'web' | 'macos' | 'windows'
export type ConnectionStatus = 'demo' | 'connected' | 'not_connected' | 'error'
export type Theme = 'dark' | 'light' | 'system'

export interface NotificationPrefs {
  weekly_digest: boolean
  revenue_anomalies: boolean
  integration_errors: boolean
  product_updates: boolean
  new_users: boolean
  deleted_users: boolean
  payments: boolean
  metric_changes: boolean
  sound: boolean
}

export interface User {
  id: number
  name: string
  email: string
  theme: Theme
  notification_prefs: NotificationPrefs
  language: string | null
  /** Operator of this installation (SUPERADMIN_EMAILS on the server). */
  is_superadmin?: boolean
  email_verified_at?: string | null
  /** False for an account that signs in with Google or Apple only. */
  has_password?: boolean
}

/** Ways to sign in besides a password that the server has set up. */
export interface AuthProviders {
  google: boolean
  apple: boolean
}

export interface Membership {
  id: number
  name: string
  role: 'owner' | 'member'
}

/** Who is signed in. The session token itself is an HttpOnly cookie and never reaches JavaScript. */
export interface AuthPayload {
  user: User
  workspaces: Membership[]
}

export const PASSWORD_MIN_LENGTH = 10

export interface Workspace {
  id: number
  name: string
  timezone: string
  currency: string
  week_starts_on: 'monday' | 'sunday'
}

export interface Currency {
  code: string
  name: string
  symbol: string
  minor_unit: number
  supported: boolean
}

export interface ServerFeatures {
  email: boolean
  /** Password reset and verification links can be sent (SMTP and PUBLIC_URL). */
  email_links: boolean
  /** The server has a Telegram bot of its own. */
  telegram_bot: boolean
  ai_insights: boolean
  scheduler: boolean
  sync_interval_hours: number
}

export type ProFeature =
  | 'revenue'
  | 'subscriptions'
  | 'advertising'
  | 'insights'
  | 'users' | 'premium' | 'sources' | 'feedback' | 'crashes' | 'logs' | 'push'
  | 'ad_spend' | 'reviews' | 'channels' | 'live_alerts'

export interface PlanInfo {
  plan: 'free' | 'pro'
  effective_plan: 'free' | 'pro'
  plan_until: string | null
  features: string[]
  pro_features: ProFeature[]
  billing_configured: boolean
  managed_by_server: boolean
  has_subscription: boolean
  free_app_limit: number
  free_history_days: number
}

export interface BillingSubscription {
  status: string
  current_period_end: string | null
  cancel_at_period_end: boolean
  cancel_at: string | null
  trial_end: string | null
  amount_minor: number | null
  currency: string | null
  interval: string | null
  interval_count: number
}

export interface BillingInvoice {
  id: string
  number: string | null
  created: string | null
  amount_minor: number | null
  currency: string
  status: string
  url: string | null
  pdf: string | null
}

export type BillingInterval = 'month' | 'year'

export interface PlanPrice {
  interval: BillingInterval
  /** Minor units. */
  amount: number
  currency: string
}

export interface SettingsPayload {
  user: User
  workspace: Workspace
  currencies: Currency[]
  features: ServerFeatures
  plan: PlanInfo
}

export interface Application {
  id: number
  name: string
  icon: string
  color: string
  platforms: Platform[]
  category: string
  bundle_id: string | null
  is_demo: boolean
  /** Provider whose sync created the application; null when added by the user. */
  created_by: string | null
  /** The SDK in this app has sent at least one user; without it the audience pages stay empty. */
  sdk_connected: boolean
  /** The app's admin connector is set up (users, campaigns, feedback, reports from its backend). */
  admin_connector: boolean
  connection_status: ConnectionStatus
  revenue_30d_minor: number
  active_subscriptions: number
  users: number
  active_users_30d: number
  /** Not the free plan's one application: its figures are hidden. */
  locked: boolean
  currency: string
  created_at: string
}

export interface ApplicationInput {
  name: string
  icon: string
  color: string
  platforms: Platform[]
  category: string
  bundle_id: string | null
}

export interface SyncRun {
  id: number
  started_at: string
  finished_at: string | null
  status: string
  records_received: number
  records_inserted: number
  duplicates_skipped: number
  is_demo: boolean
  error: string | null
}

export interface CredentialField {
  key: string
  label: string
  secret: boolean
  help: string
  multiline: boolean
  optional: boolean
}

export interface AppLink {
  id: number
  external_ref: string
  external_name: string
  application_id: number
  application_name: string
  revenue_30d_minor: number
  active_subscriptions: number
  downloads_30d: number
}

export interface Integration {
  provider: string
  display_name: string
  description: string
  capabilities: string[]
  docs_url: string
  status: ConnectionStatus
  live_supported: boolean
  /** The provider has demo data; the others can only be connected live. */
  demo_supported: boolean
  credential_fields: CredentialField[]
  last_synced_at: string | null
  last_error: string | null
  last_sync: SyncRun | null
  has_credentials: boolean
  public_credentials: Record<string, string>
  app_links: AppLink[]
  next_sync_at: string | null
  oauth_available: boolean
  currency: string
}

export interface PeriodInfo {
  preset: Preset
  start: string
  end: string
  previous_start: string
  previous_end: string
  granularity: Granularity
}

export type KpiUnit = 'money' | 'count' | 'percent'

export interface Kpi {
  key: string
  label: string
  unit: KpiUnit
  value: number | null
  previous: number | null
  change_pct: number | null
  spark: number[]
}

export interface SeriesPoint {
  bucket: string
  /** null = no data: the bucket ends before the first synced day (not a real zero). */
  values: Record<string, number | null>
}

export interface BreakdownItem {
  key: string
  label: string
  value: number
  previous: number | null
  share: number | null
  extra: Record<string, number | string | null>
}

export interface DataStatus {
  has_data: boolean
  is_demo: boolean
  active_providers: string[]
  data_start: string | null
  data_end: string | null
}

export interface AnalyticsResponse {
  period: PeriodInfo
  currency: string
  status: DataStatus
  kpis: Kpi[]
  /** Application view only: App Store listing metrics (empty until Analytics Reports arrive). */
  store_kpis?: Kpi[]
  series: SeriesPoint[]
  breakdowns: Record<string, BreakdownItem[]>
  assumptions: string[]
}

export interface AdCampaign {
  id: number
  application_id: number | null
  provider: string
  channel: string
  name: string
  is_demo: boolean
}

export interface ManualSpendInput {
  channel: string
  campaign: string
  application_id: number | null
  start: string
  end: string
  amount_minor: number
  currency: string
  impressions: number
  clicks: number
  installs: number
}

export interface SpendImportResult {
  rows: number
  campaigns: number
  skipped: number
  errors: string[]
}

export interface StoreReview {
  id: number
  application_id: number
  provider: string
  rating: number
  title: string
  body: string
  author: string
  territory: string
  language: string
  app_version: string
  reviewed_at: string
  reply: string | null
  replied_at: string | null
  is_demo: boolean
}

export interface ReviewsData {
  total: number
  average: number | null
  counts: Record<string, number>
  unanswered: number
  items: StoreReview[]
}

export type ChannelKind = 'telegram' | 'slack' | 'discord'

export interface MessageChannel {
  id: number
  kind: ChannelKind
  label: string
  /** Telegram: waiting for the chat to send the code. */
  pending: boolean
  connect_url: string | null
  code: string | null
  daily_report: boolean
  alerts: boolean
  report_hour: number
  last_report_on: string | null
  last_error: string | null
}

export type InsightSeverity = 'positive' | 'negative' | 'warning' | 'neutral'

export interface Insight {
  id: string
  severity: InsightSeverity
  category: 'revenue' | 'subscriptions' | 'advertising' | 'applications'
  title: string
  body: string
  metric_label: string | null
  metric_value: string | null
  link: string | null
  i18n: InsightText | null
}

export interface InsightParam {
  type: 'money' | 'percent' | 'percent0' | 'change' | 'int' | 'text'
  value: number | string
}

export interface InsightText {
  title: string
  body: string[]
  metric: string | null
  params: Record<string, InsightParam>
}

export interface InsightsResponse {
  period: PeriodInfo
  generator: string
  generator_description: string
  ai: boolean
  fallback_reason: string | null
  is_demo: boolean
  insights: Insight[]
}

export interface AppNotification {
  id: number
  kind: string
  title: string
  body: string
  template: string | null
  params: Record<string, unknown> | null
  link: string | null
  created_at: string
  read_at: string | null
}

// ------------------------------------------------------------------ audience (SDK data)
export type AudiencePlatform = 'ios' | 'android' | 'web' | 'unknown' | ''

export interface AppUser {
  id: number
  external_id: string
  application_id: number
  application: string
  email: string
  name: string
  platform: AudiencePlatform
  auth_provider: string
  app_version: string
  device: string
  country: string
  language: string
  source: string
  campaign: string
  premium: boolean
  premium_source: '' | 'store' | 'grant' | 'trial'
  premium_until: string | null
  /** Blocked in the app: cannot sign in. */
  blocked: boolean
  /** The app's own activity counts, when it reports them (SaveDo: saves, folders, reminders, storage). */
  activity?: { saves?: number; folders?: number; reminders?: number; storage_bytes?: number }
  sessions: number
  first_seen_at: string
  last_seen_at: string
  active: boolean
  deleted_at: string | null
  is_demo: boolean
}

export interface AppUserProfile extends AppUser {
  properties: Record<string, unknown>
  events: { name: string; at: string; properties: Record<string, unknown> }[]
  event_counts: Record<string, number>
  crashes: { group_id: number; title: string; app_version: string; at: string }[]
  feedback: { id: number; category: string; message: string; at: string }[]
  push_devices: number
  /** The app's backend accepts actions from DevPulse (block, delete, Pro, notify). */
  actions_available: boolean
}

export type UserActionName = 'block' | 'unblock' | 'delete' | 'grant_premium' | 'revoke_premium' | 'notify'

/** A label from the app: plain text, or one text per language code. */
export type AppLabel = string | Record<string, string>

/** GET /api/audience/users/{id}/app-profile: the account as the app's own admin sees it. */
export interface AppProfileResponse {
  available: boolean
  error?: string
  profile?: AppProfile
}

export interface AppProfile {
  blocked?: boolean
  staff?: boolean
  stats?: { key: string; label: AppLabel; value: number }[]
  fields?: { label: AppLabel; /** Plain text or one text per language ("On" / "Açıq"). */ value: AppLabel; kind?: 'country' | 'code' | string }[]
  sessions?: { platform: string; active: boolean; last_seen: string; count: number }[]
  devices?: { platform: string; active: boolean; first_seen?: string; last_seen: string; count: number }[]
  storage?: { total_bytes: number; files: number; parts: { label: AppLabel; bytes: number }[] }
  breakdown?: { title: AppLabel; note?: AppLabel; items: { label: string; value: number }[] }
  security?: { at: string; message: string }[]
  grant?: { active: boolean; until: string | null; store_active: boolean }
  actions?: { premium?: boolean; block?: boolean; delete?: boolean; message?: boolean }
}

export type AppCampaignTarget = 'all' | 'premium' | 'free' | 'never_pro' | 'trial' | 'expiring' | 'inactive' | 'user'
export type CampaignTranslations = Record<string, { title: string; body: string }>

/** A notification campaign in the app's own history (through its admin connector). */
export interface AppCampaign {
  id: number
  title: string
  body: string
  target: AppCampaignTarget | string
  target_email: string
  /** 'manual' is a campaign an admin wrote; others are the app's automatic messages. */
  kind: string
  translations: CampaignTranslations
  recipients: number
  /** null while the send is still running. */
  delivered: number | null
  sent_by: string | null
  sent_at: string
}

export interface AppCampaigns {
  supported: boolean
  error?: string
  items?: AppCampaign[]
  targets?: Partial<Record<AppCampaignTarget, number>>
  automatic?: { kind: string; title: AppLabel; description: AppLabel }[]
  languages?: string[]
}

export interface AppCampaignInput {
  title: string
  body: string
  target: AppCampaignTarget
  target_email: string
  translations: CampaignTranslations
}

export type ReportUnit = 'count' | 'bytes' | 'percent' | 'text'

/** One block of an app report (see SaveDo's api/devpulse_reports.py for the format). */
export type ReportSection =
  | { type: 'kpis'; items: { label: AppLabel; value: number | string; unit?: ReportUnit; sub?: AppLabel }[] }
  | { type: 'line'; title: AppLabel; points: { label: string; value: number }[] }
  | {
      type: 'bars'
      title: AppLabel
      note?: AppLabel | null
      unit?: ReportUnit
      /** Steps of a funnel: each bar's share is of the first step, not of the sum of all bars. */
      funnel?: boolean
      items: { label: AppLabel; value: number }[]
    }
  | { type: 'meter'; title: AppLabel; used: number; total: number; unit?: ReportUnit; note?: AppLabel | null }
  | {
      type: 'table'
      title: AppLabel
      note?: AppLabel | null
      columns: { key: string; label: AppLabel; align?: 'right'; unit?: ReportUnit }[]
      rows: Record<string, unknown>[]
    }

export interface AppReportList {
  supported: boolean
  error?: string
  reports?: { key: string; title: AppLabel; filters?: { days?: number[]; platform?: string[] } }[]
}

export interface AppActionsSetup {
  url: string
  configured: boolean
  /** Only right after it was created or rotated. */
  secret?: string
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  pages: number
  per_page: number
}

export interface AudienceBucket {
  key: string
  users: number
  active: number
  pro: number
}

export interface AudienceStats {
  total: number
  active: number
  active_30d: number
  new_30d: number
  pro: number
  deleted: number
  blocked: number
  active_window_days: number
  platform: AudienceBucket[]
  country: AudienceBucket[]
  provider: AudienceBucket[]
  versions: { platform: string; users: number; versions: { version: string; users: number }[] }[]
  daily: { day: string; signups: number; active: number }[]
}

export interface DeletedUsers {
  total: number
  last_30_days: number
  by_reason: Record<string, number>
  /** self | admin | merge */
  by_source: Record<string, number>
  by_admin: { name: string; count: number }[]
  items: {
    id: number
    application: string
    platform: string
    first_seen_at: string
    deleted_at: string
    reason: string
    note: string
    was_premium: boolean
    source: string
    deleted_source: 'self' | 'admin' | 'merge'
    /** ios | android | web | page | admin | devpulse | '' */
    via: string
    deleted_by: string
  }[]
}

export interface PremiumData {
  total_users: number
  premium_count: number
  non_premium: number
  /** Paying store subscribers ÷ users (trials and granted access are not counted). */
  conversion: number | null
  paying_count: number
  /** Everyone with premium access (store + trial + granted) ÷ users. */
  premium_share: number | null
  breakdown: { store: number; grant: number; trial: number }
  expiring_7d: number
  users: AppUser[]
}

export interface SourceRow {
  source: string
  users: number
  active: number
  premium: number
  returning: number
  conversion: number | null
  retention: number | null
  avg_sessions: number
}

export interface SourcesData {
  days: number
  rows: SourceRow[]
  total: number
  campaigns: { source: string; campaign: string; users: number }[]
  events: { name: string; count: number }[]
}

export type FeedbackStatus = 'new' | 'in_progress' | 'resolved'

export interface FeedbackItem {
  id: number
  application: string
  user_id: number | null
  user: string
  email: string
  category: 'bug' | 'idea' | 'question' | 'praise' | 'other'
  message: string
  rating: number | null
  status: FeedbackStatus
  platform: string
  app_version: string
  created_at: string
  /** Identical submissions from the same person, grouped: every id, how many, and the first. */
  ids: number[]
  count: number
  first_at: string
}

/** Feedback from the app's own backend (admin connector), grouped like its admin panel. */
export interface AppFeedbackGroup {
  id: number
  ids: number[]
  count: number
  user: string
  user_id: number | null
  email: string
  category: string
  message: string
  status: string
  created_at: string
  first_at: string
  screenshots: string[]
}

export interface AppFeedback {
  supported: boolean
  error?: string
  counts?: Record<string, number>
  items?: AppFeedbackGroup[]
  statuses?: string[]
  categories?: string[]
}

/** One app's connector feedback in the "All apps" list. */
export interface ConnectedFeedbackApp {
  id: number
  name: string
  error?: string
  counts: Record<string, number>
  items: AppFeedbackGroup[]
}

export interface FeedbackData {
  counts: Record<FeedbackStatus, number>
  average_rating: number | null
  ratings: number
  items: FeedbackItem[]
}

export interface CrashGroup {
  id: number
  application: string
  title: string
  platform: string
  last_version: string
  occurrences: number
  users_affected: number
  first_seen_at: string
  last_seen_at: string
  resolved: boolean
  resolved_at: string | null
}

export interface CrashesData {
  open: number
  resolved: number
  crashes_30d: number
  daily: { day: string; count: number }[]
  items: CrashGroup[]
}

export interface CrashDetail extends CrashGroup {
  versions: { version: string; count: number }[]
  events: {
    id: number
    message: string
    stack_trace: string
    platform: string
    app_version: string
    device: string
    at: string
    user_id: number | null
    user: string
  }[]
}

export type LogLevel = 'debug' | 'info' | 'warning' | 'error' | 'critical'

export interface LogItem {
  id: number
  application: string
  level: LogLevel
  message: string
  context: string
  data: Record<string, unknown>
  platform: string
  app_version: string
  user_id: number | null
  user: string
  /** Only in an app's own log (admin connector). */
  email?: string
  at: string
}

export interface LogsData {
  counts: Partial<Record<LogLevel, number>>
  items: LogItem[]
  has_more: boolean
}

/** The log an app keeps on its own server, read through its admin connector. */
export type AppLogsData = ({ supported: true } & LogsData) | { supported: false }

export type PushTarget = 'all' | 'premium' | 'free' | 'trial' | 'expiring' | 'never_pro' | 'inactive' | 'user'

export interface PushCampaign {
  id: number
  application_id: number
  application: string
  title: string
  body: string
  target: PushTarget
  recipients: number
  delivered: number
  failed: number
  status: 'sending' | 'sent' | 'failed' | 'demo'
  error: string | null
  sent_by: string
  created_at: string
  is_demo: boolean
}

export interface SdkSettings {
  ingest_key: string
  endpoint: string
  push_configured: boolean
  push_project: string | null
  users: number
  last_seen_at: string | null
}

// Super admin (operator of the installation)
export interface AdminOverview {
  users: number
  users_new_7d: number
  users_new_30d: number
  users_active_7d: number
  users_disabled: number
  workspaces: number
  workspaces_pro: number
  workspaces_live: number
  applications: number
  sdk_users: number
  default_plan: string
  signups: { day: string; count: number }[]
}

export interface AdminOwner {
  id: number
  name: string
  email: string
  is_active: boolean
  last_login_at: string | null
}

export interface AdminWorkspace {
  id: number
  name: string
  created_at: string
  owner: AdminOwner | null
  plan: 'free' | 'pro'
  plan_until: string | null
  effective_plan: 'free' | 'pro'
  has_subscription: boolean
  members: number
  applications: number
  live_integrations: string[]
  sdk_users: number
  last_active_at: string | null
}

export interface TrackedLinkInput {
  application_id: number
  name: string
  source: string
  campaign: string
  ios_url: string
  android_url: string
  web_url: string
}

export interface TrackedLink extends TrackedLinkInput {
  id: number
  slug: string
  path: string
  application_name: string
  clicks: number
  users: number
  created_at: string
}
