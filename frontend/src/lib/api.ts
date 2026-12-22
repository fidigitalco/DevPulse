import type {
  AdCampaign,
  AdminOverview,
  AdminOwner,
  AdminWorkspace,
  AnalyticsResponse,
  AppUser,
  AppUserProfile,
  AppActionsSetup,
  AppProfileResponse,
  AppCampaign,
  AppCampaignInput,
  AppCampaigns,
  AppFeedback,
  ConnectedFeedbackApp,
  AppReportList,
  ReportSection,
  UserActionName,
  AudienceStats,
  CrashDetail,
  CrashesData,
  DeletedUsers,
  FeedbackData,
  FeedbackStatus,
  LogsData,
  ManualSpendInput,
  MessageChannel,
  ChannelKind,
  ReviewsData,
  SpendImportResult,
  StoreReview,
  AppLogsData,
  Page,
  PlanInfo,
  BillingInvoice,
  BillingSubscription,
  PlanPrice,
  BillingInterval,
  PremiumData,
  PushCampaign,
  PushTarget,
  SdkSettings,
  SourcesData,
  TrackedLink,
  TrackedLinkInput,
  AppNotification,
  Application,
  ApplicationInput,
  AuthPayload,
  AuthProviders,
  Granularity,
  InsightsResponse,
  Integration,
  Preset,
  SettingsPayload,
  User,
  Workspace,
} from './types'

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? ''

export class ApiError extends Error {
  readonly status: number
  /** A machine-readable reason some endpoints add ({"detail": {"message", "code"}}). */
  readonly code: string
  constructor(status: number, message: string, code = '') {
    super(message)
    this.status = status
    this.code = code
  }
}

function codeFrom(body: unknown): string {
  const detail = body && typeof body === 'object' ? (body as { detail?: unknown }).detail : undefined
  return detail && typeof detail === 'object' && !Array.isArray(detail) ? String((detail as { code?: unknown }).code ?? '') : ''
}

function messageFrom(body: unknown, fallback: string): string {
  if (body && typeof body === 'object' && 'detail' in body) {
    const detail = (body as { detail: unknown }).detail
    if (typeof detail === 'string') return detail
    if (detail && typeof detail === 'object' && !Array.isArray(detail) && 'message' in detail) return String((detail as { message: unknown }).message)
    if (Array.isArray(detail) && detail.length) {
      return detail
        .map((d: { loc?: (string | number)[]; msg?: string }) => {
          const field = d.loc?.filter((l) => l !== 'body').join('.')
          return field ? `${field}: ${d.msg}` : d.msg
        })
        .join('; ')
    }
  }
  return fallback
}

export const UNREACHABLE = 'Cannot reach the DevPulse API. Start the backend (uvicorn) and try again.'

/** Dispatched on window when the API answers 401: the session is missing, expired or revoked. */
export const UNAUTHORIZED_EVENT = 'devpulse:unauthorized'

/** Waits between attempts: together they cover the few seconds the server needs to restart. */
const RETRY_DELAYS = [1000, 2000, 4000]

/** Reads are retried while the server is unreachable (a deploy, a network blip); writes never are. */
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const read = !init?.method || init.method === 'GET'
  for (let attempt = 0; ; attempt++) {
    try {
      return await requestOnce<T>(path, init)
    } catch (e) {
      const unreachable = e instanceof ApiError && e.status === 0
      if (!read || !unreachable || attempt >= RETRY_DELAYS.length) throw e
      await new Promise((resolve) => setTimeout(resolve, RETRY_DELAYS[attempt]))
    }
  }
}

async function requestOnce<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      ...init,
      // The session lives in an HttpOnly cookie; 'include' also sends it when the API is on another origin.
      credentials: 'include',
      headers: { 'Content-Type': 'application/json', ...(init?.headers ?? {}) },
    })
  } catch {
    throw new ApiError(0, UNREACHABLE)
  }
  if (res.status === 204) return undefined as T
  const body = await res.json().catch(() => null)
  // The Vite dev proxy answers 500/502/503/504 with no JSON body when FastAPI isn't running.
  if (!res.ok && body === null && res.status >= 500) throw new ApiError(0, UNREACHABLE)
  if (res.status === 401 && !path.startsWith('/api/auth/login')) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT))
  }
  if (!res.ok) throw new ApiError(res.status, messageFrom(body, `Request failed (${res.status})`), codeFrom(body))
  return body as T
}

export interface PeriodQuery {
  preset: Preset
  start?: string
  end?: string
  granularity?: Granularity
  appId?: number | null
}

function qs(q: PeriodQuery): string {
  const p = new URLSearchParams({ preset: q.preset })
  if (q.preset === 'custom') {
    if (q.start) p.set('start', q.start)
    if (q.end) p.set('end', q.end)
  }
  if (q.granularity) p.set('granularity', q.granularity)
  if (q.appId) p.set('app_id', String(q.appId))
  return p.toString()
}

const json = (body: unknown): RequestInit => ({ body: JSON.stringify(body) })

/** Query string from an object, skipping empty values. */
function params(q: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(q)) if (v !== null && v !== undefined && v !== '') p.set(k, String(v))
  return p.toString()
}

export const api = {
  auth: {
    me: () => request<AuthPayload>('/api/auth/me'),
    providers: () => request<AuthProviders>('/api/auth/providers'),
    login: (email: string, password: string) =>
      request<AuthPayload>('/api/auth/login', { method: 'POST', ...json({ email, password }) }),
    register: (name: string, email: string, password: string) =>
      request<AuthPayload>('/api/auth/register', { method: 'POST', ...json({ name, email, password }) }),
    logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
    forgotPassword: (email: string) => request<{ ok: boolean }>('/api/auth/forgot-password', { method: 'POST', ...json({ email }) }),
    resetPassword: (token: string, password: string) =>
      request<void>('/api/auth/reset-password', { method: 'POST', ...json({ token, password }) }),
    verifyEmail: (token: string) => request<void>('/api/auth/verify-email', { method: 'POST', ...json({ token }) }),
    resendVerification: () => request<{ ok: boolean }>('/api/auth/resend-verification', { method: 'POST' }),
    changePassword: (current: string, password: string) =>
      request<void>('/api/auth/change-password', { method: 'POST', ...json({ current_password: current, password }) }),
    deleteAccount: (password: string) => request<void>('/api/auth/delete-account', { method: 'POST', ...json({ password }) }),
  },
  settings: () => request<SettingsPayload>('/api/settings'),
  updateMe: (patch: Partial<Omit<User, 'id'>>) => request<User>('/api/me', { method: 'PATCH', ...json(patch) }),
  updateWorkspace: (patch: Partial<Omit<Workspace, 'id'>>) =>
    request<Workspace>('/api/workspace', { method: 'PATCH', ...json(patch) }),

  applications: () => request<Application[]>('/api/applications'),
  application: (id: number) => request<Application>(`/api/applications/${id}`),
  createApplication: (body: ApplicationInput) =>
    request<Application>('/api/applications', { method: 'POST', ...json(body) }),
  updateApplication: (id: number, body: Partial<ApplicationInput>) =>
    request<Application>(`/api/applications/${id}`, { method: 'PATCH', ...json(body) }),
  deleteApplication: (id: number) => request<void>(`/api/applications/${id}`, { method: 'DELETE' }),

  integrations: () => request<Integration[]>('/api/integrations'),
  enableDemo: (provider: string) =>
    request<Integration>(`/api/integrations/${provider}/demo`, { method: 'POST' }),
  disconnect: (provider: string) =>
    request<Integration>(`/api/integrations/${provider}/disconnect`, { method: 'POST' }),
  sync: (provider: string) => request<Integration>(`/api/integrations/${provider}/sync`, { method: 'POST' }),
  // Credentials go to the backend once; responses never contain secrets.
  connect: (provider: string, credentials: Record<string, string>) =>
    request<Integration>(`/api/integrations/${provider}/connect`, { method: 'POST', ...json({ credentials }) }),
  oauthStart: (provider: string) =>
    request<{ url: string }>(`/api/integrations/${provider}/oauth/start?${params({ origin: window.location.origin })}`),
  relink: (provider: string, linkId: number, applicationId: number) =>
    request<Integration>(`/api/integrations/${provider}/links/${linkId}`, {
      method: 'PATCH',
      ...json({ application_id: applicationId }),
    }),

  dashboard: (q: PeriodQuery) => request<AnalyticsResponse>(`/api/analytics/dashboard?${qs(q)}`),
  revenue: (q: PeriodQuery) => request<AnalyticsResponse>(`/api/analytics/revenue?${qs(q)}`),
  subscriptions: (q: PeriodQuery) => request<AnalyticsResponse>(`/api/analytics/subscriptions?${qs(q)}`),
  advertising: (q: PeriodQuery) => request<AnalyticsResponse>(`/api/analytics/advertising?${qs(q)}`),
  adSpend: (q: PeriodQuery) => request<AnalyticsResponse>(`/api/analytics/ad-spend?${qs(q)}`),
  assignCampaign: (id: number, applicationId: number | null) =>
    request<AdCampaign>(`/api/ad-spend/campaigns/${id}`, { method: 'PATCH', ...json({ application_id: applicationId }) }),
  deleteCampaign: (id: number) => request<void>(`/api/ad-spend/campaigns/${id}`, { method: 'DELETE' }),
  addSpend: (body: ManualSpendInput) => request<AdCampaign>('/api/ad-spend/manual', { method: 'POST', ...json(body) }),
  importSpend: (body: { csv: string; channel: string; application_id: number | null; currency: string }) =>
    request<SpendImportResult>('/api/ad-spend/import', { method: 'POST', ...json(body) }),
  reviews: (q: { appId: number | null; rating?: string; store?: string; unanswered?: boolean; offset?: number }) =>
    request<ReviewsData>(
      `/api/reviews?${params({ app_id: q.appId, rating: q.rating, store: q.store, unanswered: q.unanswered || null, offset: q.offset })}`,
    ),
  replyToReview: (id: number, text: string) =>
    request<StoreReview>(`/api/reviews/${id}/reply`, { method: 'POST', ...json({ text }) }),
  channels: () => request<MessageChannel[]>('/api/channels'),
  addChannel: (kind: ChannelKind, secret: string) =>
    request<MessageChannel>('/api/channels', { method: 'POST', ...json({ kind, secret }) }),
  confirmChannel: (id: number) => request<MessageChannel>(`/api/channels/${id}/confirm`, { method: 'POST' }),
  testChannel: (id: number) => request<MessageChannel>(`/api/channels/${id}/test`, { method: 'POST' }),
  updateChannel: (id: number, patch: Partial<Pick<MessageChannel, 'daily_report' | 'alerts' | 'report_hour'>>) =>
    request<MessageChannel>(`/api/channels/${id}`, { method: 'PATCH', ...json(patch) }),
  deleteChannel: (id: number) => request<void>(`/api/channels/${id}`, { method: 'DELETE' }),
  applicationAnalytics: (id: number, q: PeriodQuery) =>
    request<AnalyticsResponse>(`/api/analytics/applications/${id}?${qs({ ...q, appId: null })}`),
  insights: (q: PeriodQuery & { lang?: string }) =>
    request<InsightsResponse>(`/api/analytics/insights?${qs(q)}&lang=${encodeURIComponent(q.lang ?? 'en')}`),

  notifications: () => request<AppNotification[]>('/api/notifications'),
  markRead: (id: number) => request<AppNotification>(`/api/notifications/${id}/read`, { method: 'POST' }),
  markAllRead: () => request<void>('/api/notifications/read-all', { method: 'POST' }),
  testEmail: () => request<{ sent_to: string }>('/api/notifications/test-email', { method: 'POST' }),
  refreshFx: () => request<{ days: number; latest: string | null }>('/api/fx/refresh', { method: 'POST' }),

  // ----------------------------------------------------------- audience (Pro modules)
  audienceUsers: (q: Record<string, string | number | boolean | null | undefined>) =>
    request<Page<AppUser>>(`/api/audience/users?${params(q)}`),
  audienceStats: (appId: number | null) => request<AudienceStats>(`/api/audience/stats?${params({ app_id: appId })}`),
  audienceUser: (id: number) => request<AppUserProfile>(`/api/audience/users/${id}`),
  eraseAudienceUser: (id: number) => request<void>(`/api/audience/users/${id}`, { method: 'DELETE' }),
  userAction: (id: number, action: UserActionName, params: Record<string, unknown> = {}) =>
    request<{ ok: boolean; deleted: boolean }>(`/api/audience/users/${id}/actions`, { method: 'POST', ...json({ action, params }) }),
  appActions: (appId: number) => request<AppActionsSetup>(`/api/applications/${appId}/actions`),
  setAppActions: (appId: number, url: string, secret?: string) =>
    request<AppActionsSetup>(`/api/applications/${appId}/actions`, { method: 'PUT', ...json(secret ? { url, secret } : { url }) }),
  appCampaigns: (appId: number) => request<AppCampaigns>(`/api/push/app/${appId}`),
  sendAppCampaign: (appId: number, body: AppCampaignInput) =>
    request<AppCampaign>(`/api/push/app/${appId}/campaigns`, { method: 'POST', ...json(body) }),
  translateAppCampaign: (appId: number, title: string, body: string) =>
    request<{ translations: Record<string, { title: string; body: string }> }>(`/api/push/app/${appId}/translate`, {
      method: 'POST',
      ...json({ title, body }),
    }),
  deleteAppCampaign: (appId: number, id: number) => request<void>(`/api/push/app/${appId}/campaigns/${id}`, { method: 'DELETE' }),
  appReports: (appId: number) => request<AppReportList>(`/api/reports/app/${appId}`),
  appReport: (appId: number, key: string, q: { days?: string; platform?: string }) =>
    request<{ key: string; sections: ReportSection[] }>(`/api/reports/app/${appId}/${key}?${params(q)}`),
  appProfile: (userId: number) => request<AppProfileResponse>(`/api/audience/users/${userId}/app-profile`),
  rotateAppActions: (appId: number) => request<AppActionsSetup>(`/api/applications/${appId}/actions/rotate`, { method: 'POST' }),
  removeAppActions: (appId: number) => request<void>(`/api/applications/${appId}/actions`, { method: 'DELETE' }),
  testAppActions: (appId: number) =>
    request<{ ok: boolean; error?: string; app?: string }>(`/api/applications/${appId}/actions/test`, { method: 'POST' }),
  deletedUsers: (appId: number | null) => request<DeletedUsers>(`/api/audience/deleted?${params({ app_id: appId })}`),
  premium: (appId: number | null) => request<PremiumData>(`/api/audience/premium?${params({ app_id: appId })}`),
  sources: (appId: number | null, days: number) =>
    request<SourcesData>(`/api/audience/sources?${params({ app_id: appId, days })}`),
  links: (appId: number | null) => request<TrackedLink[]>(`/api/links?${params({ app_id: appId })}`),
  createLink: (body: TrackedLinkInput) => request<TrackedLink>('/api/links', { method: 'POST', ...json(body) }),
  deleteLink: (id: number) => request<void>(`/api/links/${id}`, { method: 'DELETE' }),
  feedback: (q: { appId: number | null; status?: string; category?: string }) =>
    request<FeedbackData>(`/api/feedback?${params({ app_id: q.appId, status: q.status, category: q.category })}`),
  updateFeedback: (id: number, status: FeedbackStatus) =>
    request<{ id: number; status: FeedbackStatus }>(`/api/feedback/${id}`, { method: 'PATCH', ...json({ status }) }),
  deleteFeedback: (id: number) => request<void>(`/api/feedback/${id}`, { method: 'DELETE' }),
  bulkFeedback: (ids: number[], status?: FeedbackStatus) =>
    request<{ updated?: number; deleted?: number }>('/api/feedback/bulk', { method: 'POST', ...json(status ? { ids, status } : { ids }) }),
  feedbackBadge: () =>
    request<{ new: number; own: number; apps: { id: number; name: string; new: number }[] }>('/api/feedback/badge'),
  connectedFeedback: (status: string, category: string) =>
    request<{ apps: ConnectedFeedbackApp[] }>(`/api/feedback/connected?${params({ status, category })}`),
  appFeedback: (appId: number, status: string, category: string) =>
    request<AppFeedback>(`/api/feedback/app/${appId}?${params({ status, category })}`),
  appFeedbackStatus: (appId: number, ids: number[], status: string) =>
    request<{ updated: number }>(`/api/feedback/app/${appId}/bulk`, { method: 'POST', ...json({ ids, status }) }),
  appFeedbackDelete: (appId: number, ids: number[]) =>
    request<{ deleted: number }>(`/api/feedback/app/${appId}/delete`, { method: 'POST', ...json({ ids }) }),
  crashes: (appId: number | null, status: 'open' | 'resolved' | 'all') =>
    request<CrashesData>(`/api/crashes?${params({ app_id: appId, status })}`),
  crash: (id: number) => request<CrashDetail>(`/api/crashes/${id}`),
  resolveCrash: (id: number, resolved: boolean) =>
    request<{ id: number; resolved: boolean }>(`/api/crashes/${id}`, { method: 'PATCH', ...json({ resolved }) }),
  deleteCrash: (id: number) => request<void>(`/api/crashes/${id}`, { method: 'DELETE' }),
  logs: (q: { appId: number | null; level?: string; q?: string; beforeId?: number }) =>
    request<LogsData>(`/api/logs?${params({ app_id: q.appId, level: q.level, q: q.q, before_id: q.beforeId })}`),
  appLogs: (appId: number, q: { level?: string; q?: string; beforeId?: number }) =>
    request<AppLogsData>(`/api/logs/app/${appId}?${params({ level: q.level, q: q.q, before_id: q.beforeId })}`),
  deleteAppLog: (appId: number, id: number) => request<void>(`/api/logs/app/${appId}/${id}`, { method: 'DELETE' }),
  clearAppLogs: (appId: number, level?: string) =>
    request<{ deleted: number }>(`/api/logs/app/${appId}?${params({ level })}`, { method: 'DELETE' }),
  deleteLog: (id: number) => request<void>(`/api/logs/${id}`, { method: 'DELETE' }),
  clearLogs: (appId: number | null, level?: string) =>
    request<{ deleted: number }>(`/api/logs?${params({ app_id: appId, level })}`, { method: 'DELETE' }),
  pushCampaigns: (appId: number | null) => request<PushCampaign[]>(`/api/push/campaigns?${params({ app_id: appId })}`),
  pushAudience: (applicationId: number, target: PushTarget, userId?: number | null) =>
    request<{ users: number; devices: number; push_configured: boolean }>(
      `/api/push/audience?${params({ application_id: applicationId, target, user_id: userId })}`,
    ),
  sendPush: (body: { application_id: number; title: string; body: string; target: PushTarget; user_id?: number | null }) =>
    request<PushCampaign>('/api/push/campaigns', { method: 'POST', ...json(body) }),
  sdk: (appId: number) => request<SdkSettings>(`/api/applications/${appId}/sdk`),
  rotateSdkKey: (appId: number) => request<SdkSettings>(`/api/applications/${appId}/sdk/rotate`, { method: 'POST' }),
  setPushCredential: (appId: number, serviceAccountJson: string) =>
    request<SdkSettings>(`/api/applications/${appId}/push`, {
      method: 'PUT',
      ...json({ service_account_json: serviceAccountJson }),
    }),
  clearPushCredential: (appId: number) => request<SdkSettings>(`/api/applications/${appId}/push`, { method: 'DELETE' }),

  billing: () => request<PlanInfo>('/api/billing'),
  planPrices: () => request<PlanPrice[]>('/api/billing/prices'),
  checkout: (interval: BillingInterval) =>
    request<{ url: string }>('/api/billing/checkout', { method: 'POST', body: JSON.stringify({ interval }) }),
  billingPortal: () => request<{ url: string }>('/api/billing/portal', { method: 'POST' }),
  billingSubscription: () =>
    request<{ subscription: BillingSubscription | null; invoices: BillingInvoice[] }>('/api/billing/subscription'),
  billingCancel: () => request<{ subscription: BillingSubscription }>('/api/billing/cancel', { method: 'POST' }),
  billingResume: () => request<{ subscription: BillingSubscription }>('/api/billing/resume', { method: 'POST' }),

  admin: {
    overview: () => request<AdminOverview>('/api/admin/overview'),
    workspaces: (q: { q?: string; plan?: '' | 'free' | 'pro' }) => request<AdminWorkspace[]>(`/api/admin/workspaces?${params(q)}`),
    setPlan: (id: number, plan: 'free' | 'pro', until: string | null) =>
      request<AdminWorkspace>(`/api/admin/workspaces/${id}/plan`, { method: 'PATCH', ...json({ plan, until }) }),
    setUserActive: (id: number, isActive: boolean) =>
      request<AdminOwner>(`/api/admin/users/${id}`, { method: 'PATCH', ...json({ is_active: isActive }) }),
  },
  resetDemo: () => request<void>('/api/demo/reset', { method: 'POST' }),
  clearDemo: () => request<void>('/api/demo/clear', { method: 'POST' }),
}
