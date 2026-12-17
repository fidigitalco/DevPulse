import { clsx } from 'clsx'
import { AlertTriangle, CalendarClock, ExternalLink, Info, KeyRound, Link2Off, Lock, RefreshCw, ShieldCheck } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router-dom'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { DataSourcesInfo } from '@/components/DataSourcesInfo'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Field, Input, Select } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { Segmented } from '@/components/ui/Segmented'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatDateTime, formatMoney, formatNumber, timeAgo } from '@/lib/format'
import type { Application, Integration } from '@/lib/types'

// Neutral monograms: DevPulse does not use third-party trademarks or logos.
const MONOGRAM: Record<string, { text: string; color: string }> = {
  app_store_connect: { text: 'AS', color: '#3b82f6' },
  google_play_console: { text: 'GP', color: '#10b981' },
  admob: { text: 'AM', color: '#f59e0b' },
  revenuecat: { text: 'RC', color: '#ef4444' },
  stripe: { text: 'ST', color: '#8b5cf6' },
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
    if (ok) toast(t('int.connected', { name: 'AdMob' }))
    else toast(t('int.oauthFailed', { name: 'AdMob', error: err ?? '' }), 'error')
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
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {loading || !data
            ? [0, 1, 2, 3, 4].map((i) => <Skeleton key={i} className="h-56 rounded-lg" />)
            : data.map((i) => (
                <IntegrationCard
                  key={i.provider}
                  integration={i}
                  apps={ownApps}
                  onConnect={() => setConnecting(i)}
                  onChanged={changed}
                />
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

  // Provider apps grouped by the application they feed, biggest earner first.
  const groups = Object.values(
    i.app_links.reduce<Record<number, { id: number; name: string; revenue: number; subs: number; downloads: number; links: typeof i.app_links }>>((acc, l) => {
      const g = (acc[l.application_id] ??= { id: l.application_id, name: l.application_name, revenue: l.revenue_30d_minor, subs: l.active_subscriptions, downloads: l.downloads_30d, links: [] })
      g.links.push(l)
      return acc
    }, {}),
  ).sort((a, b) => b.revenue - a.revenue || b.downloads - a.downloads || a.name.localeCompare(b.name))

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
              <dt className="text-subtle">{tx(`cred.${k}`, k)}</dt>
              <dd className="mt-0.5 truncate font-mono text-[11px] text-fg" title={v}>
                {v}
              </dd>
            </div>
          ))}
      </dl>

      {live && i.app_links.length > 0 && (
        <div className="border-t border-border px-4 py-3 text-xs">
          <div className="flex items-baseline justify-between gap-2">
            <h3 className="font-medium text-fg">
              {t('int.apps')} <span className="font-normal text-subtle">({groups.length})</span>
            </h3>
            <span className="text-subtle">{t('col.revenue30')}</span>
          </div>
          <p className="mb-2 mt-0.5 text-subtle">{t('int.appsHelp')}</p>
          {/* Scrolls inside the card, so many linked apps do not stretch the page. */}
          <ul className="scrollbar-thin max-h-56 space-y-2 overflow-y-auto overscroll-contain pe-1">
            {groups.map((g) => (
              <li key={g.id} className="rounded-md border border-border bg-surface-2/40 p-2">
                <div className="flex items-baseline gap-2">
                  <span className="min-w-0 flex-1 truncate font-medium text-fg">{g.name}</span>
                  {g.downloads > 0 && (
                    <span className="shrink-0 text-subtle">
                      {formatNumber(g.downloads)} {t('series.downloads').toLowerCase()}
                    </span>
                  )}
                  {g.subs > 0 && (
                    <span className="shrink-0 text-subtle">
                      {formatNumber(g.subs)} {t('col.activeSubs').toLowerCase()}
                    </span>
                  )}
                  <span className="shrink-0 tabular-nums text-fg">{formatMoney(g.revenue, i.currency)}</span>
                </div>
                <ul className="mt-1.5 space-y-1">
                  {g.links.map((l) => (
                    <li key={l.id} className="flex items-center gap-2">
                      <span className="min-w-0 flex-1 truncate text-subtle" title={l.external_ref}>
                        {l.external_name || l.external_ref}
                      </span>
                      <span className="w-40 shrink-0">
                        <Select
                          aria-label={t('int.linkTo', { name: l.external_name || l.external_ref })}
                          value={l.application_id}
                          onChange={(e) => relink(l.id, Number(e.target.value))}
                          className="h-7 text-xs"
                        >
                          {!apps.some((a) => a.id === l.application_id) && (
                            <option value={l.application_id}>{l.application_name}</option>
                          )}
                          {apps.map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.name}
                            </option>
                          ))}
                        </Select>
                      </span>
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </div>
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

type Mode = 'live' | 'demo'

function ConnectModal({ integration: i, onClose, onDone }: { integration: Integration | null; onClose: () => void; onDone: () => void }) {
  const toast = useToast()
  const { t, tx } = useT()
  const [mode, setMode] = useState<Mode>('live')
  const [values, setValues] = useState<Record<string, string>>({})
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const canDemo = !!i && !i.has_credentials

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
      setError(t('int.required', { field: tx(`cred.${missing.key}`, missing.label) }))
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
      const { url } = await api.admobOAuthStart()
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
                  <p className="text-muted">{t('int.googleSignInHint')}</p>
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
              {i.provider === 'revenuecat' && (
                <ol className="list-decimal space-y-1 rounded-md border border-border p-3 ps-7 text-muted">
                  <li>{t('int.rcStep1')}</li>
                  <li>{t('int.rcStep2')}</li>
                  <li>{t('int.rcStep3')}</li>
                </ol>
              )}
              <h3 className="flex items-center gap-1.5 text-[13px] font-medium text-fg">
                <KeyRound className="h-3.5 w-3.5 text-subtle" aria-hidden /> {i.oauth_available ? t('int.orManual') : t('int.needs')}
              </h3>
              {i.credential_fields.map((f, n) => {
                const id = `cred-${i.provider}-${f.key}`
                const label = tx(`cred.${f.key}`, f.label) + (f.optional ? ` (${t('int.optional')})` : '')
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
                  <Field key={f.key} label={label} htmlFor={id} hint={tx(`cred.${f.key}.help`, f.help)}>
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
