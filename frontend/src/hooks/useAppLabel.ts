import { useT } from '@/i18n/I18nProvider'
import type { AppLabel } from '@/lib/types'

/** A label an app sent: plain text, or one text per language (UI language, else English). */
export function useAppLabel() {
  const { lang } = useT()
  const base = lang.code.split('-')[0]
  return (label: AppLabel | undefined): string => {
    if (!label) return ''
    // Comes from the app's own backend: a number or true must not crash the page either.
    if (typeof label !== 'object') return String(label)
    return label[lang.code] ?? label[base] ?? label.en ?? Object.values(label)[0] ?? ''
  }
}
