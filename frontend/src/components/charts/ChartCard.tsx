import { BarChart3, Table2 } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Card, CardHeader } from '@/components/ui/Card'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, Skeleton } from '@/components/ui/States'
import { useFilters } from '@/context/FiltersContext'
import { useT } from '@/i18n/I18nProvider'
import type { MessageKey } from '@/i18n/locales/en'
import { formatBucket } from '@/lib/format'
import type { Granularity, SeriesPoint } from '@/lib/types'
import { Legend, TrendChart, type ChartKind, type SeriesDef } from './TrendChart'

const GRANULARITY: { value: Granularity; label: MessageKey }[] = [
  { value: 'day', label: 'chart.daily' },
  { value: 'week', label: 'chart.weekly' },
  { value: 'month', label: 'chart.monthly' },
]

interface Props {
  title: string
  description?: ReactNode
  data: SeriesPoint[] | undefined
  series: SeriesDef[]
  kind: ChartKind
  format: (v: number) => string
  formatAxis: (v: number, max: number) => string
  loading?: boolean
  empty?: boolean
  emptyMessage?: string
  height?: number
  showGranularity?: boolean
  className?: string
  actions?: ReactNode
}

export function ChartCard({
  title,
  description,
  data,
  series,
  kind,
  format,
  formatAxis,
  loading,
  empty,
  emptyMessage,
  height = 260,
  showGranularity = true,
  className,
  actions,
}: Props) {
  const { granularity, setGranularity } = useFilters()
  const [view, setView] = useState<'chart' | 'table'>('chart')
  const { t } = useT()

  return (
    <Card className={className}>
      <CardHeader
        title={title}
        description={description}
        actions={
          <>
            {actions}
            {showGranularity && <Segmented label={t('chart.interval')} options={GRANULARITY.map((g) => ({ value: g.value, label: t(g.label) }))} value={granularity} onChange={setGranularity} />}
            <Segmented
              label={t('chart.displayAs')}
              options={[
                { value: 'chart', label: t('chart.chart') },
                { value: 'table', label: t('chart.table') },
              ]}
              value={view}
              onChange={setView}
            />
          </>
        }
      />
      <div className="px-4 pb-4 pt-3">
        {loading ? (
          <div style={{ height }}>
            <Skeleton className="h-full w-full" />
          </div>
        ) : empty || !data?.length ? (
          <EmptyState icon={<BarChart3 className="h-4 w-4" />} title={t('chart.nothing')} description={emptyMessage ?? t('chart.noDataPeriod')} className="py-12" />
        ) : view === 'chart' ? (
          <>
            {series.length > 1 && (
              <div className="mb-3">
                <Legend series={series} />
              </div>
            )}
            <TrendChart
              data={data}
              series={series}
              kind={kind}
              granularity={granularity}
              format={format}
              formatAxis={formatAxis}
              height={height}
              ariaLabel={t('chart.aria', { title })}
            />
          </>
        ) : (
          <SeriesTable data={data} series={series} granularity={granularity} format={format} height={height} />
        )}
      </div>
    </Card>
  )
}

function SeriesTable({
  data,
  series,
  granularity,
  format,
  height,
}: {
  data: SeriesPoint[]
  series: SeriesDef[]
  granularity: Granularity
  format: (v: number) => string
  height: number
}) {
  const { t } = useT()
  return (
    <div className="scrollbar-thin overflow-auto rounded-md border border-border" style={{ maxHeight: height + 28 }}>
      <table className="w-full text-xs">
        <caption className="sr-only">{t('chart.dataTable')}</caption>
        <thead className="sticky top-0 bg-surface-2 text-subtle">
          <tr>
            <th scope="col" className="px-3 py-2 text-start font-medium">
              <span className="inline-flex items-center gap-1.5">
                <Table2 className="h-3 w-3" aria-hidden /> {t('chart.period')}
              </span>
            </th>
            {series.map((s) => (
              <th key={s.key} scope="col" className="px-3 py-2 text-end font-medium">
                {s.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {[...data].reverse().map((p) => (
            <tr key={p.bucket} className="hover:bg-surface-2/60">
              <th scope="row" className="px-3 py-1.5 text-start font-normal text-muted">
                {formatBucket(p.bucket, granularity, true)}
              </th>
              {series.map((s) => (
                <td key={s.key} className={`tabular px-3 py-1.5 text-end ${p.values[s.key] === null ? 'text-subtle' : 'text-fg'}`}>
                  {p.values[s.key] === null ? t('chart.noData') : format(p.values[s.key] ?? 0)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
