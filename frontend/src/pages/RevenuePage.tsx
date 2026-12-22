import { useState } from 'react'
import { Link } from 'react-router-dom'
import { Assumptions } from '@/components/Assumptions'
import { BarList } from '@/components/charts/BarList'
import { ChartCard } from '@/components/charts/ChartCard'
import { KpiGrid } from '@/components/charts/KpiCard'
import { activeSources, SOURCE_LABEL, SOURCE_SLOT, useChartTheme } from '@/components/charts/theme'
import type { SeriesDef } from '@/components/charts/TrendChart'
import { Waterfall } from '@/components/charts/Waterfall'
import { PageHeader } from '@/components/layout/PageHeader'
import { NoDataState } from '@/components/NoDataState'
import { AppIcon } from '@/components/ui/AppIcon'
import { Card, CardHeader } from '@/components/ui/Card'
import { Segmented } from '@/components/ui/Segmented'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { ChangeCell, DataTable } from '@/components/ui/Table'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useAnalytics, useMoneyFormatters } from '@/hooks/useAnalytics'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatPercent } from '@/lib/format'
import type { BreakdownItem } from '@/lib/types'


export default function RevenuePage() {
  const { data, error, loading, fetching, reload } = useAnalytics(api.revenue)
  const { money, moneyAxis, currency } = useMoneyFormatters()
  const theme = useChartTheme()
  const [view, setView] = useState<'history' | 'source' | 'deductions'>('history')
  const { t, tx } = useT()
  const HIST: SeriesDef[] = [
    { key: 'gross', label: t('series.gross'), slot: 0 },
    { key: 'net', label: t('series.net'), slot: 1 },
  ]
  const DEDUCTIONS: SeriesDef[] = [
    { key: 'commissions', label: t('series.commissions'), slot: 1 },
    { key: 'refunds', label: t('series.refunds'), slot: 2 },
  ]
  const BY_SOURCE: SeriesDef[] = activeSources(data?.breakdowns.sources).map((k) => ({ key: k, label: tx(`source.${k}`, SOURCE_LABEL[k]), slot: SOURCE_SLOT[k] }))

  const header = (
    <PageHeader title={t('rev.title')} description={t('rev.desc')} filters fetching={fetching && !loading} />
  )
  if (error && !data)
    return (
      <>
        {header}
        <Card>
          <ErrorState error={error} onRetry={reload} />
        </Card>
      </>
    )
  if (data && !data.status.has_data)
    return (
      <>
        {header}
        <NoDataState what="revenue" />
      </>
    )

  const chart = {
    history: { series: HIST, kind: 'area' as const, title: t('rev.historyTitle'), desc: t('rev.historyDesc') },
    source: { series: BY_SOURCE, kind: 'stacked' as const, title: t('rev.sourceTitle'), desc: t('rev.sourceDesc') },
    deductions: { series: DEDUCTIONS, kind: 'stacked' as const, title: t('rev.deductionsTitle'), desc: t('rev.deductionsDesc') },
  }[view]

  return (
    <>
      {header}
      <div className="space-y-4">
        <KpiGrid kpis={data?.kpis} currency={currency} period={data?.period} loading={loading} />
        <div className="grid gap-4 xl:grid-cols-3">
          <ChartCard
            className="xl:col-span-2"
            title={chart.title}
            description={chart.desc}
            data={data?.series}
            series={chart.series}
            kind={chart.kind}
            format={money}
            formatAxis={moneyAxis}
            loading={loading}
            height={300}
            actions={
              <Segmented
                label={t('rev.view')}
                options={[
                  { value: 'history', label: t('rev.history') },
                  { value: 'source', label: t('rev.sources') },
                  { value: 'deductions', label: t('rev.deductions') },
                ]}
                value={view}
                onChange={setView}
              />
            }
          />
          <div className="space-y-4">
            <Card>
              <CardHeader title={t('rev.grossToNet')} description={t('rev.whereMoney')} />
              <div className="p-4">{loading ? <Skeleton className="h-40" /> : <Waterfall items={data!.breakdowns.waterfall} format={money} />}</div>
            </Card>
            <Card>
              <CardHeader title={t('rev.byType')} />
              <div className="p-4">
                {loading ? <Skeleton className="h-24" /> : <BarList items={data!.breakdowns.types} format={money} color={theme.series[0]} labelPrefix="rtype" />}
              </div>
            </Card>
          </div>
        </div>

        <BreakdownTable
          title={t('rev.byApp')}
          items={data?.breakdowns.applications}
          loading={loading}
          linkApps
        />
        <BreakdownTable title={t('rev.bySource')} items={data?.breakdowns.sources} loading={loading} />
        {data && <Assumptions items={data.assumptions} />}
      </div>
    </>
  )
}


function BreakdownTable({
  title,
  items,
  loading,
  linkApps,
}: {
  title: string
  items: BreakdownItem[] | undefined
  loading: boolean
  linkApps?: boolean
}) {
  const { money } = useMoneyFormatters()
  const { apps } = useWorkspace()
  const { t, tx } = useT()
  const byId = new Map(apps?.map((a) => [String(a.id), a]))
  const n = (r: BreakdownItem, k: string) => Number(r.extra[k] ?? 0)
  return (
    <Card>
      <CardHeader title={title} description={t('rev.tableDesc')} />
      <div className="pt-2">
        {loading || !items ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-8" />
            ))}
          </div>
        ) : !items.length ? (
          <p className="p-8 text-center text-xs text-subtle">{t('rev.noRevenue')}</p>
        ) : (
          <DataTable
            caption={title}
            rows={items}
            rowKey={(r) => r.key}
            columns={[
              {
                key: 'label',
                header: linkApps ? t('col.application') : t('col.source'),
                cell: (r) => {
                  const app = linkApps ? byId.get(r.key) : undefined
                  return linkApps ? (
                    <span className="flex items-center gap-2.5">
                      {app && <AppIcon icon={app.icon} color={app.color} size="sm" />}
                      <Link className="font-medium hover:underline" to={`/applications/${r.key}`}>
                        {r.label}
                      </Link>
                    </span>
                  ) : (
                    <span className="font-medium">{tx(`source.${r.key}`, r.label)}</span>
                  )
                },
              },
              { key: 'gross', header: t('col.gross'), align: 'right', cell: (r) => money(r.value) },
              { key: 'refunds', header: t('col.refunds'), align: 'right', hideBelow: 'md', cell: (r) => <span className="text-muted">{money(n(r, 'refunds'))}</span> },
              {
                key: 'commissions',
                header: t('col.commissions'),
                align: 'right',
                hideBelow: 'md',
                cell: (r) => <span className="text-muted">{money(n(r, 'commissions'))}</span>,
              },
              { key: 'net', header: t('col.net'), align: 'right', cell: (r) => <span className="font-medium">{money(n(r, 'net'))}</span> },
              { key: 'share', header: t('col.share'), align: 'right', hideBelow: 'sm', cell: (r) => <span className="text-muted">{formatPercent(r.share)}</span> },
              { key: 'growth', header: t('col.growth'), align: 'right', cell: (r) => <ChangeCell value={r.previous ? (r.value - r.previous) / r.previous : null} /> },
            ]}
          />
        )}
      </div>
    </Card>
  )
}
