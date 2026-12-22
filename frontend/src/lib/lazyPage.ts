import { lazy, type ComponentType } from 'react'

const RELOADED_KEY = 'devpulse.chunk.reloaded'

/**
 * Every deploy renames the page files, so a tab opened before it asks for files that no longer exist.
 * Reload once to pick up the new version; returns false when a reload was just tried, so a file that is
 * really missing shows an error instead of reloading for ever.
 */
export function reloadForNewVersion(): boolean {
  try {
    if (Date.now() - Number(sessionStorage.getItem(RELOADED_KEY) ?? 0) < 20_000) return false
    sessionStorage.setItem(RELOADED_KEY, String(Date.now()))
  } catch {
    return false // without storage a loop could not be detected
  }
  window.location.reload()
  return true
}

/** React.lazy for a page, surviving a deploy made while the tab was open. */
// `any` as in React.lazy itself: pages take different props.
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export function lazyPage<T extends ComponentType<any>>(load: () => Promise<{ default: T }>) {
  return lazy(() =>
    load().catch((e: unknown) => {
      // While the page reloads, keep showing the loading state.
      if (reloadForNewVersion()) return new Promise<never>(() => undefined)
      throw e
    }),
  )
}
