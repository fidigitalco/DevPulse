import { clsx } from 'clsx'
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react'
import { Skeleton } from '@/components/ui/States'
import { useT } from '@/i18n/I18nProvider'
import { formatChange, formatKpi, formatRange } from '@/lib/format'
import type { Kpi, PeriodInfo } from '@/lib/types'
import { Sparkline } from './Sparkline'
import { useChartTheme } from './theme'

/** KPIs where an increase is bad news. */
const INVERTED = new Set(['refunds', 'commissions', 'cancellations', 'churn_rate', 'cpi'])
/** KPIs where neither direction is good or bad by itself. */
const NEUTRAL = new Set(['ad_spend'])

export function KpiCard({ kpi, currency, period }: { kpi: Kpi; currency: string; period?: PeriodInfo }) {
  const theme = useChartTheme()
  const { t, tx } = useT()
  const label = tx(`kpi.${kpi.key}`, kpi.label)
  // From zero there is no percentage, but there is a change: say "new" (or a drop to zero).
  const fromZero = kpi.change_pct === null && kpi.previous === 0 && !!kpi.value
  const ch = fromZero ? Math.sign(kpi.value!) : kpi.change_pct
  const flat = ch === null || Math.abs(ch) < 0.0005
  const good = !flat && (INVERTED.has(kpi.key) ? ch! < 0 : ch! > 0)
  const Icon = flat ? Minus : ch! > 0 ? ArrowUpRight : ArrowDownRight
  const prevLabel = period ? formatRange(period.previous_start, period.previous_end) : '—'
  const prevValue = formatKpi(kpi.previous, kpi.unit, currency)

  return (
    <div className="flex min-w-0 flex-col justify-between rounded-lg border border-border bg-surface px-4 pb-3 pt-3.5">
      <h3 className="truncate text-xs font-medium text-muted" title={label}>
        {label}
      </h3>
      <div className="mt-1.5 truncate text-xl font-semibold tracking-tight tabular text-fg">{formatKpi(kpi.value, kpi.unit, currency)}</div>
      <div className="mt-1 flex min-w-0 items-center gap-1.5">
        <span
          className={clsx(
            'inline-flex shrink-0 items-center gap-0.5 rounded px-1 py-0.5 text-2xs font-medium tabular',
            flat || NEUTRAL.has(kpi.key) ? 'text-subtle' : good ? 'bg-pos/10 text-pos' : 'bg-neg/10 text-neg',
          )}
          title={t('kpi.prevTitle', { range: prevLabel, value: prevValue })}
        >
          <Icon className="h-3 w-3" aria-hidden />
          <span>{fromZero ? t('kpi.new') : formatChange(ch, kpi.unit)}</span>
          <span className="sr-only">
            {flat ? t('kpi.noChange') : NEUTRAL.has(kpi.key) ? '' : t(good ? 'kpi.good' : 'kpi.bad')} {t('kpi.srVs', { value: prevValue })}
          </span>
        </span>
        <span className="truncate text-2xs text-subtle">{t('kpi.vs', { value: prevValue })}</span>
      </div>
      {kpi.spark.length > 1 ? (
        <div className="mt-2">
          <Sparkline values={kpi.spark} color={theme.series[0]} />
        </div>
      ) : (
        <div className="mt-2 h-8" aria-hidden />
      )}
    </div>
  )
}

export function KpiGrid({
  kpis,
  currency,
  period,
  loading,
  count = 6,
}: {
  kpis: Kpi[] | undefined
  currency: string
  period?: PeriodInfo
  loading?: boolean
  count?: number
}) {
  const shown = loading || !kpis ? count : kpis.length
  const cols =
    shown === 8
      ? 'grid-cols-2 md:grid-cols-4'
      : count >= 6
      ? 'grid-cols-2 md:grid-cols-3 xl:grid-cols-6'
      : count === 5
        ? 'grid-cols-2 md:grid-cols-3 xl:grid-cols-5'
        : count === 7
          ? 'grid-cols-2 md:grid-cols-4 xl:grid-cols-7'
          : 'grid-cols-2 md:grid-cols-4'
  return (
    <div className={clsx('grid gap-3', cols)}>
      {loading || !kpis
        ? Array.from({ length: count }).map((_, i) => (
            <div key={i} className="rounded-lg border border-border bg-surface px-4 py-3.5">
              <Skeleton className="h-3 w-20" />
              <Skeleton className="mt-3 h-6 w-28" />
              <Skeleton className="mt-2 h-2.5 w-24" />
              <Skeleton className="mt-3 h-8 w-full" />
            </div>
          ))
        : kpis.map((k) => <KpiCard key={k.key} kpi={k} currency={currency} period={period} />)}
    </div>
  )
}
