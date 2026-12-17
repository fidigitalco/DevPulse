import { useWorkspace } from '@/context/WorkspaceContext'
import type { MessageKey } from '@/i18n/locales/en'
import type { BreakdownItem, ProFeature } from '@/lib/types'

export const PRO_FEATURES: ProFeature[] = [
  'revenue',
  'subscriptions',
  'advertising',
  'insights',
  'users',
  'premium',
  'sources',
  'feedback',
  'crashes',
  'logs',
  'push',
]

/** Name and description of each Pro module. */
export const MODULE_TEXT: Record<ProFeature, { name: MessageKey; desc: MessageKey }> = {
  revenue: { name: 'nav.revenue', desc: 'rev.desc' },
  subscriptions: { name: 'nav.subscriptions', desc: 'subs.desc' },
  advertising: { name: 'nav.advertising', desc: 'ads.desc' },
  insights: { name: 'nav.insights', desc: 'ins.desc' },
  users: { name: 'pro.module.users', desc: 'pro.desc.users' },
  premium: { name: 'pro.module.premium', desc: 'pro.desc.premium' },
  sources: { name: 'pro.module.sources', desc: 'pro.desc.sources' },
  feedback: { name: 'pro.module.feedback', desc: 'pro.desc.feedback' },
  crashes: { name: 'pro.module.crashes', desc: 'pro.desc.crashes' },
  logs: { name: 'pro.module.logs', desc: 'pro.desc.logs' },
  push: { name: 'pro.module.push', desc: 'pro.desc.push' },
}

export function useHasFeature(feature: ProFeature): boolean | undefined {
  const { settings } = useWorkspace()
  return settings?.plan ? settings.plan.features.includes(feature) : undefined
}

/** Regional-indicator flag for a two-letter country code ('' when unknown). */
export function flag(code: string): string {
  if (!/^[A-Za-z]{2}$/.test(code)) return ''
  return String.fromCodePoint(...[...code.toUpperCase()].map((c) => 0x1f1e6 + c.charCodeAt(0) - 65))
}

/** Azerbaijani names for common countries, used when the browser's Intl data has no "az" locale. */
const AZ_COUNTRIES: Record<string, string> = {
  AZ: 'Azərbaycan', TR: 'Türkiyə', US: 'Amerika Birləşmiş Ştatları', DE: 'Almaniya', RU: 'Rusiya',
  GB: 'Birləşmiş Krallıq', BR: 'Braziliya', IN: 'Hindistan', FR: 'Fransa', JP: 'Yaponiya', GE: 'Gürcüstan',
  UA: 'Ukrayna', KZ: 'Qazaxıstan', UZ: 'Özbəkistan', IR: 'İran', IT: 'İtaliya', ES: 'İspaniya', PL: 'Polşa',
  NL: 'Niderland', CA: 'Kanada', CN: 'Çin', KR: 'Cənubi Koreya', AE: 'Birləşmiş Ərəb Əmirlikləri',
  SA: 'Səudiyyə Ərəbistanı', ID: 'İndoneziya', PK: 'Pakistan', EG: 'Misir', MX: 'Meksika', AU: 'Avstraliya',
  BY: 'Belarus', KG: 'Qırğızıstan', TM: 'Türkmənistan', TJ: 'Tacikistan', IL: 'İsrail', SE: 'İsveç',
}

const regionNames = new Map<string, Intl.DisplayNames | null>()

/** Country name for an ISO 3166 code in the interface language (the code itself when unknown). */
export function countryName(code: string, locale: string): string {
  if (!code) return ''
  const cc = code.toUpperCase()
  const lang = locale.split(/[-_]/)[0].toLowerCase()
  if (!regionNames.has(lang)) {
    let dn: Intl.DisplayNames | null = null
    try {
      dn = new Intl.DisplayNames([lang], { type: 'region', fallback: 'code' })
      // Browsers without data for the language silently answer in English; use our list then.
      if (dn.resolvedOptions().locale.split('-')[0] !== lang) dn = null
    } catch {
      dn = null
    }
    regionNames.set(lang, dn)
  }
  try {
    const name = regionNames.get(lang)?.of(cc)
    if (name && name !== cc) return name
  } catch {
    return cc // not a valid region code
  }
  return (lang === 'az' && AZ_COUNTRIES[cc]) || englishName(cc)
}

let englishToCode: Map<string, string> | null = null

/** ISO code for an English country name ("Egypt" → "EG"), or '' when the text is not one. */
export function countryCodeFromName(name: string): string {
  if (!englishToCode) {
    englishToCode = new Map()
    try {
      const dn = new Intl.DisplayNames(['en'], { type: 'region' })
      for (let a = 65; a <= 90; a++) {
        for (let b = 65; b <= 90; b++) {
          const cc = String.fromCharCode(a, b)
          let n: string | undefined
          try {
            n = dn.of(cc)
          } catch {
            n = undefined
          }
          if (n && n !== cc) englishToCode.set(n.toLowerCase(), cc)
        }
      }
    } catch {
      /* no Intl region data: nothing to map */
    }
    // Common spellings apps send that differ from CLDR's.
    for (const [n, cc] of [
      ['usa', 'US'], ['united states of america', 'US'], ['uk', 'GB'], ['great britain', 'GB'],
      ['england', 'GB'], ['russian federation', 'RU'], ['turkey', 'TR'], ['south korea', 'KR'],
      ['korea, republic of', 'KR'], ['iran, islamic republic of', 'IR'], ['viet nam', 'VN'],
      ['czech republic', 'CZ'], ['uae', 'AE'],
    ] as const) {
      if (!englishToCode.has(n)) englishToCode.set(n, cc)
    }
  }
  return englishToCode.get(name.trim().toLowerCase()) ?? ''
}

/**
 * Text an app sent, with an English country name ("Egypt", "United States") shown in the
 * interface language; any other text is returned unchanged.
 */
export function localizeCountryText(text: string, locale: string): string {
  if (!text || text.length > 60) return text
  const cc = countryCodeFromName(text)
  return cc ? countryName(cc, locale) : text
}

function englishName(cc: string): string {
  try {
    return new Intl.DisplayNames(['en'], { type: 'region' }).of(cc) ?? cc
  } catch {
    return cc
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
