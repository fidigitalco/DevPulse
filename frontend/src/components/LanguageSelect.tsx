import { Globe } from 'lucide-react'
import { useT } from '@/i18n/I18nProvider'

/** Compact language picker for the pages a visitor sees first (landing, sign-in). */
export function LanguageSelect({ label }: { label?: string }) {
  const { t, lang, languages, setLanguage } = useT()
  const name = label ?? t('set.language')
  return (
    <label className="inline-flex h-8 items-center gap-1.5 rounded-md border border-border bg-surface ps-2 text-xs text-muted">
      <Globe className="h-3.5 w-3.5 shrink-0" aria-hidden />
      <span className="sr-only">{name}</span>
      <select
        value={lang.code}
        onChange={(e) => setLanguage(e.target.value)}
        aria-label={name}
        className="h-full max-w-[8.5rem] truncate bg-transparent pe-2 text-xs text-fg outline-none"
      >
        {languages.map((l) => (
          <option key={l.code} value={l.code}>
            {l.name}
          </option>
        ))}
      </select>
    </label>
  )
}
