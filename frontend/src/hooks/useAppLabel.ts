import { useT } from '@/i18n/I18nProvider'
import type { AppLabel } from '@/lib/types'

/** A label an app sent: plain text, or one text per language (UI language, else English). */
export function useAppLabel() {
  const { lang } = useT()
  const base = lang.code.split('-')[0]
  return (label: AppLabel | undefined) => {
    if (!label) return ''
    if (typeof label === 'string') return label
    return label[lang.code] ?? label[base] ?? label.en ?? Object.values(label)[0] ?? ''
  }
}
