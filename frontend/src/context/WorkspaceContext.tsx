import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '@/lib/api'
import { registerCurrencies } from '@/lib/format'
import { applyTheme } from '@/lib/theme'
import type { Application, Integration, SettingsPayload, User, Workspace } from '@/lib/types'

interface WorkspaceContextValue {
  settings: SettingsPayload | undefined
  settingsError: Error | undefined
  apps: Application[] | undefined
  appsError: Error | undefined
  integrations: Integration[] | undefined
  integrationsError: Error | undefined
  setIntegration: (i: Integration) => void
  /** True when any integration is serving demo data. */
  demoMode: boolean
  /** Incremented after any mutation that changes analytics data; pages add it to their fetch deps. */
  dataVersion: number
  invalidate: () => void
  reloadSettings: () => Promise<void>
  setUser: (u: User) => void
  setWorkspace: (w: Workspace) => void
  currency: string
}

const Ctx = createContext<WorkspaceContextValue | null>(null)

export function WorkspaceProvider({ children }: { children: ReactNode }) {
  const [settings, setSettings] = useState<SettingsPayload>()
  const [settingsError, setSettingsError] = useState<Error>()
  const [apps, setApps] = useState<Application[]>()
  const [appsError, setAppsError] = useState<Error>()
  const [dataVersion, setDataVersion] = useState(0)
  const [integrations, setIntegrations] = useState<Integration[]>()
  const [integrationsError, setIntegrationsError] = useState<Error>()

  const reloadSettings = useCallback(async () => {
    try {
      const s = await api.settings()
      registerCurrencies(s.currencies)
      setSettings(s)
      setSettingsError(undefined)
    } catch (e) {
      setSettingsError(e as Error)
    }
  }, [])

  useEffect(() => {
    void reloadSettings()
  }, [reloadSettings])

  useEffect(() => {
    let alive = true
    api
      .integrations()
      .then((i) => alive && (setIntegrations(i), setIntegrationsError(undefined)))
      .catch((e: Error) => alive && setIntegrationsError(e))
    api
      .applications()
      .then((a) => alive && (setApps(a), setAppsError(undefined)))
      .catch((e: Error) => alive && setAppsError(e))
    return () => {
      alive = false
    }
  }, [dataVersion])

  // A first sync runs in the background after connecting: poll until it finishes, then refresh
  // everything, so new applications show up in the sidebar and filters without reloading the page.
  const syncing = !!integrations?.some((i) => i.status === 'connected' && !i.last_synced_at)
  useEffect(() => {
    if (!syncing) return
    let alive = true
    const id = window.setInterval(() => {
      api
        .integrations()
        .then((list) => {
          if (!alive) return
          if (!list.some((i) => i.status === 'connected' && !i.last_synced_at)) setDataVersion((v) => v + 1)
          else setIntegrations(list)
        })
        .catch(() => undefined)
    }, 5000)
    return () => {
      alive = false
      window.clearInterval(id)
    }
  }, [syncing])

  // The scheduler syncs in the background: when the tab comes back after a while, refetch so new
  // applications and figures appear without a page reload.
  useEffect(() => {
    const loadedAt = Date.now()
    const onVisible = () => {
      if (document.visibilityState === 'visible' && Date.now() - loadedAt > 5 * 60_000) setDataVersion((v) => v + 1)
    }
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [dataVersion])

  const theme = settings?.user.theme
  useEffect(() => {
    if (!theme) return
    applyTheme(theme)
    if (theme !== 'system') return
    const mq = window.matchMedia('(prefers-color-scheme: dark)')
    const onChange = () => applyTheme('system')
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [theme])

  const value = useMemo<WorkspaceContextValue>(
    () => ({
      settings,
      settingsError,
      apps,
      appsError,
      integrations,
      integrationsError,
      setIntegration: (next) =>
        setIntegrations((list) => list?.map((i) => (i.provider === next.provider ? next : i))),
      demoMode: !!integrations?.some((i) => i.status === 'demo'),
      dataVersion,
      invalidate: () => setDataVersion((v) => v + 1),
      reloadSettings,
      setUser: (user) => setSettings((s) => (s ? { ...s, user } : s)),
      setWorkspace: (workspace) => setSettings((s) => (s ? { ...s, workspace } : s)),
      currency: settings?.workspace.currency ?? 'USD',
    }),
    [settings, settingsError, apps, appsError, integrations, integrationsError, dataVersion, reloadSettings],
  )
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useWorkspace() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useWorkspace must be used inside WorkspaceProvider')
  return v
}
