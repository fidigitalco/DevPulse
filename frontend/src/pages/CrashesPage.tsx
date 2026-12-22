import { Bug, CheckCircle2, RotateCcw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { PlatformIcon } from '@/components/audience/labels'
import { ProGate } from '@/components/audience/ProGate'
import { StatGrid, StatTile } from '@/components/audience/StatTile'
import { TrendChart } from '@/components/charts/TrendChart'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Modal } from '@/components/ui/Modal'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { DataTable } from '@/components/ui/Table'
import { useFilters } from '@/context/FiltersContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { platformLabel } from '@/lib/audience'
import { formatDateTime, formatNumber, toIsoDate, timeAgo } from '@/lib/format'

type Status = 'open' | 'resolved' | 'all'

export default function CrashesPage() {
  const { t } = useT()
  return (
    <>
      <PageHeader title={t('crashes.title')} description={t('crashes.desc')} filters dateFilter={false} />
      <ProGate feature="crashes">
        <CrashesContent />
      </ProGate>
    </>
  )
}

/** The last 30 days, zero-filled, for the daily chart. */
function last30(daily: { day: string; count: number }[]) {
  const map = new Map(daily.map((d) => [d.day, d.count]))
  const out = []
  for (let i = 29; i >= 0; i--) {
    const day = toIsoDate(new Date(Date.now() - i * 86400000))
    out.push({ bucket: day, values: { crashes: map.get(day) ?? 0 } })
  }
  return out
}

function CrashesContent() {
  const { appId } = useFilters()
  const { dataVersion } = useWorkspace()
  const { t } = useT()
  const [status, setStatus] = useState<Status>('open')
  const [openId, setOpenId] = useState<number | null>(null)
  const [version, setVersion] = useState(0)
  const res = useApi(() => api.crashes(appId, status), [appId, status, dataVersion, version])
  const d = res.data
  // A failed first load shows the error instead of leaving every tile and the chart as skeletons.
  if (res.error && !d) return <Card><ErrorState error={res.error} onRetry={res.reload} /></Card>
  return (
    <div className="space-y-4">
      <StatGrid>
        <StatTile label={t('crashes.open')} value={formatNumber(d?.open)} tone={d?.open ? 'neg' : undefined} loading={!d} />
        <StatTile label={t('crashes.resolved')} value={formatNumber(d?.resolved)} tone="pos" loading={!d} />
        <StatTile label={t('crashes.last30')} value={formatNumber(d?.crashes_30d)} loading={!d} />
        <StatTile
          label={t('crashes.affected')}
          value={formatNumber(d?.items.reduce((s, c) => s + c.users_affected, 0))}
          hint={t('crashes.affectedHint')}
          loading={!d}
        />
        <StatTile label={t('crashes.latest')} value={d?.items[0] ? timeAgo(d.items[0].last_seen_at) : '—'} loading={!d} />
      </StatGrid>
      <Card>
        <CardHeader title={t('crashes.daily')} />
        <div className="px-4 pb-4 pt-3">
          {!d ? (
            <Skeleton className="h-44" />
          ) : (
            <TrendChart
              data={last30(d.daily)}
              series={[{ key: 'crashes', label: t('crashes.series'), slot: 3 }]}
              kind="bar"
              granularity="day"
              format={(v) => formatNumber(v)}
              formatAxis={(v) => formatNumber(v, { compact: true })}
              height={170}
              ariaLabel={t('crashes.daily')}
            />
          )}
        </div>
      </Card>
      <Card>
        <div className="flex items-center gap-2 border-b border-border p-3">
          <Segmented
            label={t('crashes.filter')}
            value={status}
            onChange={setStatus}
            options={[
              { value: 'open', label: t('crashes.open') },
              { value: 'resolved', label: t('crashes.resolved') },
              { value: 'all', label: t('crashes.all') },
            ]}
          />
        </div>
        {res.error && !d ? (
          <ErrorState error={res.error} onRetry={res.reload} />
        ) : !d ? (
          <div className="space-y-2 p-4">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : d.items.length === 0 ? (
          <EmptyState icon={<CheckCircle2 className="h-4 w-4" />} title={t('crashes.emptyTitle')} description={t('crashes.emptyBody')} className="py-14" />
        ) : (
          <DataTable
            caption={t('crashes.title')}
            rows={d.items}
            rowKey={(c) => c.id}
            onRowClick={(c) => setOpenId(c.id)}
            columns={[
              {
                key: 'title',
                header: t('crashes.colError'),
                cell: (c) => (
                  <div className="min-w-0">
                    <div className="max-w-[28rem] truncate font-mono text-xs text-fg">{c.title}</div>
                    <div className="text-2xs text-subtle">{c.application}</div>
                  </div>
                ),
              },
              {
                key: 'platform',
                header: t('users.colPlatform'),
                hideBelow: 'md',
                cell: (c) => (
                  <span className="inline-flex items-center gap-1.5 text-muted">
                    <PlatformIcon platform={c.platform} />
                    {platformLabel(c.platform, t('users.unknown'))} {c.last_version}
                  </span>
                ),
              },
              { key: 'events', header: t('crashes.colEvents'), align: 'right', cell: (c) => formatNumber(c.occurrences) },
              { key: 'users', header: t('crashes.colUsers'), align: 'right', hideBelow: 'md', cell: (c) => formatNumber(c.users_affected) },
              { key: 'seen', header: t('crashes.colLastSeen'), align: 'right', cell: (c) => timeAgo(c.last_seen_at) },
              { key: 'status', header: '', cell: (c) => (c.resolved ? <Badge tone="pos">{t('crashes.resolvedOne')}</Badge> : <Badge tone="neg">{t('crashes.openOne')}</Badge>) },
            ]}
          />
        )}
      </Card>
      <CrashModal id={openId} onClose={() => setOpenId(null)} onChanged={() => setVersion((v) => v + 1)} />
    </div>
  )
}

function CrashModal({ id, onClose, onChanged }: { id: number | null; onClose: () => void; onChanged: () => void }) {
  const { t } = useT()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [tick, setTick] = useState(0)
  const res = useApi(() => (id ? api.crash(id) : Promise.resolve(undefined)), [id, tick])
  const c = id ? res.data : undefined
  const run = async (fn: () => Promise<unknown>, msg: string, close = false) => {
    setBusy(true)
    try {
      await fn()
      toast(msg)
      onChanged()
      if (close) onClose()
      else setTick((x) => x + 1)
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy(false)
    }
  }
  const ev = c?.events[0]
  return (
    <Modal
      open={id !== null}
      onClose={onClose}
      title={t('crashes.detail')}
      size="lg"
      footer={
        c && (
          <>
            <Button variant="danger" size="sm" disabled={busy} icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />} onClick={() => run(() => api.deleteCrash(c.id), t('crashes.deletedMsg'), true)}>
              {t('crashes.delete')}
            </Button>
            <Button
              variant="primary"
              size="sm"
              loading={busy}
              icon={c.resolved ? <RotateCcw className="h-3.5 w-3.5" aria-hidden /> : <CheckCircle2 className="h-3.5 w-3.5" aria-hidden />}
              onClick={() => run(() => api.resolveCrash(c.id, !c.resolved), c.resolved ? t('crashes.reopenedMsg') : t('crashes.resolvedMsg'))}
            >
              {c.resolved ? t('crashes.reopen') : t('crashes.markResolved')}
            </Button>
          </>
        )
      }
    >
      {!c || c.id !== id ? (
        <Skeleton className="h-60" />
      ) : (
        <div className="space-y-4">
          <div className="flex items-start gap-2">
            <Bug className="mt-0.5 h-4 w-4 shrink-0 text-neg" aria-hidden />
            <p className="break-words font-mono text-[13px] text-fg">{c.title}</p>
          </div>
          <div className="grid grid-cols-2 gap-3 text-xs sm:grid-cols-4">
            <div><div className="text-subtle">{t('crashes.colEvents')}</div><div className="tabular text-fg">{formatNumber(c.occurrences)}</div></div>
            <div><div className="text-subtle">{t('crashes.colUsers')}</div><div className="tabular text-fg">{formatNumber(c.users_affected)}</div></div>
            <div><div className="text-subtle">{t('crashes.firstSeen')}</div><div className="text-fg">{formatDateTime(c.first_seen_at)}</div></div>
            <div><div className="text-subtle">{t('crashes.colLastSeen')}</div><div className="text-fg">{formatDateTime(c.last_seen_at)}</div></div>
          </div>
          {c.versions.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {c.versions.map((v) => (
                <Badge key={v.version}>
                  {v.version || '—'} · {formatNumber(v.count)}
                </Badge>
              ))}
            </div>
          )}
          {ev && (
            <section>
              <h3 className="mb-1.5 text-xs font-medium text-muted">
                {t('crashes.latestEvent', { device: ev.device || '—', user: ev.user || t('feedback.anonymous') })}
              </h3>
              <pre className="scrollbar-thin max-h-72 overflow-auto rounded-md bg-surface-2 p-3 text-2xs leading-relaxed text-muted" dir="ltr">
                {ev.message}
                {ev.stack_trace ? `\n\n${ev.stack_trace}` : ''}
              </pre>
            </section>
          )}
          {c.events.length > 1 && (
            <section>
              <h3 className="mb-1.5 text-xs font-medium text-muted">{t('crashes.recent')}</h3>
              <ul className="space-y-1 text-xs text-muted">
                {c.events.slice(1, 10).map((e) => (
                  <li key={e.id} className="flex justify-between gap-3">
                    <span className="truncate">{e.user || t('feedback.anonymous')} · {e.device || e.platform}</span>
                    <span className="shrink-0 text-subtle">{e.app_version} · {formatDateTime(e.at)}</span>
                  </li>
                ))}
              </ul>
            </section>
          )}
        </div>
      )}
    </Modal>
  )
}
