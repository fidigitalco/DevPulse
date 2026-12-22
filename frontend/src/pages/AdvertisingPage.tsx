import { Link2 } from 'lucide-react'
import { Link } from 'react-router-dom'
import { Assumptions } from '@/components/Assumptions'
import { BarList } from '@/components/charts/BarList'
import { ChartCard } from '@/components/charts/ChartCard'
import { KpiGrid } from '@/components/charts/KpiCard'
import { useChartTheme } from '@/components/charts/theme'
import { PageHeader } from '@/components/layout/PageHeader'
import { NoDataState } from '@/components/NoDataState'
import { AppIcon } from '@/components/ui/AppIcon'
import { Card, CardHeader } from '@/components/ui/Card'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { ChangeCell, DataTable } from '@/components/ui/Table'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useAnalytics, useMoneyFormatters } from '@/hooks/useAnalytics'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatMoney, formatNumber, formatPercent } from '@/lib/format'

export default function AdvertisingPage() {
  const { data, error, loading, fetching, reload } = useAnalytics(api.advertising)
  const { money, moneyAxis, count, countAxis, currency } = useMoneyFormatters()
  const { apps } = useWorkspace()
  const theme = useChartTheme()
  const { t } = useT()
  const byId = new Map(apps?.map((a) => [String(a.id), a]))
  const precise = (v: number) => formatMoney(v, currency, { precise: true })

  const header = (
    <PageHeader
      title={t('ads.title')}
      description={t('ads.desc')}
      filters
      fetching={fetching && !loading}
    />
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
        <div className="space-y-4">
          <NoDataState what="advertising" />
          <LinksCallout />
        </div>
      </>
    )

  return (
    <>
      {header}
      <div className="space-y-4">
        <LinksCallout />
        <KpiGrid kpis={data?.kpis} currency={currency} period={data?.period} loading={loading} count={5} />
        <div className="grid gap-4 xl:grid-cols-3">
          <ChartCard
            className="xl:col-span-2"
            title={t('ads.earnings')}
            data={data?.series}
            series={[{ key: 'earnings', label: t('series.earnings'), slot: 2 }]}
            kind="bar"
            format={money}
            formatAxis={moneyAxis}
            loading={loading}
          />
          <Card>
            <CardHeader title={t('ads.byApp')} description={t('ads.byAppDesc')} />
            <div className="p-4">
              {loading ? <Skeleton className="h-32" /> : <BarList items={data!.breakdowns.applications} format={money} color={theme.series[2]} />}
            </div>
          </Card>
        </div>
        <div className="grid gap-4 lg:grid-cols-3">
          <ChartCard
            title={t('ads.impressions')}
            data={data?.series}
            series={[{ key: 'impressions', label: t('series.impressions'), slot: 1 }]}
            kind="area"
            format={count}
            formatAxis={countAxis}
            loading={loading}
            height={200}
            showGranularity={false}
          />
          <ChartCard
            title={t('ads.ecpm')}
            data={data?.series}
            series={[{ key: 'ecpm', label: t('series.ecpm'), slot: 3 }]}
            kind="line"
            format={precise}
            formatAxis={precise}
            loading={loading}
            height={200}
            showGranularity={false}
          />
          <ChartCard
            title={t('ads.ctr')}
            data={data?.series}
            series={[{ key: 'ctr', label: t('series.ctr'), slot: 0 }]}
            kind="line"
            format={(v) => formatPercent(v, 2)}
            formatAxis={(v) => formatPercent(v, 1)}
            loading={loading}
            height={200}
            showGranularity={false}
          />
        </div>
        {data && (data.breakdowns.networks?.length ?? 0) > 1 && (
          <Card>
            <CardHeader title={t('ads.byNetwork')} />
            <div className="pt-2">
              <DataTable
                caption={t('ads.byNetwork')}
                rows={data.breakdowns.networks}
                rowKey={(r) => r.key}
                columns={[
                  { key: 'name', header: t('ads.byNetwork'), cell: (r) => <span className="font-medium">{r.label}</span> },
                  { key: 'imp', header: t('col.impressions'), align: 'right', hideBelow: 'sm', cell: (r) => count(Number(r.extra.impressions)) },
                  {
                    key: 'clk',
                    header: t('col.clicks'),
                    align: 'right',
                    hideBelow: 'md',
                    cell: (r) => (r.extra.clicks == null ? '—' : count(Number(r.extra.clicks))),
                  },
                  { key: 'ecpm', header: 'eCPM', align: 'right', cell: (r) => (r.extra.ecpm == null ? '—' : precise(Number(r.extra.ecpm))) },
                  { key: 'val', header: t('series.earnings'), align: 'right', cell: (r) => <span className="font-medium">{money(r.value)}</span> },
                ]}
              />
            </div>
          </Card>
        )}
        <Card>
          <CardHeader title={t('ads.perf')} />
          <div className="pt-2">
            {loading || !data ? (
              <div className="space-y-2 p-4">
                {[0, 1, 2].map((i) => (
                  <Skeleton key={i} className="h-8" />
                ))}
              </div>
            ) : !data.breakdowns.applications.length ? (
              <p className="p-8 text-center text-xs text-subtle">{t('ads.noApps')}</p>
            ) : (
              <DataTable
                caption={t('ads.perf')}
                rows={data.breakdowns.applications}
                rowKey={(r) => r.key}
                columns={[
                  {
                    key: 'app',
                    header: t('col.application'),
                    cell: (r) => {
                      const a = byId.get(r.key)
                      return (
                        <span className="flex items-center gap-2.5">
                          {a && <AppIcon icon={a.icon} color={a.color} size="sm" />}
                          <Link to={`/applications/${r.key}`} className="font-medium hover:underline">
                            {r.label}
                          </Link>
                        </span>
                      )
                    },
                  },
                  { key: 'imp', header: t('col.impressions'), align: 'right', hideBelow: 'sm', cell: (r) => formatNumber(Number(r.extra.impressions ?? 0)) },
                  { key: 'clk', header: t('col.clicks'), align: 'right', hideBelow: 'md', cell: (r) => formatNumber(Number(r.extra.clicks ?? 0)) },
                  { key: 'ctr', header: t('col.ctr'), align: 'right', hideBelow: 'md', cell: (r) => formatPercent(r.extra.ctr === null ? null : Number(r.extra.ctr), 2) },
                  { key: 'ecpm', header: t('col.ecpm'), align: 'right', cell: (r) => (r.extra.ecpm === null ? '—' : precise(Number(r.extra.ecpm))) },
                  { key: 'earn', header: t('col.earnings'), align: 'right', cell: (r) => <span className="font-medium">{money(r.value)}</span> },
                  { key: 'ch', header: t('col.change'), align: 'right', cell: (r) => <ChangeCell value={r.previous ? (r.value - r.previous) / r.previous : null} /> },
                ]}
              />
            )}
          </div>
        </Card>
        {data && <Assumptions items={data.assumptions} />}
      </div>
    </>
  )
}

function LinksCallout() {
  const { t } = useT()
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-lg border border-accent/25 bg-accent/5 p-3.5 text-xs leading-relaxed text-muted">
      <Link2 className="h-4 w-4 shrink-0 text-accent" aria-hidden />
      <p className="min-w-[200px] flex-1">
        <span className="font-medium text-fg">{t('ads.linksTitle')}</span> {t('ads.linksBody')}
      </p>
      <Link to="/sources#links" className="font-medium text-accent hover:underline">
        {t('ads.linksCta')} →
      </Link>
    </div>
  )
}
