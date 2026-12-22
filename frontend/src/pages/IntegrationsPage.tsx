import { clsx } from 'clsx'
import { AlertTriangle, CalendarClock, ChevronRight, ExternalLink, Info, KeyRound, Link2Off, Lock, Pencil, RefreshCw, ShieldCheck } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataSourcesInfo } from '@/components/DataSourcesInfo'
import { PageHeader } from '@/components/layout/PageHeader'
import { AppIcon } from '@/components/ui/AppIcon'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { Button, IconButton } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Field, Input, Select } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { Segmented } from '@/components/ui/Segmented'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'
import type { MessageKey } from '@/i18n/locales/en'
import { api } from '@/lib/api'
import { formatDateTime, formatMoney, formatNumber, timeAgo } from '@/lib/format'
import type { Application, AppLink, Integration } from '@/lib/types'

// Neutral monograms: DevPulse does not use third-party trademarks or logos.
const MONOGRAM: Record<string, { text: string; color: string }> = {
  app_store_connect: { text: 'AS', color: '#3b82f6' },
  google_play_console: { text: 'GP', color: '#10b981' },
  admob: { text: 'AM', color: '#f59e0b' },
  revenuecat: { text: 'RC', color: '#ef4444' },
  stripe: { text: 'ST', color: '#8b5cf6' },
  paddle: { text: 'PD', color: '#0ea5e9' },
  lemon_squeezy: { text: 'LS', color: '#eab308' },
  apple_ads: { text: 'AA', color: '#3b82f6' },
  google_ads: { text: 'GA', color: '#10b981' },
  meta_ads: { text: 'ME', color: '#6366f1' },
  applovin_max: { text: 'MX', color: '#ec4899' },
  levelplay: { text: 'LP', color: '#14b8a6' },
}

const GROUPS: { title: MessageKey; providers: string[] }[] = [
  { title: 'int.group.stores', providers: ['app_store_connect', 'google_play_console', 'revenuecat'] },
  { title: 'int.group.web', providers: ['stripe', 'paddle', 'lemon_squeezy'] },
  { title: 'int.group.ads', providers: ['admob', 'applovin_max', 'levelplay'] },
  { title: 'int.group.spend', providers: ['apple_ads', 'google_ads', 'meta_ads'] },
]

/** Where to find the keys, step by step. */
const STEPS: Record<string, MessageKey[]> = {
  revenuecat: ['int.rcStep1', 'int.rcStep2', 'int.rcStep3'],
  apple_ads: ['int.appleStep1', 'int.appleStep2', 'int.appleStep3', 'int.appleStep4'],
  google_ads: ['int.gadsStep1', 'int.gadsStep2', 'int.gadsStep3'],
  meta_ads: ['int.metaStep1', 'int.metaStep2', 'int.metaStep3'],
  app_store_connect: ['int.ascReviews'],
  google_play_console: ['int.gpReviews'],
}

export default function IntegrationsPage() {
  // Integrations and applications come from the workspace context (fetched once per data change).
  const { integrations: data, integrationsError: error, apps: allApps, invalidate } = useWorkspace()
  const loading = !data && !error
  const reload = invalidate
  const [connecting, setConnecting] = useState<Integration | null>(null)
  const { t } = useT()
  const toast = useToast()
  const [search, setSearch] = useSearchParams()
  useEffect(() => {
    const ok = search.get('oauth')
    const err = search.get('oauth_error')
    if (!ok && !err) return
    const name = search.get('provider') === 'google_ads' ? 'Google Ads' : 'AdMob'
    if (ok) toast(t('int.connected', { name }))
    else toast(t('int.oauthFailed', { name, error: err ?? '' }), 'error')
    setSearch({}, { replace: true })
    invalidate()
  }, [search, setSearch, toast, t, invalidate])
  const ownApps = (allApps ?? []).filter((a) => !a.is_demo)
  const changed = () => invalidate()

  return (
    <>
      <PageHeader title={t('int.title')} description={t('int.desc')} />

      <div className="mb-4 flex gap-3 rounded-lg border border-info/25 bg-info/5 p-3.5 text-xs leading-relaxed text-muted">
        <Info className="mt-px h-4 w-4 shrink-0 text-info" aria-hidden />
        <p>
          <span className="font-medium text-fg">{t('int.notice.title')}</span> {t('int.notice.body')}
        </p>
      </div>
      <DataSourcesInfo />

      {error && !data ? (
        <Card>
          <ErrorState error={error} onRetry={reload} />
        </Card>
      ) : (
        <div className="space-y-6">
          {GROUPS.map((g) => (
            <section key={g.title} aria-label={t(g.title)}>
              <h2 className="mb-2.5 text-xs font-medium uppercase tracking-wider text-subtle">{t(g.title)}</h2>
              <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
                {loading || !data
                  ? g.providers.map((p) => <Skeleton key={p} className="h-56 rounded-lg" />)
                  : g.providers
                      .map((p) => data.find((i) => i.provider === p))
                      .filter((i): i is Integration => !!i)
                      .map((i) => (
                        <IntegrationCard
                          key={i.provider}
                          integration={i}
                          apps={ownApps}
                          onConnect={() => setConnecting(i)}
                          onChanged={changed}
                        />
                      ))}
              </div>
            </section>
          ))}
        </div>
      )}

      <ConnectModal
        integration={connecting}
        onClose={() => setConnecting(null)}
        onDone={() => {
          setConnecting(null)
          changed()
        }}
      />
    </>
  )
}

function IntegrationCard({
  integration: i,
  apps,
  onConnect,
  onChanged,
}: {
  integration: Integration
  apps: Application[]
  onConnect: () => void
  onChanged: () => void
}) {
  const toast = useToast()
  const [busy, setBusy] = useState<'sync' | 'disconnect' | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [showApps, setShowApps] = useState(false)
  const { t, tx } = useT()
  const m = MONOGRAM[i.provider] ?? { text: i.display_name.slice(0, 2).toUpperCase(), color: '#71717a' }
  const active = i.status === 'demo' || i.status === 'connected' || i.status === 'error'
  const live = i.has_credentials

  const sync = async () => {
    setBusy('sync')
    try {
      const res = await api.sync(i.provider)
      if (res.status === 'error' && res.last_error) {
        toast(t('int.syncFailed', { name: i.display_name, error: res.last_error }), 'error')
      } else if (res.last_sync) {
        toast(
          t('int.syncResult', {
            name: i.display_name,
            inserted: formatNumber(res.last_sync.records_inserted),
            dupes: formatNumber(res.last_sync.duplicates_skipped),
          }),
        )
      }
      onChanged()
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy(null)
    }
  }

  const disconnect = async () => {
    setBusy('disconnect')
    try {
      await api.disconnect(i.provider)
      toast(t('int.disconnected', { name: i.display_name }))
      onChanged()
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy(null)
    }
  }

  const groups = groupLinks(i.app_links)

  const relink = async (linkId: number, appId: number) => {
    try {
      await api.relink(i.provider, linkId, appId)
      toast(t('int.linkSaved'))
      onChanged()
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  return (
    <Card className="flex flex-col">
      <div className="flex items-start gap-3 p-4">
        <span
          className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border text-xs font-bold tracking-wide"
          style={{ backgroundColor: `${m.color}1a`, borderColor: `${m.color}40`, color: m.color }}
          aria-hidden
        >
          {m.text}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="text-sm font-medium">{i.display_name}</h2>
            <StatusBadge status={i.status} />
          </div>
          <p className="mt-1 text-xs leading-relaxed text-subtle">{tx(`provider.${i.provider}.desc`, i.description)}</p>
        </div>
      </div>
      <div className="flex flex-wrap gap-1 px-4">
        {i.capabilities.map((c) => (
          <Badge key={c}>{tx(`cap.${c}`, c)}</Badge>
        ))}
        {live && (
          <Badge tone="pos">
            <Lock className="me-1 inline h-2.5 w-2.5" aria-hidden />
            {t('int.stored')}
          </Badge>
        )}
      </div>

      {i.status === 'error' && i.last_error && (
        <div className="mx-4 mt-3 flex gap-2 rounded-md border border-neg/25 bg-neg/5 p-2.5 text-xs text-muted" role="status">
          <AlertTriangle className="mt-px h-3.5 w-3.5 shrink-0 text-neg" aria-hidden />
          <p className="min-w-0 break-words">
            <span className="font-medium text-fg">{t('int.syncFailedTitle')}.</span> {i.last_error}
          </p>
        </div>
      )}

      <dl className="mt-4 grid grid-cols-2 gap-3 border-t border-border px-4 py-3 text-xs">
        <div>
          <dt className="text-subtle">{t('int.lastSync')}</dt>
          <dd className="mt-0.5 text-fg">{active && i.last_synced_at ? timeAgo(i.last_synced_at) : t('common.never')}</dd>
        </div>
        <div>
          <dt className="text-subtle">{t('int.lastResult')}</dt>
          <dd className="mt-0.5 text-fg">
            {active && i.last_sync && i.last_sync.status !== 'failed' ? (
              <span title={t('int.received', { count: formatNumber(i.last_sync.records_received) })}>
                {t('int.newCount', { count: formatNumber(i.last_sync.records_inserted) })}
                {i.last_sync.duplicates_skipped > 0 && (
                  <span className="text-subtle"> · {t('int.dupSkipped', { count: formatNumber(i.last_sync.duplicates_skipped) })}</span>
                )}
              </span>
            ) : (
              '—'
            )}
          </dd>
        </div>
        {live && (
          <div className="col-span-2">
            <dt className="flex items-center gap-1 text-subtle">
              <CalendarClock className="h-3 w-3" aria-hidden /> {t('int.nextSync')}
            </dt>
            <dd className="mt-0.5 text-fg">{i.next_sync_at ? formatDateTime(i.next_sync_at) : t('int.autoSyncOff')}</dd>
          </div>
        )}
        {live &&
          Object.entries(i.public_credentials).map(([k, v]) => (
            <div key={k} className="min-w-0">
              <dt className="text-subtle">{credText(tx, i.provider, k, '', k)}</dt>
              <dd className="mt-0.5 truncate font-mono text-[11px] text-fg" title={v}>
                {v}
              </dd>
            </div>
          ))}
      </dl>

      {live && groups.length > 0 && (
        <button
          type="button"
          onClick={() => setShowApps(true)}
          aria-haspopup="dialog"
          className="flex w-full items-center gap-2 border-t border-border px-4 py-3 text-start text-xs transition-colors hover:bg-surface-2/60"
        >
          <span className="min-w-0 flex-1 font-medium text-fg">
            {t('int.apps')} <span className="font-normal text-subtle">({groups.length})</span>
          </span>
          <span className="shrink-0 text-subtle">{t('common.viewDetails')}</span>
          <ChevronRight className="h-3.5 w-3.5 shrink-0 text-subtle rtl:rotate-180" aria-hidden />
        </button>
      )}

      <div className="mt-auto flex flex-wrap items-center gap-2 border-t border-border px-4 py-3">
        {active ? (
          <>
            {!live && i.status !== 'demo' ? (
              // Live integration whose stored keys are gone: it cannot sync until reconnected.
              <Button size="sm" variant="primary" disabled={!!busy} icon={<KeyRound className="h-3.5 w-3.5" aria-hidden />} onClick={onConnect}>
                {t('int.connect')}
              </Button>
            ) : (
              <Button size="sm" loading={busy === 'sync'} disabled={!!busy} icon={<RefreshCw className="h-3.5 w-3.5" aria-hidden />} onClick={sync}>
                {t('int.syncNow')}
              </Button>
            )}
            {live && (
              <Button size="sm" variant="ghost" disabled={!!busy} icon={<KeyRound className="h-3.5 w-3.5" aria-hidden />} onClick={onConnect}>
                {t('int.updateCreds')}
              </Button>
            )}
            <Button
              size="sm"
              variant="ghost"
              loading={busy === 'disconnect'}
              disabled={!!busy}
              icon={<Link2Off className="h-3.5 w-3.5" aria-hidden />}
              onClick={() => (live ? setConfirm(true) : disconnect())}
            >
              {t('int.disconnect')}
            </Button>
          </>
        ) : (
          <Button size="sm" variant="primary" onClick={onConnect}>
            {t('int.connect')}
          </Button>
        )}
        <a
          href={i.docs_url}
          target="_blank"
          rel="noreferrer noopener"
          className="ms-auto inline-flex items-center gap-1 text-xs text-subtle hover:text-fg"
        >
          {t('common.apiDocs')} <ExternalLink className="h-3 w-3" aria-hidden />
          <span className="sr-only">{t('common.opensNewTab')}</span>
        </a>
      </div>
      <LinkedAppsModal open={showApps} onClose={() => setShowApps(false)} integration={i} groups={groups} apps={apps} onRelink={relink} />
      <ConfirmDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={t('int.disconnectTitle', { name: i.display_name })}
        description={t('int.disconnectBody')}
        confirmLabel={t('int.disconnect')}
        onConfirm={async () => {
          await api.disconnect(i.provider)
          toast(t('int.disconnected', { name: i.display_name }))
          setConfirm(false)
          onChanged()
        }}
      />
    </Card>
  )
}

interface LinkGroup {
  id: number
  name: string
  revenue: number
  subs: number
  downloads: number
  links: AppLink[]
}

/** Provider apps grouped by the application they feed, biggest earner first. */
function groupLinks(links: AppLink[]): LinkGroup[] {
  const byApp = new Map<number, LinkGroup>()
  for (const l of links) {
    const g = byApp.get(l.application_id)
    if (g) g.links.push(l)
    else
      byApp.set(l.application_id, {
        id: l.application_id,
        name: l.application_name,
        revenue: l.revenue_30d_minor,
        subs: l.active_subscriptions,
        downloads: l.downloads_30d,
        links: [l],
      })
  }
  return [...byApp.values()].sort((a, b) => b.revenue - a.revenue || b.downloads - a.downloads || a.name.localeCompare(b.name))
}

/** One row per application; the application picker appears only for the row being edited. */
function LinkedAppsModal({
  open,
  onClose,
  integration: i,
  groups,
  apps,
  onRelink,
}: {
  open: boolean
  onClose: () => void
  integration: Integration
  groups: LinkGroup[]
  apps: Application[]
  onRelink: (linkId: number, appId: number) => Promise<void>
}) {
  const { t } = useT()
  const [editing, setEditing] = useState<number | null>(null)
  const [saving, setSaving] = useState(false)

  const close = () => {
    setEditing(null)
    onClose()
  }

  const change = async (linkId: number, appId: number) => {
    setSaving(true)
    await onRelink(linkId, appId)
    setSaving(false)
    setEditing(null)
  }

  return (
    <Modal open={open} onClose={close} title={`${i.display_name} · ${t('int.apps')} (${groups.length})`}>
      <div className="flex justify-end pb-1 pe-11 text-xs text-subtle">{t('col.revenue30')}</div>
      <ul className="divide-y divide-border text-xs">
        {groups.map((g) => {
          const app = apps.find((a) => a.id === g.id)
          const stats = [
            g.downloads > 0 && `${formatNumber(g.downloads)} ${t('series.downloads').toLowerCase()}`,
            g.subs > 0 && `${formatNumber(g.subs)} ${t('col.activeSubs').toLowerCase()}`,
          ].filter(Boolean)
          return (
            <li key={g.id} className="py-2.5">
              <div className="flex items-center gap-3">
                <AppIcon icon={app?.icon ?? 'box'} color={app?.color ?? '#71717a'} />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-[13px] font-medium text-fg" title={g.name}>
                    {g.name}
                  </p>
                  {stats.length > 0 && <p className="mt-0.5 text-subtle">{stats.join(' · ')}</p>}
                </div>
                <span className="shrink-0 tabular-nums text-fg">{formatMoney(g.revenue, i.currency)}</span>
                <IconButton
                  label={`${t('common.edit')}: ${g.name}`}
                  aria-expanded={editing === g.id}
                  onClick={() => setEditing(editing === g.id ? null : g.id)}
                >
                  <Pencil className="h-3.5 w-3.5" />
                </IconButton>
              </div>
              {editing === g.id && (
                <div className="mt-2 space-y-3 rounded-md bg-surface-2/60 p-3">
                  <p className="leading-relaxed text-subtle">{t('int.appsHelp')}</p>
                  {g.links.map((l) => (
                    <div key={l.id} className="space-y-1">
                      <p className="truncate text-muted" title={l.external_ref}>
                        {l.external_name && l.external_name !== l.external_ref ? `${l.external_name} · ${l.external_ref}` : l.external_ref}
                      </p>
                      <Select
                        aria-label={t('int.linkTo', { name: l.external_name || l.external_ref })}
                        value={l.application_id}
                        disabled={saving}
                        onChange={(e) => change(l.id, Number(e.target.value))}
                      >
                        {!app && <option value={l.application_id}>{l.application_name}</option>}
                        {apps.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                          </option>
                        ))}
                      </Select>
                    </div>
                  ))}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </Modal>
  )
}

type Mode = 'live' | 'demo'

/** Text of a credential field: this provider's own wording first, then the shared one. */
function credText(tx: (key: string, fallback: string) => string, provider: string, key: string, suffix: string, fallback: string) {
  return tx(`cred.${provider}.${key}${suffix}`, tx(`cred.${key}${suffix}`, fallback))
}

function ConnectModal({ integration: i, onClose, onDone }: { integration: Integration | null; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const { t, tx } = useT()
  const [mode, setMode] = useState<Mode>('live')
  const [values, setValues] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const canDemo = !!i && !i.has_credentials && i.demo_supported

  const close = () => {
    setValues({})
    setError(null)
    setMode('live')
    onClose()
  }

  const submitLive = async (e?: FormEvent) => {
    e?.preventDefault()
    if (!i) return
    const missing = i.credential_fields.find((f) => !f.optional && !(values[f.key] ?? '').trim())
    if (missing) {
      setError(t('int.required', { field: credText(tx, i.provider, missing.key, '', missing.label) }))
      return
    }
    setBusy(true)
    setError(null)
    try {
      const res = await api.connect(i.provider, values)
      setValues({}) // drop secrets from memory as soon as the server has them
      if (res.status === 'error' && res.last_error) {
        toast(t('int.syncFailed', { name: i.display_name, error: res.last_error }), 'error')
      } else {
        toast(t('int.connected', { name: i.display_name }))
      }
      setMode('live')
      onDone()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const signInWithGoogle = async () => {
    setBusy(true)
    setError(null)
    try {
      const { url } = await api.oauthStart(i!.provider)
      window.location.assign(url)
    } catch (err) {
      setError((err as Error).message)
      setBusy(false)
    }
  }

  const enableDemo = async () => {
    if (!i) return
    setBusy(true)
    try {
      await api.enableDemo(i.provider)
      toast(t('int.demoEnabled', { name: i.display_name }))
      setMode('live')
      onDone()
    } catch (err) {
      toast((err as Error).message, 'error')
    } finally {
      setBusy(false)
    }
  }

  const effective: Mode = canDemo ? mode : 'live'

  return (
    <Modal
      open={!!i}
      onClose={close}
      size="lg"
      title={i ? t(i.has_credentials ? 'int.updateCreds' : 'int.connectTitle', { name: i.display_name }) : t('int.connect')}
      description={i ? tx(`provider.${i.provider}.desc`, i.description) : undefined}
      footer={
        <>
          <Button onClick={close}>{t('common.cancel')}</Button>
          {effective === 'live' ? (
            <Button variant="primary" loading={busy} onClick={() => submitLive()} icon={<Lock className="h-3.5 w-3.5" aria-hidden />}>
              {t('int.connectLive')}
            </Button>
          ) : (
            <Button variant="primary" loading={busy} onClick={enableDemo}>
              {t('int.useDemo')}
            </Button>
          )}
        </>
      }
    >
      {i && (
        <div className="space-y-4 text-xs leading-relaxed">
          {canDemo && (
            <Segmented
              label={t('int.connect')}
              value={mode}
              onChange={setMode}
              options={[
                { value: 'live', label: t('int.modeLive') },
                { value: 'demo', label: t('int.modeDemo') },
              ]}
            />
          )}

          {effective === 'demo' ? (
            <p className="rounded-md border border-warn/25 bg-warn/5 p-3 text-muted">{t('int.demoHint')}</p>
          ) : (
            <form onSubmit={submitLive} className="space-y-3" autoComplete="off">
              {i.oauth_available && (
                <div className="space-y-2 rounded-md border border-accent/25 bg-accent/5 p-3">
                  <Button variant="primary" loading={busy} onClick={signInWithGoogle} className="w-full justify-center">
                    {t('int.googleSignIn')}
                  </Button>
                  <p className="text-muted">{t(i.provider === 'google_ads' ? 'int.googleAdsSignInHint' : 'int.googleSignInHint')}</p>
                </div>
              )}
              {i.provider === 'admob' && (
                <details className="rounded-md border border-border p-3 text-muted" open={!i.oauth_available}>
                  <summary className="cursor-pointer font-medium text-fg">{t('int.admobManualTitle')}</summary>
                  <ol className="mt-2 list-decimal space-y-1 ps-4">
                    <li>{t('int.admobStep1')}</li>
                    <li>{t('int.admobStep2')}</li>
                    <li>{t('int.admobStep3')}</li>
                    <li>{t('int.admobStep4')}</li>
                  </ol>
                </details>
              )}
              {STEPS[i.provider] && (
                <ol className={clsx('space-y-1 rounded-md border border-border p-3 text-muted', STEPS[i.provider].length > 1 && 'list-decimal ps-7')}>
                  {STEPS[i.provider].map((k) => (
                    <li key={k}>{t(k)}</li>
                  ))}
                </ol>
              )}
              <h3 className="flex items-center gap-1.5 text-[13px] font-medium text-fg">
                <KeyRound className="h-3.5 w-3.5 text-subtle" aria-hidden /> {i.oauth_available ? t('int.orManual') : t('int.needs')}
              </h3>
              {i.credential_fields.map((f, n) => {
                const id = `cred-${i.provider}-${f.key}`
                const label = credText(tx, i.provider, f.key, '', f.label) + (f.optional ? ` (${t('int.optional')})` : '')
                const common = {
                  id,
                  name: f.key,
                  value: values[f.key] ?? '',
                  spellCheck: false,
                  autoComplete: 'off',
                  'data-autofocus': n === 0 ? true : undefined,
                  placeholder: !f.secret ? (i.public_credentials[f.key] ?? '') : '',
                  onChange: (e: { target: { value: string } }) => setValues((v) => ({ ...v, [f.key]: e.target.value })),
                }
                return (
                  <Field key={f.key} label={label} htmlFor={id} hint={credText(tx, i.provider, f.key, '.help', f.help)}>
                    {f.multiline ? (
                      <textarea
                        {...common}
                        rows={5}
                        className={clsx(
                          'w-full rounded-md border border-border-strong bg-surface-2 px-2.5 py-2 font-mono text-[11px] text-fg',
                          'placeholder:text-subtle focus:border-accent/70 focus:outline-none focus:ring-2 focus:ring-accent/20',
                        )}
                      />
                    ) : (
                      <Input {...common} type={f.secret ? 'password' : 'text'} className={f.secret ? 'font-mono' : undefined} />
                    )}
                  </Field>
                )
              })}
              {error && (
                <p className="rounded-md border border-neg/25 bg-neg/5 p-2.5 text-neg" role="alert">
                  {error}
                </p>
              )}
              <button type="submit" className="hidden" aria-hidden tabIndex={-1} />
              <p className="flex gap-2 text-subtle">
                <ShieldCheck className="mt-px h-3.5 w-3.5 shrink-0 text-pos" aria-hidden />
                {t('int.secretsNote')}
              </p>
              <p className="text-subtle">{t('int.liveNote')}</p>
            </form>
          )}
        </div>
      )}
    </Modal>
  )
}
