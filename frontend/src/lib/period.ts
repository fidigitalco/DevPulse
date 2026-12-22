import { toIsoDate } from './format'
import { addMonths } from './months'
import type { Preset } from './types'

export const PRESETS: { value: Exclude<Preset, 'custom'>; label: string }[] = [
  { value: 'today', label: 'Today' },
  { value: '7d', label: 'Last 7 days' },
  { value: '30d', label: 'Last 30 days' },
  { value: 'this_month', label: 'This month' },
  { value: 'last_month', label: 'Last month' },
  { value: '1m', label: 'Last 1 month' },
  { value: '3m', label: 'Last 3 months' },
  { value: '6m', label: 'Last 6 months' },
  { value: '9m', label: 'Last 9 months' },
  { value: '12m', label: 'Last 12 months' },
]

const MONTH_PRESET_COUNT: Partial<Record<Preset, number>> = { '1m': 1, '3m': 3, '6m': 6, '9m': 9, '12m': 12 }

export const MAX_RANGE_DAYS = 731

/** Client-side mirror of backend period resolution, used for labels only. */
export function resolveRange(preset: Preset, start: string, end: string, today = new Date()): [string, string] {
  const t = new Date(today.getFullYear(), today.getMonth(), today.getDate())
  const shift = (d: Date, days: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + days)
  switch (preset) {
    case 'today':
      return [toIsoDate(t), toIsoDate(t)]
    case '7d':
      return [toIsoDate(shift(t, -6)), toIsoDate(t)]
    case '30d':
      return [toIsoDate(shift(t, -29)), toIsoDate(t)]
    case 'this_month':
      return [toIsoDate(new Date(t.getFullYear(), t.getMonth(), 1)), toIsoDate(t)]
    case 'last_month':
      return [toIsoDate(new Date(t.getFullYear(), t.getMonth() - 1, 1)), toIsoDate(new Date(t.getFullYear(), t.getMonth(), 0))]
    case '1m':
    case '3m':
    case '6m':
    case '9m':
    case '12m':
      return [toIsoDate(shift(addMonths(t, -(MONTH_PRESET_COUNT[preset] ?? 1)), 1)), toIsoDate(t)]
    default:
      return [start, end]
  }
}


/** Whether a plan that shows only the last ``historyDays`` days leaves this range out. The server clamps
 * "this month" and "last 1 month", which can start a day or two earlier, and refuses the others. */
export function isLockedPreset(preset: Preset, start: string, historyDays: number | null): boolean {
  if (historyDays === null) return false
  if (preset === 'custom') return start < oldestDay(historyDays)
  return !['today', '7d', '30d', 'this_month', '1m'].includes(preset)
}

export function oldestDay(historyDays: number): string {
  const d = new Date()
  d.setDate(d.getDate() - historyDays + 1)
  return toIsoDate(d)
}
