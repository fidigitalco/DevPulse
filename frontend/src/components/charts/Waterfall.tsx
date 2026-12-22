import { formatPercent } from '@/lib/format'
import type { BreakdownItem } from '@/lib/types'
import { useT } from '@/i18n/I18nProvider'

/** Gross → deductions → net (→ ad spend → what is left) as labelled bars scaled to gross revenue. */
export function Waterfall({ items, format }: { items: BreakdownItem[]; format: (v: number) => string }) {
  const { tx } = useT()
  const gross = items.find((i) => i.key === 'gross')?.value || 1
  return (
    <ul className="space-y-3">
      {items.map((i) => {
        const neg = i.value < 0
        const total = ['gross', 'net', 'after_ad_spend'].includes(i.key)
        return (
          <li key={i.key}>
            <div className="mb-1 flex justify-between text-xs">
              <span className={total ? 'font-medium text-fg' : 'text-muted'}>{tx(`waterfall.${i.key}`, i.label)}</span>
              <span className={`tabular ${neg ? 'text-neg' : 'font-medium text-fg'}`}>
                {neg ? '−' : ''}
                <bdi>{format(Math.abs(i.value))}</bdi>
                {!total && <span className="ms-1.5 text-subtle">({formatPercent(Math.abs(i.value) / gross)})</span>}
              </span>
            </div>
            <div className="h-1.5 rounded-full bg-surface-3">
              <div
                className={`h-full rounded-full ${neg ? 'bg-neg/70' : 'bg-accent'}`}
                style={{ width: `${Math.min(100, Math.max(1, (Math.abs(i.value) / gross) * 100))}%` }}
              />
            </div>
          </li>
        )
      })}
    </ul>
  )
}
