import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import type { PeriodQuery } from '@/lib/api'
import { useWorkspace } from '@/context/WorkspaceContext'
import { toIsoDate } from '@/lib/format'
import { isLockedPreset, resolveRange } from '@/lib/period'
import type { Granularity, Preset } from '@/lib/types'

interface FiltersState {
  preset: Preset
  start: string
  end: string
  granularity: Granularity
  appId: number | null
}

interface FiltersContextValue extends FiltersState {
  query: PeriodQuery
  setPreset: (p: Preset) => void
  setCustomRange: (start: string, end: string) => void
  setGranularity: (g: Granularity) => void
  setAppId: (id: number | null) => void
  /** Days of history the plan shows; null = no limit. */
  historyDays: number | null
}

// Filters are stored per user: an application id saved by one account means nothing to another.
const STORAGE_PREFIX = 'devpulse.filters'
const LEGACY_STORAGE_KEY = 'devpulse.filters'
const Ctx = createContext<FiltersContextValue | null>(null)

function defaults(): FiltersState {
  const end = new Date()
  const start = new Date()
  start.setDate(end.getDate() - 29)
  return { preset: '30d', start: toIsoDate(start), end: toIsoDate(end), granularity: 'day', appId: null }
}

function load(storageKey: string): FiltersState {
  try {
    const raw = localStorage.getItem(storageKey)
    if (raw) return { ...defaults(), ...(JSON.parse(raw) as Partial<FiltersState>) }
  } catch {
    /* ignore corrupt storage */
  }
  return defaults()
}

const PRESETS: Preset[] = ['today', '7d', '30d', 'this_month', 'last_month', '1m', '3m', '6m', '9m', '12m', 'custom']
const GRANULARITIES: Granularity[] = ['day', 'week', 'month']
const ISO = /^\d{4}-\d{2}-\d{2}$/

/**
 * Filters in the address bar (?range=custom&from=2026-11-01&to=2026-11-30&app=3&g=week), so a view
 * can be shared as a link. Values in the URL win over the ones remembered in this browser. `range`
 * is always written, so a link without `app` means "all applications" rather than the recipient's own
 * remembered app.
 */
function fromUrl(params: URLSearchParams): Partial<FiltersState> {
  const out: Partial<FiltersState> = {}
  const app = params.get('app')
  const range = params.get('range') as Preset | null
  if (app && /^\d+$/.test(app)) out.appId = Number(app)
  else if (range) out.appId = null
  if (range && PRESETS.includes(range)) {
    const from = params.get('from') ?? ''
    const to = params.get('to') ?? ''
    if (range !== 'custom') out.preset = range
    else if (ISO.test(from) && ISO.test(to) && from <= to) Object.assign(out, { preset: 'custom', start: from, end: to })
  }
  const g = params.get('g') as Granularity | null
  if (g && GRANULARITIES.includes(g)) out.granularity = g
  return out
}

function toUrl(s: FiltersState): Record<string, string> {
  return {
    ...(s.appId !== null ? { app: String(s.appId) } : {}),
    range: s.preset,
    ...(s.preset === 'custom' ? { from: s.start, to: s.end } : {}),
    ...(s.granularity !== 'day' ? { g: s.granularity } : {}),
  }
}
const URL_KEYS = ['app', 'range', 'from', 'to', 'g']

const MONTH_PRESET_VALUES: Preset[] = ['1m', '3m', '6m', '9m', '12m']

/** Suggest a sensible chart granularity for a range length. */
function autoGranularity(preset: Preset, start: string, end: string): Granularity {
  // Fixed short presets stay daily; month presets and custom ranges follow their length.
  if (preset !== 'custom' && !MONTH_PRESET_VALUES.includes(preset)) return 'day'
  const [s, e] = resolveRange(preset, start, end)
  const days = (new Date(e).getTime() - new Date(s).getTime()) / 86_400_000 + 1
  if (days > 180) return 'month'
  if (days > 62) return 'week'
  return 'day'
}

export function FiltersProvider({ userId, children }: { userId: number; children: ReactNode }) {
  const storageKey = `${STORAGE_PREFIX}.${userId}`
  const location = useLocation()
  const navigate = useNavigate()
  const { settings } = useWorkspace()
  const historyDays = settings?.plan.effective_plan === 'free' ? settings.plan.free_history_days : null
  const [saved, setState] = useState<FiltersState>(() => ({
    ...load(storageKey),
    ...fromUrl(new URLSearchParams(location.search)),
  }))
  // A range the plan does not include (remembered from Pro, or from a shared link) shows the last 30 days;
  // the saved choice is kept for when the plan changes.
  const state = useMemo<FiltersState>(
    () => (isLockedPreset(saved.preset, saved.start, historyDays) ? { ...saved, preset: '30d', granularity: 'day' } : saved),
    [saved, historyDays],
  )
  // The search string this provider last wrote or adopted; any other one with filter
  // parameters (back/forward, an in-app link such as /revenue?range=7d) is adopted.
  const synced = useRef<string | null>(location.search)

  useEffect(() => {
    try {
      localStorage.setItem(storageKey, JSON.stringify(saved))
      localStorage.removeItem(LEGACY_STORAGE_KEY) // pre-authentication, shared by everyone
    } catch {
      /* storage unavailable: the URL still carries the filters */
    }
  }, [saved, storageKey])

  // Keep the address bar in step with the filters (also after navigating to another page).
  useEffect(() => {
    const params = new URLSearchParams(location.search)
    if (location.search !== synced.current && URL_KEYS.some((k) => params.has(k))) {
      synced.current = location.search
      const next = { ...state, ...fromUrl(params) }
      if (URL_KEYS.some((k) => (toUrl(next)[k] ?? '') !== (toUrl(state)[k] ?? ''))) {
        setState(next)
        return
      }
    }
    const want = toUrl(state)
    if (URL_KEYS.every((k) => (params.get(k) ?? undefined) === want[k])) return
    URL_KEYS.forEach((k) => params.delete(k))
    Object.entries(want).forEach(([k, v]) => params.set(k, v))
    const search = params.toString()
    synced.current = search ? `?${search}` : ''
    // Same page, hash and history state: only the filter parameters change.
    navigate({ pathname: location.pathname, search: search ? `?${search}` : '', hash: location.hash }, { replace: true, state: location.state })
  }, [state, location.pathname, location.search, location.hash, location.state, navigate])

  const setPreset = useCallback(
    (preset: Preset) =>
      setState((s) => ({ ...s, preset, granularity: preset === 'custom' ? s.granularity : autoGranularity(preset, s.start, s.end) })),
    [],
  )
  const setCustomRange = useCallback(
    (start: string, end: string) =>
      setState((s) => ({ ...s, preset: 'custom', start, end, granularity: autoGranularity('custom', start, end) })),
    [],
  )
  const setGranularity = useCallback((granularity: Granularity) => setState((s) => ({ ...s, granularity })), [])
  const setAppId = useCallback((appId: number | null) => setState((s) => ({ ...s, appId })), [])

  const value = useMemo<FiltersContextValue>(
    () => ({
      ...state,
      query: {
        preset: state.preset,
        start: state.start,
        end: state.end,
        granularity: state.granularity,
        appId: state.appId,
      },
      setPreset,
      setCustomRange,
      setGranularity,
      setAppId,
      historyDays,
    }),
    [state, historyDays, setPreset, setCustomRange, setGranularity, setAppId],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useFilters() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useFilters must be used inside FiltersProvider')
  return v
}
