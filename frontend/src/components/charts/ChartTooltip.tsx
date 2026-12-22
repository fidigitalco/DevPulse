import { useT } from '@/i18n/I18nProvider'
import { formatBucket } from '@/lib/format'
import type { Granularity } from '@/lib/types'

interface Row {
  dataKey?: string | number
  name?: string | number
  value?: number | string | null
  color?: string
  payload?: Record<string, unknown>
}

export function ChartTooltip({
  active,
  payload,
  label,
  granularity,
  format,
  total,
}: {
  active?: boolean
  payload?: Row[]
  label?: string
  granularity: Granularity
  format: (v: number, key: string) => string
  total?: boolean
}) {
  const { t } = useT()
  if (!active || !payload?.length || !label) return null
  const rows = payload.filter((p) => p.value !== undefined)
  const known = rows.filter((r) => r.value !== null)
  const sum = known.reduce((a, r) => a + Number(r.value ?? 0), 0)
  return (
    <div className="min-w-[180px] rounded-md border border-border-strong bg-surface-2/95 px-3 py-2 text-xs shadow-xl shadow-black/30 backdrop-blur">
      <div className="mb-1.5 font-medium text-fg">{formatBucket(label, granularity, true)}</div>
      <div className="space-y-1">
        {[...rows].reverse().map((r) => (
          <div key={String(r.dataKey)} className="flex items-center justify-between gap-4">
            <span className="flex items-center gap-1.5 text-muted">
              <span className="h-2 w-2 rounded-sm" style={{ backgroundColor: r.color }} aria-hidden />
              {r.name}
            </span>
            <span className="tabular font-medium text-fg">{r.value === null ? t('chart.noData') : format(Number(r.value), String(r.dataKey))}</span>
          </div>
        ))}
        {total && known.length > 1 && (
          <div className="mt-1 flex items-center justify-between gap-4 border-t border-border pt-1">
            <span className="text-muted">{t('common.total')}</span>
            <span className="tabular font-semibold text-fg">{format(sum, 'total')}</span>
          </div>
        )}
      </div>
    </div>
  )
}
