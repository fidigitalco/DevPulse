/**
 * DevPulse SDK for JavaScript and TypeScript (browsers, React Native, Node 18+).
 *
 * Copy this file into your app. It has no dependencies: it uses fetch and batches events and
 * logs, flushing every few seconds and when the page is hidden. Every method is safe to call
 * before identify() — data is then sent without a user.
 *
 *   const devpulse = new DevPulse({ endpoint: 'https://your-devpulse.example.com/api/ingest/v1', key: 'dpk_…' })
 *   devpulse.identify('user-123', { email: 'a@b.c', premium: { active: true, source: 'store', until: expiresAt } })
 *   devpulse.identify('user-123', { premium: DevPulse.trial(3) })   // 3-day free trial, ends by itself
 *   devpulse.setInstallReferrer(referrer)  // Android: Play Install Referrer, before the first identify
 *   devpulse.track('session_start')
 *   devpulse.log('error', 'Upload failed', { context: 'upload', data: { status: 500 } })
 *   devpulse.crash(error)
 *   devpulse.feedback('The app freezes', { category: 'bug', rating: 2 })
 *
 * The ingest key only allows adding data to its application, so it is safe to ship in the app.
 */

export type Platform = 'ios' | 'android' | 'web'
export type Level = 'debug' | 'info' | 'warning' | 'error'

export interface DevPulseOptions {
  endpoint: string
  key: string
  platform?: Platform
  appVersion?: string
  device?: string
  /** Milliseconds between automatic flushes of queued events and logs. */
  flushInterval?: number
  /** Catch uncaught errors and unhandled promise rejections in browsers. */
  captureErrors?: boolean
}

export interface IdentifyTraits {
  email?: string
  name?: string
  auth_provider?: string
  country?: string
  language?: string
  source?: string
  campaign?: string
  /**
   * Premium status. Send `until` (ISO time the access ends) whenever there is one: DevPulse then
   * stops counting the user as premium at that moment by itself, also when the app is not opened
   * again. Without `until` the user stays premium until the app sends `active: false`.
   */
  premium?: Premium
  properties?: Record<string, unknown>
}

export interface Premium {
  active: boolean
  source?: 'store' | 'grant' | 'trial'
  until?: string | Date
}

type Json = Record<string, unknown>

export class DevPulse {
  private opts: Required<Omit<DevPulseOptions, 'device'>> & { device: string }
  private userId: string | undefined
  private events: Json[] = []
  private logs: Json[] = []
  private timer: ReturnType<typeof setInterval> | undefined
  private install: { source?: string; campaign?: string } = {}
  private warnedNoUntil = false

  /** Premium for a free trial of `days` days from now (or from `start`); it ends without another call. */
  static trial(days: number, start: Date = new Date()): Premium {
    return { active: true, source: 'trial', until: new Date(start.getTime() + days * 86_400_000).toISOString() }
  }

  /**
   * Where an Android install came from: the Play Install Referrer string
   * (`utm_source=instagram&utm_campaign=spring&utm_content=ab12cd`). DevPulse tracked links put it
   * there. Call it once on first launch, before identify(); the next identify() sends it as the
   * user's source and campaign unless you pass your own. More precise than DevPulse's own
   * click matching, which can miss users who switch networks.
   */
  setInstallReferrer(referrer: string | null | undefined): void {
    if (!referrer) return
    const params = new URLSearchParams(referrer.replace(/^\?/, ''))
    const source = params.get('utm_source')?.trim()
    // Google fills in "google-play" / "(not set)" for installs that did not come through a link.
    if (!source || source === 'google-play' || source === '(not set)') return
    this.install = { source, campaign: params.get('utm_campaign')?.trim() || undefined }
  }

  constructor(options: DevPulseOptions) {
    this.opts = {
      platform: 'web',
      appVersion: '',
      device: typeof navigator !== 'undefined' ? navigator.userAgent.slice(0, 120) : '',
      flushInterval: 5000,
      captureErrors: true,
      ...options,
      endpoint: options.endpoint.replace(/\/$/, ''),
    }
    this.timer = setInterval(() => void this.flush(), this.opts.flushInterval)
    if (typeof window !== 'undefined' && typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', () => {
        if (document.visibilityState === 'hidden') void this.flush()
      })
      if (this.opts.captureErrors) {
        window.addEventListener('error', (e) => this.crash(e.error ?? e.message))
        window.addEventListener('unhandledrejection', (e) => this.crash(e.reason))
      }
    }
  }

  private context(): Json {
    return {
      user_id: this.userId,
      platform: this.opts.platform,
      app_version: this.opts.appVersion,
      device: this.opts.device,
    }
  }

  private async send(path: string, body: Json): Promise<void> {
    try {
      await fetch(`${this.opts.endpoint}${path}`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', 'X-DevPulse-Key': this.opts.key },
        body: JSON.stringify({ ...this.context(), ...body }),
        keepalive: true,
      })
    } catch {
      // Analytics must never break the app; data is dropped when offline.
    }
  }

  /** Who is using the app. Call on sign-in and whenever traits change (e.g. premium status). */
  identify(userId: string, traits: IdentifyTraits = {}): Promise<void> {
    this.userId = userId
    const body: Json = { user_id: userId, ...traits }
    if (!traits.source && this.install.source) {
      body.source = this.install.source
      if (!traits.campaign && this.install.campaign) body.campaign = this.install.campaign
    }
    const premium = traits.premium
    if (premium) {
      const until = premium.until instanceof Date ? premium.until.toISOString() : premium.until
      body.premium = { ...premium, until }
      if (premium.active && !until && premium.source === 'trial' && !this.warnedNoUntil) {
        this.warnedNoUntil = true
        console.warn('[DevPulse] Trial premium without `until`: the user stays premium until you send active: false. Use DevPulse.trial(days).')
      }
    }
    return this.send('/identify', body)
  }

  /** Forget the user (on sign-out). */
  reset(): void {
    void this.flush()
    this.userId = undefined
  }

  /** Record an event. `session_start` also counts a session for the user. */
  track(name: string, properties: Json = {}): void {
    this.events.push({ name, properties, ts: new Date().toISOString() })
    if (this.events.length >= 100) void this.flush()
  }

  log(level: Level, message: string, extra: { context?: string; data?: Json } = {}): void {
    this.logs.push({ level, message: message.slice(0, 4000), context: extra.context ?? '', data: extra.data ?? {}, ts: new Date().toISOString() })
    if (this.logs.length >= 100) void this.flush()
  }

  crash(error: unknown): Promise<void> {
    const err = error instanceof Error ? error : new Error(String(error))
    return this.send('/crash', {
      message: `${err.name}: ${err.message}`.slice(0, 4000),
      stack_trace: (err.stack ?? '').slice(0, 32000),
      ts: new Date().toISOString(),
    })
  }

  feedback(
    message: string,
    extra: { category?: 'bug' | 'idea' | 'question' | 'praise' | 'other'; email?: string; rating?: 1 | 2 | 3 | 4 | 5 } = {},
  ): Promise<void> {
    return this.send('/feedback', { message, ...extra })
  }

  /** Register a Firebase Cloud Messaging token so the app can receive DevPulse notifications. */
  registerPushToken(token: string): Promise<void> {
    if (!this.userId) return Promise.resolve()
    return this.send('/push-token', { token })
  }

  /** The user deleted their account: DevPulse erases their personal data. */
  deleteUser(reason = '', note = ''): Promise<void> {
    if (!this.userId) return Promise.resolve()
    const userId = this.userId
    this.userId = undefined
    return this.send('/delete-user', { user_id: userId, reason, note })
  }

  async flush(): Promise<void> {
    const events = this.events.splice(0, 100)
    const logs = this.logs.splice(0, 100)
    await Promise.all([
      events.length ? this.send('/events', { events }) : undefined,
      logs.length ? this.send('/logs', { logs }) : undefined,
    ])
  }

  close(): Promise<void> {
    if (this.timer) clearInterval(this.timer)
    return this.flush()
  }
}
