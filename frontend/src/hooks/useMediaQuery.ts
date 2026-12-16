import { useSyncExternalStore } from 'react'

/** Whether a CSS media query matches, updated live. */
export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (onChange) => {
      const mq = window.matchMedia(query)
      mq.addEventListener('change', onChange)
      return () => mq.removeEventListener('change', onChange)
    },
    () => window.matchMedia(query).matches,
    () => false,
  )
}

/** Tailwind's `lg` breakpoint: the desktop layout with the fixed sidebar. */
export const DESKTOP = '(min-width: 1024px)'
