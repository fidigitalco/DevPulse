import { useEffect, useState } from 'react'

export interface ChartTheme {
  series: string[]
  grid: string
  axis: string
  surface: string
}

function read(): ChartTheme {
  const s = getComputedStyle(document.documentElement)
  const v = (n: string) => s.getPropertyValue(n).trim()
  return {
    series: [1, 2, 3, 4, 5, 6, 7, 8].map((n) => v(`--chart-${n}`)),
    grid: v('--chart-grid'),
    axis: v('--chart-axis'),
    surface: v('--chart-surface'),
  }
}

/**
 * SVG presentation attributes can't reliably resolve CSS variables, so chart colors are
 * read from the active theme and refreshed when the <html> class (dark/light) changes.
 */
export function useChartTheme(): ChartTheme {
  const [theme, setTheme] = useState(read)
  useEffect(() => {
    const obs = new MutationObserver(() => setTheme(read()))
    obs.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
    return () => obs.disconnect()
  }, [])
  return theme
}

/** Fixed color slot per revenue source: color follows the entity, never its rank. */
export const SOURCE_SLOT: Record<string, number> = {
  google_play: 0,
  app_store: 1,
  admob: 2,
  stripe: 3,
  lemon_squeezy: 4,
  paddle: 5,
  applovin_max: 6,
  levelplay: 7,
}
export const SOURCE_LABEL: Record<string, string> = {
  app_store: 'App Store',
  google_play: 'Google Play',
  admob: 'AdMob',
  stripe: 'Stripe',
  paddle: 'Paddle',
  lemon_squeezy: 'Lemon Squeezy',
  applovin_max: 'AppLovin MAX',
  levelplay: 'Unity LevelPlay',
}
// Stack order chosen so every adjacent pair passes the CVD separation check.
export const SOURCE_ORDER = [
  'google_play', 'app_store', 'admob', 'stripe', 'paddle', 'lemon_squeezy', 'applovin_max', 'levelplay',
] as const

/** Sources that have money in this period, so the legend does not list platforms nobody connected. */
export const activeSources = (items: { key: string; value: number; previous: number | null }[] | undefined) =>
  SOURCE_ORDER.filter((k) => !items || items.some((i) => i.key === k && (i.value !== 0 || !!i.previous)))
