import { useFilters } from '@/context/FiltersContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import type { PeriodQuery } from '@/lib/api'
import { formatMoney, formatNumber, toMajor } from '@/lib/format'
import { useApi } from './useApi'

/** Fetch an analytics endpoint for the current global filters; refetches after data mutations. */
export function useAnalytics<T>(fetcher: (q: PeriodQuery) => Promise<T>, opts: { ignoreAppFilter?: boolean; refetchOn?: unknown } = {}) {
  const { query } = useFilters()
  const { dataVersion } = useWorkspace()
  const q = opts.ignoreAppFilter ? { ...query, appId: null } : query
  return useApi(() => fetcher(q), [q.preset, q.start, q.end, q.granularity, q.appId, dataVersion, opts.refetchOn])
}

export function useMoneyFormatters() {
  const { currency } = useWorkspace()
  return {
    currency,
    money: (v: number) => formatMoney(v, currency),
    // One precision for every tick: whole units once the scale reaches 10 ($0, $7, $14, $21).
    moneyAxis: (v: number, max = 0) => formatMoney(v, currency, { compact: true, whole: toMajor(max, currency) >= 10 }),
    count: (v: number) => formatNumber(v),
    countAxis: (v: number) => formatNumber(v, { compact: true }),
  }
}
