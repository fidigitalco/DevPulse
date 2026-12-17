import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '@/lib/api'
import { setFormatLocale, setFormatStrings } from '@/lib/format'
import { reloadForNewVersion } from '@/lib/lazyPage'
import { detectLanguage, findLanguage, LANGUAGES, STORAGE_KEY, type Language } from './languages'
import en, { type MessageKey, type Messages } from './locales/en'

const SYNCED_KEY = 'devpulse.lang.synced'

type Params = Record<string, string | number>

export interface I18n {
  lang: Language
  languages: Language[]
  setLanguage: (code: string) => void
  /** Translate a known key. Missing translations fall back to English. */
  t: (key: MessageKey, params?: Params) => string
  /** Translate a key built at runtime (e.g. from API data); returns `fallback` if unknown. */
  tx: (key: string, fallback: string, params?: Params) => string
}

const loaders = import.meta.glob<{ default: Messages }>(['./locales/*.ts', '!./locales/en.ts'])

function interpolate(s: string, params?: Params) {
  return params ? s.replace(/\{(\w+)\}/g, (m, k: string) => (k in params ? String(params[k]) : m)) : s
}

function apply(lang: Language) {
  document.documentElement.lang = lang.code
  document.documentElement.dir = lang.dir
  setFormatLocale(lang.locale)
}

const initial = detectLanguage()
apply(initial)

const Ctx = createContext<I18n | null>(null)

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLang] = useState<Language>(initial)
  const [messages, setMessages] = useState<Partial<Messages>>(initial.code === 'en' ? en : {})
  const [ready, setReady] = useState(initial.code === 'en')

  useEffect(() => {
    let alive = true
    if (lang.code === 'en') {
      setMessages(en)
      setReady(true)
      apply(lang)
      return
    }
    const load = loaders[`./locales/${lang.code}.ts`]
    if (!load) {
      setMessages(en)
      setReady(true)
      apply(lang)
      return
    }
    load()
      .then((m) => {
        if (!alive) return
        setMessages(m.default)
        apply(lang)
      })
      .catch(() => {
        if (alive && !reloadForNewVersion()) setMessages(en)
      })
      .finally(() => alive && setReady(true))
    return () => {
      alive = false
    }
  }, [lang])

  const setLanguage = useCallback((code: string) => {
    const next = findLanguage(code)
    if (!next) return
    try {
      localStorage.setItem(STORAGE_KEY, next.code)
    } catch {
      /* ignore */
    }
    setLang(next)
  }, [])

  const value = useMemo<I18n>(() => {
    const lookup = (key: string): string | undefined =>
      (messages as Record<string, string>)[key] ?? (en as Record<string, string>)[key]
    setFormatStrings({
      weekOf: lookup('chart.weekOf')!,
      justNow: lookup('time.justNow')!,
      ago: {
        minutes: lookup('time.minutesAgo')!,
        hours: lookup('time.hoursAgo')!,
        days: lookup('time.daysAgo')!,
        yesterday: lookup('time.yesterday')!,
      },
    })
    return {
      lang,
      languages: LANGUAGES,
      setLanguage,
      t: (key, params) => interpolate(lookup(key) ?? key, params),
      tx: (key, fallback, params) => interpolate(lookup(key) ?? fallback, params),
    }
  }, [lang, messages, setLanguage])

  // Remember the detected language too, so later visits start in the same one.
  useEffect(() => {
    try {
      if (!localStorage.getItem(STORAGE_KEY)) localStorage.setItem(STORAGE_KEY, lang.code)
    } catch {
      /* ignore */
    }
  }, [lang])

  // Tell the server, so e-mails and AI insights use the same language. Best effort, once per change.
  useEffect(() => {
    try {
      if (localStorage.getItem(SYNCED_KEY) === lang.code) return
    } catch {
      /* ignore */
    }
    api
      .updateMe({ language: lang.code })
      .then(() => {
        try {
          localStorage.setItem(SYNCED_KEY, lang.code)
        } catch {
          /* ignore */
        }
      })
      .catch(() => undefined)
  }, [lang])

  if (!ready) return null
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useT(): I18n {
  const v = useContext(Ctx)
  if (!v) throw new Error('useT must be used inside I18nProvider')
  return v
}
