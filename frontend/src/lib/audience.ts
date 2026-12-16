import { useWorkspace } from '@/context/WorkspaceContext'
import type { BreakdownItem, ProFeature } from '@/lib/types'

export const PRO_FEATURES: ProFeature[] = ['users', 'premium', 'sources', 'feedback', 'crashes', 'logs', 'push']

export function useHasFeature(feature: ProFeature): boolean | undefined {
  const { settings } = useWorkspace()
  return settings?.plan ? settings.plan.features.includes(feature) : undefined
}

/** Regional-indicator flag for a two-letter country code ('' when unknown). */
export function flag(code: string): string {
  if (!/^[A-Za-z]{2}$/.test(code)) return ''
  return String.fromCodePoint(...[...code.toUpperCase()].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65))
}

export function countryName(code: string, locale: string): string {
  if (!code) return ''
  try {
    return new Intl.DisplayNames([locale], { type: 'region' }).of(code.toUpperCase()) ?? code
  } catch {
    return code
  }
}

const PLATFORM_LABEL: Record<string, string> = { ios: 'iOS', android: 'Android', web: 'Web' }

export function platformLabel(p: string, unknown: string): string {
  return PLATFORM_LABEL[p] ?? unknown
}

/** BarList rows from {key, count} pairs. */
/**
 * Rows as bar-list items. Shares are of the sum of *all* rows, so they add up to 100%; with
 * `limit`, rows past the first `limit` are folded into one `otherLabel` row instead of dropped.
 */
export function toBreakdown(
  rows: { key: string; value: number; label?: string }[],
  opts: { limit?: number; otherLabel?: string } = {},
): BreakdownItem[] {
  const total = rows.reduce((s, r) => s + r.value, 0)
  let shown = rows
  if (opts.limit && rows.length > opts.limit) {
    const rest = rows.slice(opts.limit - 1).reduce((s, r) => s + r.value, 0)
    shown = [...rows.slice(0, opts.limit - 1), { key: '__other__', value: rest, label: opts.otherLabel ?? '…' }]
  }
  return shown.map((r) => ({
    key: r.key || '—',
    label: r.label ?? (r.key || '—'),
    value: r.value,
    previous: null,
    share: total ? r.value / total : null,
    extra: {},
  }))
}

const PROVIDER_LABEL: Record<string, string> = {
  google: 'Google',
  apple: 'Apple',
  email: 'Email',
  facebook: 'Facebook',
  github: 'GitHub',
  anonymous: 'Anonymous',
}

export function providerLabel(key: string | null | undefined, unknown = '—'): string {
  if (!key) return unknown
  return PROVIDER_LABEL[key.toLowerCase()] ?? key
}
