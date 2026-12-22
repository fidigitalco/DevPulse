import { Crown } from 'lucide-react'
import { PlatformIcon, PremiumBadge } from '@/components/audience/labels'
import { ProGate } from '@/components/audience/ProGate'
import { StatGrid, StatTile } from '@/components/audience/StatTile'
import { BarList } from '@/components/charts/BarList'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardHeader } from '@/components/ui/Card'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { DataTable } from '@/components/ui/Table'
import { useFilters } from '@/context/FiltersContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { platformLabel, toBreakdown } from '@/lib/audience'
import { formatDate, formatNumber, formatPercent, timeAgo } from '@/lib/format'

export default function PremiumPage() {
  const { t } = useT()
  return (
    <>
      <PageHeader title={t('premium.title')} description={t('premium.desc')} filters dateFilter={false} />
      <ProGate feature="premium">
        <PremiumContent />
      </ProGate>
    </>
  )
}

function PremiumContent() {
  const { appId } = useFilters()
  const { dataVersion } = useWorkspace()
  const { t } = useT()
  const res = useApi(() => api.premium(appId), [appId, dataVersion])
  const d = res.data
  if (res.error && !d) return <Card><ErrorState error={res.error} onRetry={res.reload} /></Card>
  return (
    <div className="space-y-4">
      <StatGrid>
        <StatTile label={t('premium.count')} value={formatNumber(d?.premium_count)} tone="accent" loading={!d} />
        <StatTile
          label={t('premium.conversion')}
          value={formatPercent(d?.conversion)}
          hint={d && t('premium.paidHint', { paid: formatNumber(d.paying_count), n: formatNumber(d.total_users) })}
          loading={!d}
        />
        <StatTile label={t('users.premium.store')} value={formatNumber(d?.breakdown.store)} loading={!d} />
        <StatTile label={t('users.premium.trial')} value={formatNumber(d?.breakdown.trial)} tone="pos" loading={!d} />
        <StatTile label={t('premium.expiring')} value={formatNumber(d?.expiring_7d)} tone="warn" loading={!d} />
      </StatGrid>
      <div className="grid gap-4 lg:grid-cols-3">
        <Card>
          <CardHeader title={t('premium.breakdown')} description={t('premium.breakdownDesc')} />
          <div className="p-4">
            {!d ? (
              <Skeleton className="h-24" />
            ) : (
              <BarList
                showChange={false}
                format={(v) => formatNumber(v)}
                items={toBreakdown(
                  (['store', 'trial', 'grant'] as const).map((k) => ({ key: k, value: d.breakdown[k], label: t(`users.premium.${k}`) })),
                )}
              />
            )}
          </div>
        </Card>
        <Card className="lg:col-span-2">
          <CardHeader title={t('premium.listTitle')} description={d && t('users.count', { n: formatNumber(d.users.length) })} />
          {!d ? (
            <div className="space-y-2 p-4">
              <Skeleton className="h-9" />
              <Skeleton className="h-9" />
            </div>
          ) : d.users.length === 0 ? (
            <EmptyState icon={<Crown className="h-4 w-4" />} title={t('premium.emptyTitle')} description={t('premium.emptyBody')} />
          ) : (
            <DataTable
              caption={t('premium.listTitle')}
              rows={d.users}
              rowKey={(u) => u.id}
              columns={[
                {
                  key: 'user',
                  header: t('users.colUser'),
                  cell: (u) => (
                    <div className="min-w-0">
                      <div className="max-w-[14rem] truncate font-medium">{u.name || u.email || u.external_id}</div>
                      <div className="max-w-[14rem] truncate text-2xs text-subtle">{u.application}</div>
                    </div>
                  ),
                },
                { key: 'source', header: t('premium.colSource'), cell: (u) => <PremiumBadge source={u.premium_source} label={t(`users.premium.${u.premium_source || 'store'}`)} /> },
                {
                  key: 'platform',
                  header: t('users.colPlatform'),
                  hideBelow: 'md',
                  cell: (u) => (
                    <span className="inline-flex items-center gap-1.5 text-muted">
                      <PlatformIcon platform={u.platform} />
                      {platformLabel(u.platform, t('users.unknown'))}
                    </span>
                  ),
                },
                { key: 'until', header: t('premium.colUntil'), hideBelow: 'md', cell: (u) => (u.premium_until ? formatDate(u.premium_until, true) : t('premium.noEnd')) },
                { key: 'seen', header: t('users.colLastSeen'), align: 'right', cell: (u) => timeAgo(u.last_seen_at) },
              ]}
            />
          )}
        </Card>
      </div>
    </div>
  )
}
