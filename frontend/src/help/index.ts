import { useT } from '@/i18n/I18nProvider'
import az from './az'
import en from './en'
import type { HelpContent, PageHelp } from './types'

/** Languages with their own help text. Every other language reads the English guide. */
const BY_LANG: Record<string, HelpContent> = { en, az }

export function helpFor(code: string): HelpContent {
  return BY_LANG[code] ?? en
}

export function useHelpContent(): HelpContent {
  const { lang } = useT()
  return helpFor(lang.code)
}

/** The help for a route; nested routes (e.g. /applications/12) use their section's help. */
export function findPageHelp(content: HelpContent, pathname: string): PageHelp | undefined {
  const exact = content.pages.find((p) => p.path === pathname)
  if (exact) return exact
  const section = '/' + (pathname.split('/')[1] ?? '')
  return section === '/' ? undefined : content.pages.find((p) => p.path === section)
}

/** Anchor id of a page's section on the Help page. */
export function pageAnchor(path: string): string {
  return path === '/' ? 'page-dashboard' : `page-${path.slice(1)}`
}

/**
 * Turns a YouTube, Vimeo or Loom link into its embeddable player URL.
 * Other https URLs are used as they are; anything else is ignored.
 */
export function toEmbedUrl(raw: string | undefined): string | null {
  const value = raw?.trim()
  if (!value) return null
  let url: URL
  try {
    url = new URL(value)
  } catch {
    return null
  }
  if (url.protocol !== 'https:') return null
  const host = url.hostname.replace(/^www\.|^m\./, '')
  const id = (s: string | null | undefined) => (s && /^[\w-]{6,}$/.test(s) ? s : null)

  if (host === 'youtube.com' || host === 'youtube-nocookie.com') {
    const parts = url.pathname.split('/').filter(Boolean)
    const v = url.pathname === '/watch' ? id(url.searchParams.get('v')) : ['embed', 'shorts', 'live'].includes(parts[0]) ? id(parts[1]) : null
    return v ? `https://www.youtube-nocookie.com/embed/${v}?rel=0` : null
  }
  if (host === 'youtu.be') {
    const v = id(url.pathname.slice(1))
    return v ? `https://www.youtube-nocookie.com/embed/${v}?rel=0` : null
  }
  if (host === 'vimeo.com') {
    const v = url.pathname.split('/').filter(Boolean)[0]
    return v && /^\d+$/.test(v) ? `https://player.vimeo.com/video/${v}` : null
  }
  if (host === 'loom.com') {
    const [kind, v] = url.pathname.split('/').filter(Boolean)
    return (kind === 'share' || kind === 'embed') && id(v) ? `https://www.loom.com/embed/${v}` : null
  }
  return url.toString()
}

export const HELP_VIDEO_URL = toEmbedUrl(import.meta.env.VITE_HELP_VIDEO_URL as string | undefined)

export type { HelpContent, PageHelp } from './types'
