import { useId } from 'react'
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { useT } from '@/i18n/I18nProvider'
import { formatBucket } from '@/lib/format'
import type { Granularity, SeriesPoint } from '@/lib/types'
import { ChartTooltip } from './ChartTooltip'
import { useChartTheme } from './theme'

export interface SeriesDef {
  key: string
  label: string
  /** Index into the categorical palette (0–4). */
  slot: number
}

export type ChartKind = 'area' | 'line' | 'bar' | 'stacked'

interface Props {
  data: SeriesPoint[]
  series: SeriesDef[]
  kind: ChartKind
  granularity: Granularity
  format: (v: number) => string
  /** Tick label; `max` is the largest absolute value plotted, to pick one precision for all ticks. */
  formatAxis: (v: number, max: number) => string
  height?: number
  ariaLabel: string
}

export function TrendChart({ data, series, kind, granularity, format, formatAxis, height = 260, ariaLabel }: Props) {
  const theme = useChartTheme()
  const { t, lang } = useT()
  const rtl = lang.dir === 'rtl'
  const gid = useId().replace(/:/g, '')
  const rows = data.map((p) => ({ bucket: p.bucket, ...p.values }))
  const color = (s: SeriesDef) => theme.series[s.slot % theme.series.length]
  const axis = axisScale(data, series)
  // Leading buckets before the first synced day: a labelled gap, not a run of zeros.
  const unknown = data.filter((p) => series.every((s) => p.values[s.key] === null))
  const gap =
    unknown.length > 0 && unknown.length < data.length && unknown[0] === data[0] ? (
      <ReferenceArea
        x1={unknown[0].bucket}
        x2={unknown[unknown.length - 1].bucket}
        fill={theme.grid}
        fillOpacity={0.35}
        stroke="none"
        ifOverflow="extendDomain"
        label={{ value: t('chart.noData'), position: 'center', fill: theme.axis, fontSize: 11 }}
      />
    ) : null

  const common = {
    data: rows,
    margin: { top: 8, right: 8, bottom: 0, left: 0 },
  }
  const grid = <CartesianGrid vertical={false} stroke={theme.grid} strokeDasharray="0" />
  const x = (
    <XAxis
      dataKey="bucket"
      reversed={rtl}
      tickFormatter={(v: string) => formatBucket(v, granularity)}
      tick={{ fill: theme.axis, fontSize: 11 }}
      tickLine={false}
      axisLine={{ stroke: theme.grid }}
      minTickGap={28}
      tickMargin={8}
    />
  )
  const y = (
    <YAxis
      tickFormatter={(v: number) => formatAxis(v, axis.max)}
      orientation={rtl ? 'right' : 'left'}
      tick={{ fill: theme.axis, fontSize: 11 }}
      tickLine={false}
      axisLine={false}
      width={56}
      tickCount={5}
      allowDecimals={!axis.integer}
      {...(axis.max === 0 ? { domain: [0, 1], ticks: [0] } : {})}
    />
  )
  const tooltip = (
    <Tooltip
      cursor={kind === 'bar' || kind === 'stacked' ? { fill: theme.grid, opacity: 0.6 } : { stroke: theme.axis, strokeDasharray: '3 3' }}
      content={<ChartTooltip granularity={granularity} format={(v) => format(v)} total={kind === 'stacked'} />}
      isAnimationActive={false}
    />
  )

  let chart
  if (kind === 'area') {
    chart = (
      <AreaChart {...common}>
        <defs>
          {series.map((s) => (
            <linearGradient key={s.key} id={`${gid}-${s.key}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={color(s)} stopOpacity={0.22} />
              <stop offset="100%" stopColor={color(s)} stopOpacity={0} />
            </linearGradient>
          ))}
        </defs>
        {grid}
        {gap}
        {x}
        {y}
        {tooltip}
        {series.map((s) => (
          <Area
            key={s.key}
            type="monotone"
            dataKey={s.key}
            name={s.label}
            stroke={color(s)}
            strokeWidth={2}
            fill={`url(#${gid}-${s.key})`}
            activeDot={{ r: 4, strokeWidth: 2, stroke: theme.surface }}
            animationDuration={400}
          />
        ))}
      </AreaChart>
    )
  } else if (kind === 'line') {
    chart = (
      <LineChart {...common}>
        {grid}
        {gap}
        {x}
        {y}
        {tooltip}
        {series.map((s) => (
          <Line
            key={s.key}
            type="monotone"
            dataKey={s.key}
            name={s.label}
            stroke={color(s)}
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, strokeWidth: 2, stroke: theme.surface }}
            animationDuration={400}
          />
        ))}
      </LineChart>
    )
  } else {
    const stacked = kind === 'stacked'
    chart = (
      <BarChart {...common} barCategoryGap={rows.length > 40 ? 1 : '22%'}>
        {grid}
        {gap}
        {x}
        {y}
        {tooltip}
        {series.map((s, i) => (
          <Bar
            key={s.key}
            dataKey={s.key}
            name={s.label}
            stackId={stacked ? 'a' : undefined}
            fill={color(s)}
            // 2px surface gap between stacked segments; rounded data-end only on the top segment.
            stroke={stacked ? theme.surface : undefined}
            strokeWidth={stacked ? 1 : 0}
            radius={!stacked || i === series.length - 1 ? [3, 3, 0, 0] : 0}
            maxBarSize={36}
            animationDuration={400}
          />
        ))}
      </BarChart>
    )
  }

  return (
    <div role="img" aria-label={ariaLabel} style={{ height }} className="w-full">
      <ResponsiveContainer width="100%" height="100%">
        {chart}
      </ResponsiveContainer>
    </div>
  )
}

/**
 * Counts and money (minor units) are whole numbers: no fractional ticks, which would round to
 * duplicate labels ("0, 1, 1, 2, 2"). An all-zero chart gets a flat 0 axis instead of 0–4.
 */
function axisScale(data: SeriesPoint[], series: { key: string }[]) {
  let max = 0
  let integer = true
  for (const p of data) {
    for (const s of series) {
      const v = Number(p.values[s.key] ?? 0)
      if (!Number.isFinite(v)) continue
      max = Math.max(max, Math.abs(v))
      if (!Number.isInteger(v)) integer = false
    }
  }
  return { max, integer }
}

export function Legend({ series }: { series: SeriesDef[] }) {
  const theme = useChartTheme()
  if (series.length < 2) return null
  return (
    <ul className="flex flex-wrap items-center gap-x-4 gap-y-1">
      {series.map((s) => (
        <li key={s.key} className="flex items-center gap-1.5 text-xs text-muted">
          <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: theme.series[s.slot % theme.series.length] }} aria-hidden />
          {s.label}
        </li>
      ))}
    </ul>
  )
}
