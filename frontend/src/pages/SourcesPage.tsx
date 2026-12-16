import { Share2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ProGate } from '@/components/audience/ProGate'
import { StatGrid, StatTile } from '@/components/audience/StatTile'
import { TrackedLinks } from '@/components/audience/TrackedLinks'
import { BarList } from '@/components/charts/BarList'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardHeader } from '@/components/ui/Card'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { DataTable } from '@/components/ui/Table'
import { useFilters } from '@/context/FiltersContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { toBreakdown } from '@/lib/audience'
import { formatNumber, formatPercent } from '@/lib/format'

type Days = '7' | '30' | '90'

/** Channels need this many new users before their conversion rate is called the best. */
const MIN_SAMPLE = 10

/** "google_play" → "Google Play" for channels without a translation. */
function prettySource(s: string) {
  return s
    .split(/[_\-\s]+/)
    .filter(Boolean)
    .map((w) => w.charAt(0).toUpperCase() + w.slice(1))
    .join(' ')
}

export default function SourcesPage() {
  const { t } = useT()
  return (
    <>
      <PageHeader title={t('sources.title')} description={t('sources.desc')} filters dateFilter={false} />
      <ProGate feature="sources">
        <SourcesContent />
      </ProGate>
    </>
  )
}

function SourcesContent() {
  const { appId } = useFilters()
  const { dataVersion } = useWorkspace()
  const { t, tx } = useT()
  const [days, setDays] = useState<Days>('30')
  const res = useApi(() => api.sources(appId, Number(days)), [appId, days, dataVersion])
  useEffect(() => {
    if (res.data && window.location.hash === '#links') document.getElementById('links')?.scrollIntoView({ behavior: 'smooth' })
  }, [res.data])
  const d = res.data
  const label = (s: string) => (s ? tx(`sources.name.${s}`, prettySource(s)) : t('sources.unknown'))
  // Known channels only; ties go to the larger channel, then the better converting one, then by name.
  const known = d?.rows.filter((r) => r.source) ?? []
  const top = [...known].sort((a, b) => b.users - a.users || (b.conversion ?? 0) - (a.conversion ?? 0) || a.source.localeCompare(b.source))[0]
  const best = known
    .filter((r) => r.users >= MIN_SAMPLE)
    .sort((a, b) => (b.conversion ?? 0) - (a.conversion ?? 0) || b.users - a.users)[0]
  return (
    <div className="space-y-4">
      <div className="flex justify-end">
        <Segmented
          label={t('sources.window')}
          value={days}
          onChange={setDays}
          options={[
            { value: '7', label: t('sources.days', { n: 7 }) },
            { value: '30', label: t('sources.days', { n: 30 }) },
            { value: '90', label: t('sources.days', { n: 90 }) },
          ]}
        />
      </div>
      {res.error && !d ? (
        <Card><ErrorState error={res.error} onRetry={res.reload} /></Card>
      ) : (
        <>
          <StatGrid>
            <StatTile label={t('sources.newUsers')} value={formatNumber(d?.total)} loading={!d} />
            <StatTile label={t('sources.channels')} value={formatNumber(d?.rows.length)} loading={!d} />
            <StatTile
              label={t('sources.top')}
              value={top ? label(top.source) : '—'}
              hint={top && t('sources.usersN', { n: formatNumber(top.users) })}
              loading={!d}
            />
            <StatTile
              label={t('sources.bestConversion')}
              value={best ? label(best.source) : '—'}
              hint={best ? t('sources.bestHint', { pct: formatPercent(best.conversion), n: formatNumber(best.users) }) : t('sources.bestMin', { n: MIN_SAMPLE })}
              tone="accent"
              loading={!d}
            />
            <StatTile label={t('sources.campaigns')} value={formatNumber(d?.campaigns.length)} loading={!d} />
          </StatGrid>
          <Card>
            <CardHeader title={t('sources.tableTitle')} description={t('sources.tableDesc')} />
            {!d ? (
              <div className="space-y-2 p-4">
                <Skeleton className="h-9" />
                <Skeleton className="h-9" />
              </div>
            ) : d.rows.length === 0 ? (
              <EmptyState icon={<Share2 className="h-4 w-4" />} title={t('sources.emptyTitle')} description={t('sources.emptyBody')} />
            ) : (
              <DataTable
                caption={t('sources.tableTitle')}
                rows={d.rows}
                rowKey={(r) => r.source || '-'}
                columns={[
                  { key: 'source', header: t('sources.colSource'), cell: (r) => <span className="font-medium">{label(r.source)}</span> },
                  { key: 'users', header: t('sources.colUsers'), align: 'right', cell: (r) => formatNumber(r.users) },
                  { key: 'share', header: t('sources.colShare'), align: 'right', hideBelow: 'md', cell: (r) => formatPercent(d.total ? r.users / d.total : null) },
                  { key: 'active', header: t('sources.colRetention'), align: 'right', cell: (r) => formatPercent(r.retention) },
                  { key: 'returning', header: t('sources.colReturning'), align: 'right', hideBelow: 'lg', cell: (r) => formatNumber(r.returning) },
                  { key: 'sessions', header: t('sources.colSessions'), align: 'right', hideBelow: 'lg', cell: (r) => r.avg_sessions.toFixed(1) },
                  { key: 'premium', header: t('sources.colPremium'), align: 'right', cell: (r) => formatNumber(r.premium) },
                  { key: 'conv', header: t('sources.colConversion'), align: 'right', cell: (r) => <span className="text-accent">{formatPercent(r.conversion)}</span> },
                ]}
              />
            )}
          </Card>
          <TrackedLinks appId={appId} />
          <div className="grid gap-4 lg:grid-cols-2">
            <Card>
              <CardHeader title={t('sources.campaignsTitle')} />
              <div className="p-4">
                <BarList
                  showChange={false}
                  format={(v) => formatNumber(v)}
                  emptyMessage={t('sources.noCampaigns')}
                  items={toBreakdown((d?.campaigns ?? []).map((c) => ({ key: `${c.source}/${c.campaign}`, value: c.users, label: `${label(c.source)} · ${c.campaign}` })))}
                />
              </div>
            </Card>
            <Card>
              <CardHeader title={t('sources.eventsTitle')} description={t('sources.eventsDesc')} />
              <div className="p-4">
                <BarList
                  showChange={false}
                  format={(v) => formatNumber(v)}
                  emptyMessage={t('sources.noEvents')}
                  items={toBreakdown((d?.events ?? []).map((e) => ({ key: e.name, value: e.count })))}
                />
              </div>
            </Card>
          </div>
        </>
      )}
    </div>
  )
}
