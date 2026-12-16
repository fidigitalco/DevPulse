import type { Currency, Granularity, KpiUnit } from './types'

// Formatting follows the active UI language (set by I18nProvider) and the workspace currency.
let locale = 'en-US'
let weekOf = 'Week of {date}'
let justNow = 'just now'
let ago = { minutes: '{n} min ago', hours: '{n} h ago', days: '{n} d ago', yesterday: 'yesterday' }

let namedMonths = true

export function setFormatLocale(l: string) {
  locale = l
  // Some browsers ship without month names for a few locales (they print "M11"); use numeric dates there.
  namedMonths = !/M\d/.test(new Intl.DateTimeFormat(l, { month: 'short', day: 'numeric' }).format(new Date(2026, 10, 9)))
}

const pad2 = (n: number) => String(n).padStart(2, '0')
function numericDate(d: Date, withYear: boolean) {
  return `${pad2(d.getDate())}.${pad2(d.getMonth() + 1)}${withYear ? `.${d.getFullYear()}` : ''}`
}
export function setFormatStrings(s: { weekOf: string; justNow: string; ago?: typeof ago }) {
  weekOf = s.weekOf
  justNow = s.justNow
  if (s.ago) ago = s.ago
}

/**
 * Intl.RelativeTimeFormat for the UI language, or null when the browser has no data for it
 * (Chrome prints "-5 h" / "yesterday" for Azerbaijani, for example).
 */
function relativeFormat(): Intl.RelativeTimeFormat | null {
  try {
    const rtf = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' })
    const lang = locale.split('-')[0]
    if (!rtf.resolvedOptions().locale.startsWith(lang)) return null
    if (/^[-−]/.test(rtf.format(-5, 'hour'))) return null
    if (lang !== 'en' && rtf.format(-1, 'day') === 'yesterday') return null
    return rtf
  } catch {
    return null
  }
}
export function getFormatLocale() {
  return locale
}

// Currency metadata is served by the API; this fallback covers the first render.
const FALLBACK: Record<string, Pick<Currency, 'code' | 'minor_unit'>> = { USD: { code: 'USD', minor_unit: 2 } }
let registry: Record<string, Pick<Currency, 'code' | 'minor_unit'>> = FALLBACK

export function registerCurrencies(list: Currency[]) {
  registry = Object.fromEntries(list.map((c) => [c.code, c]))
}

function minorUnit(code: string) {
  return registry[code]?.minor_unit ?? FALLBACK[code]?.minor_unit ?? 2
}

export function toMajor(minor: number, currency = 'USD') {
  return minor / 10 ** minorUnit(currency)
}

/**
 * Money with the currency's minor digits ($10.25, never "$10"), so amounts on a card add up.
 * `compact` abbreviates from 10,000 ($12.3K); `whole` drops the minor digits (axis ticks).
 */
export function formatMoney(
  minor: number | null | undefined,
  currency = 'USD',
  opts: { compact?: boolean; precise?: boolean; whole?: boolean } = {},
) {
  if (minor === null || minor === undefined || Number.isNaN(minor)) return '—'
  const major = toMajor(minor, currency)
  const abs = Math.abs(major)
  if (opts.compact && abs >= 10_000) {
    return new Intl.NumberFormat(locale, { style: 'currency', currency, notation: 'compact', maximumFractionDigits: 1 }).format(major)
  }
  const digits = opts.whole ? 0 : minorUnit(currency)
  return new Intl.NumberFormat(locale, {
    style: 'currency',
    currency,
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  }).format(major)
}

export function formatNumber(n: number | null | undefined, opts: { compact?: boolean } = {}) {
  if (n === null || n === undefined || Number.isNaN(n)) return '—'
  if (opts.compact && Math.abs(n) >= 10_000) {
    return new Intl.NumberFormat(locale, { notation: 'compact', maximumFractionDigits: 1 }).format(n)
  }
  return new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }).format(n)
}

export function formatPercent(r: number | null | undefined, digits = 1) {
  if (r === null || r === undefined || Number.isNaN(r)) return '—'
  return new Intl.NumberFormat(locale, { style: 'percent', minimumFractionDigits: digits, maximumFractionDigits: digits }).format(r)
}

export function formatChange(r: number | null | undefined, unit: KpiUnit = 'money') {
  if (r === null || r === undefined || Number.isNaN(r)) return '—'
  const sign = r > 0 ? '+' : r < 0 ? '−' : ''
  if (unit === 'percent') {
    const pts = new Intl.NumberFormat(locale, { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(Math.abs(r * 100))
    return `${sign}${pts} pp`
  }
  return `${sign}${formatPercent(Math.abs(r))}`
}

/** Parse an ISO date (YYYY-MM-DD) as a local calendar date, never shifting by timezone. */
export function parseDate(iso: string) {
  const [y, m, d] = iso.slice(0, 10).split('-').map(Number)
  return new Date(y, m - 1, d)
}

export function toIsoDate(d: Date) {
  const pad = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`
}

export function formatDate(iso: string, withYear = false) {
  if (!namedMonths) return numericDate(parseDate(iso), withYear)
  return new Intl.DateTimeFormat(locale, { month: 'short', day: 'numeric', ...(withYear ? { year: 'numeric' } : {}) }).format(parseDate(iso))
}

export function formatBucket(iso: string, g: Granularity, long = false) {
  const d = parseDate(iso)
  if (g === 'month' && !namedMonths) return `${pad2(d.getMonth() + 1)}.${long ? d.getFullYear() : String(d.getFullYear()).slice(2)}`
  if (g === 'month') return new Intl.DateTimeFormat(locale, { month: 'short', year: long ? 'numeric' : '2-digit' }).format(d)
  if (g === 'week' && long) return weekOf.replace('{date}', formatDate(iso, true))
  return formatDate(iso, long)
}

export function formatRange(start: string, end: string) {
  if (start === end) return formatDate(start, true)
  if (!namedMonths) return `${formatDate(start, true)} – ${formatDate(end, true)}`
  const fmt = new Intl.DateTimeFormat(locale, { month: 'short', day: 'numeric', year: 'numeric' })
  return fmt.formatRange(parseDate(start), parseDate(end))
}

export function formatDateTime(iso: string) {
  const d = new Date(iso)
  const time = new Intl.DateTimeFormat(locale, { hour: '2-digit', minute: '2-digit' }).format(d)
  if (!namedMonths) return `${numericDate(d, true)} ${time}`
  return `${new Intl.DateTimeFormat(locale, { month: 'short', day: 'numeric' }).format(d)}, ${time}`
}

export function timeAgo(iso: string | null) {
  if (!iso) return '—'
  const s = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 1000))
  if (s < 60) return justNow
  const rtf = relativeFormat()
  const n = (tpl: string, v: number) => tpl.replace('{n}', new Intl.NumberFormat(locale).format(v))
  const m = Math.round(s / 60)
  if (m < 60) return rtf ? rtf.format(-m, 'minute') : n(ago.minutes, m)
  const h = Math.round(m / 60)
  if (h < 24) return rtf ? rtf.format(-h, 'hour') : n(ago.hours, h)
  const d = Math.round(h / 24)
  if (rtf) return rtf.format(-d, 'day')
  return d === 1 ? ago.yesterday : n(ago.days, d)
}

export function formatKpi(value: number | null | undefined, unit: string, currency: string, compact = false) {
  if (unit === 'money') return formatMoney(value, currency, { compact })
  if (unit === 'percent') return formatPercent(value)
  return formatNumber(value, { compact })
}

/** 1 234 567 bytes as "1.2 MB" in the UI language. */
export function formatBytes(bytes: number | null | undefined) {
  if (bytes === null || bytes === undefined || Number.isNaN(bytes)) return '—'
  const units = ['B', 'KB', 'MB', 'GB', 'TB']
  let v = Math.abs(bytes)
  let i = 0
  while (v >= 1000 && i < units.length - 1) {
    v /= 1000
    i++
  }
  const digits = i === 0 || v >= 100 ? 0 : 1
  return `${new Intl.NumberFormat(locale, { maximumFractionDigits: digits }).format(v)} ${units[i]}`
}
