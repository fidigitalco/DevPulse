import { ArrowRight } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { BarList } from '@/components/charts/BarList'
import { ChartCard } from '@/components/charts/ChartCard'
import { KpiGrid } from '@/components/charts/KpiCard'
import { activeSources, SOURCE_LABEL, SOURCE_ORDER, SOURCE_SLOT, useChartTheme } from '@/components/charts/theme'
import type { SeriesDef } from '@/components/charts/TrendChart'
import { Waterfall } from '@/components/charts/Waterfall'
import { InsightCard } from '@/components/InsightCard'
import { UpgradeButton } from '@/components/audience/ProGate'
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
import { OnboardingChecklist } from '@/onboarding/OnboardingChecklist'
import { api } from '@/lib/api'
import { useHasFeature } from '@/lib/audience'
import { formatNumber, formatPercent, formatRange } from '@/lib/format'
import type { BreakdownItem } from '@/lib/types'


export default function DashboardPage() {
  const { data, error, loading, fetching, reload } = useAnalytics(api.dashboard)
  const { money, moneyAxis, currency } = useMoneyFormatters()
  const theme = useChartTheme()
  const [mode, setMode] = useState<'total' | 'source'>('total')
  const { t, tx, lang } = useT()
  const hasInsights = useHasFeature('insights')
  const insights = useAnalytics((q) => (hasInsights ? api.insights({ ...q, lang: lang.code }) : Promise.resolve(undefined)), { refetchOn: hasInsights })
  const TOTAL_SERIES: SeriesDef[] = [
    { key: 'gross', label: t('series.gross'), slot: 0 },
    { key: 'net', label: t('series.net'), slot: 1 },
  ]
  const SOURCE_SERIES: SeriesDef[] = activeSources(data?.breakdowns.sources).map((k) => ({ key: k, label: tx(`source.${k}`, SOURCE_LABEL[k]), slot: SOURCE_SLOT[k] }))

  const header = (
    <>
      <PageHeader
        title={t('dash.title')}
        description={data ? t('dash.descPeriod', { range: formatRange(data.period.start, data.period.end) }) : t('dash.desc')}
        filters
        fetching={fetching && !loading}
      />
      <OnboardingChecklist />
    </>
  )

  if (error && !data) {
    return (
      <>
        {header}
        <Card>
          <ErrorState error={error} onRetry={reload} />
        </Card>
      </>
    )
  }

  if (data && !data.status.has_data) {
    return (
      <>
        {header}
        <NoDataState />
      </>
    )
  }

  const sources = data?.breakdowns.sources ?? []
  return (
    <>
      {header}
      <div className="space-y-4">
        <KpiGrid kpis={data?.kpis} currency={currency} period={data?.period} loading={loading} />

        <div className="grid gap-4 xl:grid-cols-3">
          <ChartCard
            className="xl:col-span-2"
            title={t('dash.revenue')}
            description={mode === 'total' ? t('dash.revenueTotalDesc') : t('dash.revenueSourceDesc')}
            data={data?.series}
            series={mode === 'total' ? TOTAL_SERIES : SOURCE_SERIES}
            kind={mode === 'total' ? 'area' : 'stacked'}
            format={money}
            formatAxis={moneyAxis}
            loading={loading}
            height={(data?.breakdowns.waterfall.length ?? 0) > 4 ? 390 : 280}
            actions={
              <Segmented
                label={t('dash.mode')}
                options={[
                  { value: 'total', label: t('dash.modeTotal') },
                  { value: 'source', label: t('dash.modeSource') },
                ]}
                value={mode}
                onChange={setMode}
              />
            }
          />
          <Card>
            <CardHeader title={t('dash.sources')} description={t('dash.sourcesDesc')} />
            <div className="px-4 pb-4 pt-4">
              {loading ? (
                <SkeletonList />
              ) : (
                <BarList
                  items={sources}
                  format={money}
                  labelPrefix="source"
                  colorFor={(i) => theme.series[SOURCE_SLOT[i.key] ?? 0]}
                />
              )}
            </div>
            <div className="border-t border-border px-4 pb-4 pt-3.5">
              <h3 className="mb-3 text-[13px] font-medium">{t('dash.grossToNet')}</h3>
              {loading || !data ? <Skeleton className="h-32" /> : <Waterfall items={data.breakdowns.waterfall ?? []} format={money} />}
            </div>
          </Card>
        </div>

        <div className="grid gap-4 xl:grid-cols-5">
          <Card className="xl:col-span-2">
            <CardHeader title={t('dash.platform')} description={t('dash.platformDesc')} />
            <div className="px-2 pb-4 pt-3">
              {loading ? <Skeleton className="mx-2 h-[240px]" /> : <PlatformComparison items={sources} format={money} axis={moneyAxis} />}
            </div>
          </Card>
          <TopApps items={data?.breakdowns.applications} loading={loading} />
        </div>

        <Card>
          <CardHeader
            title={t('dash.insights')}
            description={t('dash.insightsDesc')}
            actions={
              <Link to="/insights" className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
                {t('dash.allInsights')} <ArrowRight className="h-3 w-3 rtl:rotate-180" aria-hidden />
              </Link>
            }
          />
          <div className="grid gap-3 p-4 md:grid-cols-3">
            {!hasInsights ? (
              <div className="flex flex-wrap items-center justify-between gap-3 md:col-span-3">
                <p className="text-[13px] text-muted">{t('pro.lockedTitle', { module: t('nav.insights') })}</p>
                <UpgradeButton />
              </div>
            ) : insights.loading ? (
              [0, 1, 2].map((i) => <Skeleton key={i} className="h-20" />)
            ) : insights.error ? (
              <p className="text-xs text-neg md:col-span-3">{insights.error.message}</p>
            ) : insights.data?.insights.length ? (
              insights.data.insights.slice(0, 3).map((i) => <InsightCard key={i.id} insight={i} compact />)
            ) : (
              <p className="text-xs text-subtle md:col-span-3">{t('dash.noInsights')}</p>
            )}
          </div>
        </Card>
      </div>
    </>
  )
}

function SkeletonList() {
  return (
    <div className="space-y-4">
      {[0, 1, 2, 3].map((i) => (
        <div key={i}>
          <Skeleton className="h-3 w-full" />
          <Skeleton className="mt-2 h-1.5 w-full" />
        </div>
      ))}
    </div>
  )
}

function PlatformComparison({ items, format, axis }: { items: BreakdownItem[]; format: (v: number) => string; axis: (v: number, max: number) => string }) {
  const theme = useChartTheme()
  const { t, tx, lang } = useT()
  const rtl = lang.dir === 'rtl'
  const rows = SOURCE_ORDER.map((k) => items.find((i) => i.key === k))
    .filter((i): i is BreakdownItem => !!i)
    .map((i) => ({ name: tx(`source.${i.key}`, i.label), current: i.value, previous: i.previous ?? 0 }))
  if (!rows.length) return <p className="py-10 text-center text-xs text-subtle">{t('dash.noPlatform')}</p>
  const max = Math.max(0, ...rows.map((r) => Math.max(Math.abs(r.current), Math.abs(r.previous))))
  return (
    <>
      <ul className="mb-2 flex gap-4 px-2 text-xs text-muted">
        <li className="flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm" style={{ background: theme.series[0] }} aria-hidden /> {t('dash.thisPeriod')}
        </li>
        <li className="flex items-center gap-1.5">
          <span className="h-2 w-2 rounded-sm" style={{ background: theme.axis }} aria-hidden /> {t('dash.prevPeriod')}
        </li>
      </ul>
      <div className="h-[240px]" role="img" aria-label={t('dash.platformAria')}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} margin={{ top: 8, right: 8, left: 0, bottom: 0 }} barGap={2} barCategoryGap="28%">
            <CartesianGrid vertical={false} stroke={theme.grid} />
            <XAxis dataKey="name" reversed={rtl} tick={{ fill: theme.axis, fontSize: 11 }} tickLine={false} axisLine={{ stroke: theme.grid }} />
            <YAxis tickFormatter={(v: number) => axis(v, max)} allowDecimals={false} orientation={rtl ? 'right' : 'left'} tick={{ fill: theme.axis, fontSize: 11 }} tickLine={false} axisLine={false} width={56} />
            <Tooltip
              cursor={{ fill: theme.grid, opacity: 0.6 }}
              isAnimationActive={false}
              content={({ active, payload, label }) =>
                active && payload?.length ? (
                  <div className="rounded-md border border-border-strong bg-surface-2/95 px-3 py-2 text-xs shadow-xl">
                    <div className="mb-1 font-medium">{label}</div>
                    {payload.map((p) => (
                      <div key={String(p.dataKey)} className="flex justify-between gap-6 text-muted">
                        <span>{p.dataKey === 'current' ? t('dash.thisPeriod') : t('dash.prevPeriod')}</span>
                        <span className="tabular font-medium text-fg">{format(Number(p.value))}</span>
                      </div>
                    ))}
                  </div>
                ) : null
              }
            />
            <Bar dataKey="previous" fill={theme.axis} fillOpacity={0.45} radius={[3, 3, 0, 0]} maxBarSize={28} />
            <Bar dataKey="current" fill={theme.series[0]} radius={[3, 3, 0, 0]} maxBarSize={28} />
          </BarChart>
        </ResponsiveContainer>
      </div>
    </>
  )
}

function TopApps({ items, loading }: { items: BreakdownItem[] | undefined; loading: boolean }) {
  const { apps } = useWorkspace()
  const { money } = useMoneyFormatters()
  const navigate = useNavigate()
  const { t } = useT()
  const byId = new Map(apps?.map((a) => [String(a.id), a]))
  return (
    <Card className="xl:col-span-3">
      <CardHeader
        title={t('dash.topApps')}
        description={t('dash.topAppsDesc')}
        actions={
          <Link to="/applications" className="inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
            {t('common.manage')} <ArrowRight className="h-3 w-3 rtl:rotate-180" aria-hidden />
          </Link>
        }
      />
      <div className="pt-2">
        {loading || !items ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-8" />
            ))}
          </div>
        ) : !items.length ? (
          <p className="p-8 text-center text-xs text-subtle">{t('dash.noAppRevenue')}</p>
        ) : (
          <DataTable
            caption={t('dash.topApps')}
            rows={items}
            rowKey={(r) => r.key}
            onRowClick={(r) => navigate(`/applications/${r.key}`)}
            columns={[
              {
                key: 'name',
                header: t('col.application'),
                cell: (r) => {
                  const app = byId.get(r.key)
                  return (
                    <span className="flex items-center gap-2.5">
                      {app && <AppIcon icon={app.icon} color={app.color} size="sm" />}
                      <Link to={`/applications/${r.key}`} className="font-medium text-fg hover:underline" onClick={(e) => e.stopPropagation()}>
                        {r.label}
                      </Link>
                    </span>
                  )
                },
              },
              { key: 'gross', header: t('col.gross'), align: 'right', cell: (r) => money(r.value) },
              { key: 'net', header: t('col.net'), align: 'right', hideBelow: 'sm', cell: (r) => money(Number(r.extra.net ?? 0)) },
              { key: 'share', header: t('col.share'), align: 'right', hideBelow: 'md', cell: (r) => <span className="text-muted">{formatPercent(r.share)}</span> },
              {
                key: 'subs',
                header: t('col.activeSubs'),
                align: 'right',
                hideBelow: 'lg',
                cell: (r) => <span className="text-muted">{formatNumber(Number(r.extra.active_subscriptions ?? 0))}</span>,
              },
              {
                key: 'change',
                header: t('col.change'),
                align: 'right',
                cell: (r) => <ChangeCell value={r.previous ? (r.value - r.previous) / r.previous : null} />,
              },
            ]}
          />
        )}
      </div>
    </Card>
  )
}
