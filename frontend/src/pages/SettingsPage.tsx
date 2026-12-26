import { clsx } from 'clsx'
import {
  Bell,
  Building2,
  Languages,
  LogOut,
  Mail,
  Monitor,
  Moon,
  Palette,
  Send,
  RefreshCw,
  RotateCcw,
  Sparkles,
  Sun,
  Trash2,
  User as UserIcon,
  UserCog,
} from 'lucide-react'
import { useState, type FormEvent, type ReactNode } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ChannelsCard } from '@/components/ChannelsCard'
import { ChangePasswordCard, DeleteAccountCard } from '@/components/AccountCards'
import { PlanTab } from '@/components/audience/PlanTab'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input, Select, Toggle } from '@/components/ui/Field'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { useAuth } from '@/context/AuthContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'
import type { MessageKey } from '@/i18n/locales/en'
import { desktopPermission, playChime, requestDesktop, type DesktopPermission } from '@/lib/alerts'
import { api, ApiError } from '@/lib/api'
import { formatDate } from '@/lib/format'
import { openTelegramSupport, TELEGRAM_SUPPORT_URL } from '@/lib/support'
import { applyTheme } from '@/lib/theme'
import type { NotificationPrefs, SettingsPayload, Theme } from '@/lib/types'

const TABS = [
  { id: 'profile', label: 'set.tab.profile', icon: UserIcon },
  { id: 'workspace', label: 'set.tab.workspace', icon: Building2 },
  { id: 'preferences', label: 'set.tab.preferences', icon: Palette },
  { id: 'notifications', label: 'set.tab.notifications', icon: Bell },
  { id: 'plan', label: 'set.tab.plan', icon: Sparkles },
  { id: 'account', label: 'set.tab.account', icon: UserCog },
] as const
type TabId = (typeof TABS)[number]['id']

export default function SettingsPage() {
  const { settings, settingsError, reloadSettings } = useWorkspace()
  const [params, setParams] = useSearchParams()
  const tab = (TABS.find((x) => x.id === params.get('tab'))?.id ?? 'profile') as TabId
  const { t } = useT()

  return (
    <>
      <PageHeader title={t('set.title')} description={t('set.desc')} />
      <div className="grid gap-6 lg:grid-cols-[200px_1fr]">
        <nav aria-label={t('set.sections')} className="scrollbar-thin -mx-1 flex gap-1 overflow-x-auto px-1 lg:mx-0 lg:flex-col lg:px-0">
          {TABS.map((x) => (
            <button
              key={x.id}
              type="button"
              onClick={() => setParams({ tab: x.id }, { replace: true })}
              aria-current={tab === x.id ? 'page' : undefined}
              className={clsx(
                'flex h-8 shrink-0 items-center gap-2 rounded-md px-2.5 text-[13px] transition-colors',
                tab === x.id ? 'bg-surface-3 font-medium text-fg' : 'text-muted hover:bg-surface-2 hover:text-fg',
              )}
            >
              <x.icon className={clsx('h-4 w-4', tab === x.id ? 'text-accent' : 'text-subtle')} aria-hidden />
              {t(x.label)}
            </button>
          ))}
        </nav>
        <div className="min-w-0 max-w-2xl">
          {settingsError && !settings ? (
            <Card>
              <ErrorState error={settingsError} onRetry={() => void reloadSettings()} />
            </Card>
          ) : !settings ? (
            <Skeleton className="h-64 rounded-lg" />
          ) : (
            <>
              {tab === 'profile' && <ProfileTab key={settings.user.id} settings={settings} />}
              {tab === 'workspace' && <WorkspaceTab settings={settings} />}
              {tab === 'preferences' && <PreferencesTab settings={settings} />}
              {tab === 'notifications' && (
                <div className="space-y-4">
                  <NotificationsTab settings={settings} />
                  <ChannelsCard settings={settings} />
                </div>
              )}
              {tab === 'plan' && <PlanTab settings={settings} />}
              {tab === 'account' && <AccountTab />}
            </>
          )}
        </div>
      </div>
    </>
  )
}

function Section({ title, description, children, footer }: { title: string; description?: string; children: ReactNode; footer?: ReactNode }) {
  return (
    <Card>
      <CardHeader title={title} description={description} />
      <div className="p-4">{children}</div>
      {footer && <div className="flex items-center justify-end gap-3 border-t border-border px-4 py-3">{footer}</div>}
    </Card>
  )
}

function ProfileTab({ settings }: { settings: SettingsPayload }) {
  const { setUser } = useWorkspace()
  const toast = useToast()
  const [name, setName] = useState(settings.user.name)
  const [email, setEmail] = useState(settings.user.email)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const { t } = useT()
  const dirty = name !== settings.user.name || email !== settings.user.email
  const nameError = !name.trim() ? t('form.nameRequired') : null
  const emailError = !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) ? t('set.emailInvalid') : null

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (nameError || emailError) return
    setSaving(true)
    setError(null)
    try {
      setUser(await api.updateMe({ name: name.trim(), email: email.trim() }))
      toast(t('set.profileSaved'))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <Section
        title={t('set.profile')}
        description={t('set.profileDesc')}
        footer={
          <>
            {error && <span className="me-auto text-xs text-neg">{error}</span>}
            <Button type="submit" variant="primary" loading={saving} disabled={!dirty || !!nameError || !!emailError}>
              {t('set.saveProfile')}
            </Button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('set.fullName')} htmlFor="name" error={nameError}>
            <Input id="name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label={t('set.email')} htmlFor="email" error={email ? emailError : null}>
            <Input id="email" type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
        </div>
        {settings.features.email_links && <VerifyNote verified={!!settings.user.email_verified_at} />}
      </Section>
    </form>
  )
}

function VerifyNote({ verified }: { verified: boolean }) {
  const { t } = useT()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  if (verified) return <p className="mt-3 text-xs text-pos">{t('set.verified')}</p>
  return (
    <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-md border border-warn/25 bg-warn/5 p-3 text-xs text-muted">
      <p className="min-w-0 flex-1">{t('set.notVerified')}</p>
      <Button
        size="sm"
        loading={busy}
        onClick={async () => {
          setBusy(true)
          try {
            await api.auth.resendVerification()
            toast(t('set.verifySent'))
          } catch (e) {
            toast(e instanceof ApiError && e.status === 429 ? t('auth.tooManyMails') : (e as Error).message, 'error')
          } finally {
            setBusy(false)
          }
        }}
      >
        {t('set.resendVerify')}
      </Button>
    </div>
  )
}

const TIMEZONES = ['UTC', 'Europe/London', 'Europe/Berlin', 'Europe/Istanbul', 'Asia/Baku', 'Asia/Dubai', 'Asia/Tokyo', 'America/New_York', 'America/Los_Angeles', 'Australia/Sydney']

function WorkspaceTab({ settings }: { settings: SettingsPayload }) {
  const { setWorkspace } = useWorkspace()
  const toast = useToast()
  const ws = settings.workspace
  const [name, setName] = useState(ws.name)
  const [timezone, setTimezone] = useState(ws.timezone)
  const [weekStart, setWeekStart] = useState(ws.week_starts_on)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const dirty = name !== ws.name || timezone !== ws.timezone || weekStart !== ws.week_starts_on
  const { t } = useT()

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) return
    setSaving(true)
    setError(null)
    try {
      setWorkspace(await api.updateWorkspace({ name: name.trim(), timezone, week_starts_on: weekStart }))
      toast(t('set.workspaceSaved'))
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <form onSubmit={submit} noValidate>
      <Section
        title={t('set.workspace')}
        description={t('set.workspaceDesc')}
        footer={
          <>
            {error && <span className="me-auto text-xs text-neg">{error}</span>}
            <Button type="submit" variant="primary" loading={saving} disabled={!dirty || !name.trim()}>
              {t('set.saveWorkspace')}
            </Button>
          </>
        }
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('set.workspaceName')} htmlFor="ws-name" error={!name.trim() ? t('form.nameRequired') : null} className="sm:col-span-2">
            <Input id="ws-name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label={t('set.timezone')} htmlFor="tz" hint={t('set.timezoneHint')}>
            <Select id="tz" value={timezone} onChange={(e) => setTimezone(e.target.value)}>
              {[...new Set([...TIMEZONES, timezone])].map((z) => (
                <option key={z}>{z}</option>
              ))}
            </Select>
          </Field>
          <Field label={t('set.weekStart')} htmlFor="week" hint={t('set.weekStartHint')}>
            <Select id="week" value={weekStart} onChange={(e) => setWeekStart(e.target.value as 'monday' | 'sunday')}>
              <option value="monday">{t('set.monday')}</option>
              <option value="sunday">{t('set.sunday')}</option>
            </Select>
          </Field>
        </div>
      </Section>
    </form>
  )
}

function PreferencesTab({ settings }: { settings: SettingsPayload }) {
  const { setUser, setWorkspace, reloadSettings } = useWorkspace()
  const toast = useToast()
  const [savingTheme, setSavingTheme] = useState<Theme | null>(null)
  const { t, lang, languages, setLanguage } = useT()

  const setTheme = async (theme: Theme) => {
    const previous = settings.user.theme
    applyTheme(theme)
    setSavingTheme(theme)
    try {
      setUser(await api.updateMe({ theme }))
    } catch (e) {
      applyTheme(previous)
      toast((e as Error).message, 'error')
    } finally {
      setSavingTheme(null)
    }
  }

  const [refreshing, setRefreshing] = useState(false)
  const setCurrency = async (currency: string) => {
    try {
      setWorkspace(await api.updateWorkspace({ currency }))
      toast(t('set.currencySet', { code: currency }))
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  const themes: { id: Theme; label: MessageKey; icon: typeof Sun }[] = [
    { id: 'dark', label: 'set.theme.dark', icon: Moon },
    { id: 'light', label: 'set.theme.light', icon: Sun },
    { id: 'system', label: 'set.theme.system', icon: Monitor },
  ]

  return (
    <div className="space-y-4">
      <Section title={t('set.language')} description={t('set.languageDesc')}>
        <Field label={t('set.language')} htmlFor="language">
          <div className="relative">
            <Languages className="pointer-events-none absolute start-2.5 top-1/2 z-10 h-3.5 w-3.5 -translate-y-1/2 text-subtle" aria-hidden />
            <Select id="language" className="ps-8" value={lang.code} onChange={(e) => setLanguage(e.target.value)}>
              {languages.map((l) => (
                <option key={l.code} value={l.code} lang={l.code}>
                  {l.name}
                </option>
              ))}
            </Select>
          </div>
        </Field>
      </Section>
      <Section title={t('set.theme')} description={t('set.themeDesc')}>
        <div role="radiogroup" aria-label={t('set.theme')} className="grid grid-cols-3 gap-2">
          {themes.map((th) => {
            const active = settings.user.theme === th.id
            return (
              <button
                key={th.id}
                type="button"
                role="radio"
                aria-checked={active}
                disabled={!!savingTheme}
                onClick={() => setTheme(th.id)}
                className={clsx(
                  'flex flex-col items-center gap-2 rounded-md border px-3 py-3 text-[13px] transition-colors disabled:opacity-60',
                  active ? 'border-accent/60 bg-accent/5 text-fg' : 'border-border-strong text-muted hover:text-fg',
                )}
              >
                <th.icon className={clsx('h-4 w-4', active && 'text-accent')} aria-hidden />
                {t(th.label)}
              </button>
            )
          })}
        </div>
      </Section>
      <Section title={t('set.currency')} description={t('set.currencyDesc')}>
        <Field label={t('set.reportingCurrency')} htmlFor="currency" hint={t('set.currencyHint')}>
          <Select id="currency" value={settings.workspace.currency} onChange={(e) => setCurrency(e.target.value)}>
            {settings.currencies.map((c) => (
              <option key={c.code} value={c.code} disabled={!c.supported}>
                {c.code} — {c.name}
                {c.supported ? '' : ` ${t('set.comingSoon')}`}
              </option>
            ))}
          </Select>
        </Field>
        <Button
          size="sm"
          className="mt-3"
          loading={refreshing}
          icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden />}
          onClick={async () => {
            setRefreshing(true)
            try {
              const r = await api.refreshFx()
              toast(t('set.ratesUpdated', { date: r.latest ? formatDate(r.latest, true) : '—' }))
              await reloadSettings()
            } catch (e) {
              toast((e as Error).message, 'error')
            } finally {
              setRefreshing(false)
            }
          }}
        >
          {t('set.refreshRates')}
        </Button>
      </Section>
    </div>
  )
}

const NOTIF: (keyof NotificationPrefs)[] = ['weekly_digest', 'revenue_anomalies', 'integration_errors', 'product_updates']
const LIVE: (keyof NotificationPrefs)[] = ['new_users', 'deleted_users', 'payments', 'metric_changes', 'sound']

function DesktopAlerts() {
  const { t } = useT()
  const [perm, setPerm] = useState<DesktopPermission>(desktopPermission)
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div className="min-w-0 flex-1">
        <p className="text-[13px] font-medium">{t('set.desktop')}</p>
        <p className="mt-0.5 text-xs text-muted">
          {perm === 'granted' ? t('set.desktopOn') : perm === 'denied' ? t('set.desktopBlocked') : perm === 'unsupported' ? t('set.desktopUnsupported') : t('set.desktopDesc')}
        </p>
      </div>
      <div className="flex gap-2">
        <Button size="sm" onClick={() => playChime()}>
          {t('set.testSound')}
        </Button>
        {perm === 'default' && (
          <Button size="sm" variant="primary" onClick={async () => setPerm(await requestDesktop())}>
            {t('set.desktopEnable')}
          </Button>
        )}
      </div>
    </div>
  )
}

function NotificationsTab({ settings }: { settings: SettingsPayload }) {
  const { setUser } = useWorkspace()
  const toast = useToast()
  const [pending, setPending] = useState<string | null>(null)
  const prefs = settings.user.notification_prefs
  const { t } = useT()

  const toggle = async (key: keyof NotificationPrefs, value: boolean) => {
    setPending(key)
    try {
      setUser(await api.updateMe({ notification_prefs: { ...prefs, [key]: value } }))
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setPending(null)
    }
  }

  const [sending, setSending] = useState(false)
  const email = settings.features.email

  return (
    <div className="space-y-4">
    <Section title={t('set.liveNotif')} description={t('set.liveNotifDesc')}>
      {settings.plan && !settings.plan.features.includes('live_alerts') && (
        <p className="mb-3 rounded-md border border-warn/25 bg-warn/5 p-3 text-xs text-muted">
          {t('pro.lockedTitle', { module: t('set.liveNotif') })}
        </p>
      )}
      <div className="divide-y divide-border">
        {LIVE.map((k) => (
          <Toggle
            key={k}
            label={t(`set.n.${k}` as MessageKey)}
            description={t(`set.n.${k}.desc` as MessageKey)}
            checked={prefs[k] ?? true}
            disabled={pending === k}
            onChange={(v) => toggle(k, v)}
          />
        ))}
        <DesktopAlerts />
      </div>
    </Section>
    <Section title={t('set.emailNotif')} description={t('set.emailNotifDesc')}>
      <div
        className={clsx(
          'mb-3 flex flex-wrap items-center justify-between gap-3 rounded-md border p-3 text-xs',
          email ? 'border-pos/25 bg-pos/5' : 'border-warn/25 bg-warn/5',
        )}
      >
        <p className="flex min-w-0 flex-1 items-start gap-2 text-muted">
          <Mail className={clsx('mt-px h-3.5 w-3.5 shrink-0', email ? 'text-pos' : 'text-warn')} aria-hidden />
          <span>
            {email ? t('set.emailOn') : t('set.emailOff')} {t('set.emailLanguage')}
          </span>
        </p>
        {email && (
          <Button
            size="sm"
            loading={sending}
            onClick={async () => {
              setSending(true)
              try {
                const r = await api.testEmail()
                toast(t('set.testEmailSent', { email: r.sent_to }))
              } catch (e) {
                toast((e as Error).message, 'error')
              } finally {
                setSending(false)
              }
            }}
          >
            {t('set.testEmail')}
          </Button>
        )}
      </div>
      <div className="divide-y divide-border">
        {NOTIF.map((k) => (
          <Toggle
            key={k}
            label={t(`set.n.${k}` as MessageKey)}
            description={t(`set.n.${k}.desc` as MessageKey)}
            checked={prefs[k]}
            disabled={pending === k}
            onChange={(v) => toggle(k, v)}
          />
        ))}
      </div>
    </Section>
    </div>
  )
}

function AccountTab() {
  const { invalidate, reloadSettings, settings } = useWorkspace()
  const { signOut } = useAuth()
  const toast = useToast()
  const [confirm, setConfirm] = useState<'reset' | 'clear' | null>(null)
  const { t } = useT()

  /** Destructive demo actions are owner-only; show the translated reason instead of the raw API text. */
  async function ownerAction(run: () => Promise<void>) {
    try {
      await run()
    } catch (e) {
      if (e instanceof ApiError && e.status === 403) throw new Error(t('auth.ownerOnly'))
      throw e
    }
  }

  return (
    <div className="space-y-4">
      <Section title={t('set.auth')} description={t('set.authDesc')}>
        <div className="flex flex-wrap items-center justify-between gap-4 text-xs text-muted">
          <p>{t('set.authBody', { email: settings?.user.email ?? '' })}</p>
          <Button icon={<LogOut className="h-3.5 w-3.5" aria-hidden />} onClick={() => void signOut()}>
            {t('auth.signOut')}
          </Button>
        </div>
      </Section>
      <ChangePasswordCard />
      {TELEGRAM_SUPPORT_URL && (
        <Section title={t('set.support')} description={t('set.supportDesc')}>
          <Button icon={<Send className="h-3.5 w-3.5" aria-hidden />} onClick={() => openTelegramSupport()}>
            {t('set.telegramSupport')}
            <span className="sr-only">{t('common.opensNewTab')}</span>
          </Button>
        </Section>
      )}
      <Section title={t('set.demoData')} description={t('set.demoDataDesc')}>
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="text-xs">
              <div className="text-[13px] font-medium text-fg">{t('set.reset')}</div>
              <p className="mt-0.5 text-subtle">{t('set.resetDesc')}</p>
            </div>
            <Button icon={<RotateCcw className="h-3.5 w-3.5" aria-hidden />} onClick={() => setConfirm('reset')}>
              {t('set.resetBtn')}
            </Button>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
            <div className="text-xs">
              <div className="text-[13px] font-medium text-fg">{t('set.remove')}</div>
              <p className="mt-0.5 text-subtle">{t('set.removeDesc')}</p>
            </div>
            <Button variant="danger" icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />} onClick={() => setConfirm('clear')}>
              {t('set.removeBtn')}
            </Button>
          </div>
        </div>
      </Section>
      <DeleteAccountCard />
      <ConfirmDialog
        open={confirm === 'reset'}
        onClose={() => setConfirm(null)}
        title={t('set.resetTitle')}
        description={t('set.resetBody')}
        confirmLabel={t('set.resetConfirm')}
        onConfirm={async () => {
          await ownerAction(api.resetDemo)
          await reloadSettings()
          invalidate()
          toast(t('set.resetDone'))
        }}
      />
      <ConfirmDialog
        open={confirm === 'clear'}
        onClose={() => setConfirm(null)}
        title={t('set.removeTitle')}
        description={t('set.removeBody')}
        confirmLabel={t('set.removeConfirm')}
        onConfirm={async () => {
          await ownerAction(api.clearDemo)
          invalidate()
          toast(t('set.removeDone'))
        }}
      />
    </div>
  )
}
