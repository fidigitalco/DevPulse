import { LayoutGrid } from 'lucide-react'
import { useEffect } from 'react'
import { useFilters } from '@/context/FiltersContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'

export function AppFilter() {
  const { apps } = useWorkspace()
  const { appId, setAppId } = useFilters()
  const { t } = useT()

  // On the free plan a few applications are open. When it is a single one, name it instead of "all".
  const open = apps?.filter((a) => !a.locked)
  const free = apps?.some((a) => a.locked) && open?.length === 1 ? open[0] : undefined

  // Drop a persisted filter that points at a deleted or locked application.
  useEffect(() => {
    if (apps && appId !== null && !apps.some((a) => a.id === appId && !a.locked)) setAppId(null)
  }, [apps, appId, setAppId])

  return (
    <div className="relative">
      <LayoutGrid className="pointer-events-none absolute start-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-subtle" aria-hidden />
      <select
        aria-label={t('filter.byApp')}
        value={free ? '' : (appId ?? '')}
        onChange={(e) => setAppId(e.target.value ? Number(e.target.value) : null)}
        className="h-8 max-w-[11rem] appearance-none truncate rounded-md border border-border-strong bg-surface-2 ps-8 pe-7 text-[13px] font-medium text-fg hover:bg-surface-3 focus:outline-none focus:ring-2 focus:ring-accent/30"
      >
        <option value="">{free ? free.name : t('filter.allApps')}</option>
        {apps?.filter((a) => a.id !== free?.id).map((a) => (
          <option key={a.id} value={a.id} disabled={a.locked}>
            {a.locked ? `${a.name} · Pro` : a.name}
          </option>
        ))}
      </select>
      <svg className="pointer-events-none absolute end-2.5 top-1/2 h-3 w-3 -translate-y-1/2 text-subtle" viewBox="0 0 12 12" aria-hidden>
        <path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" />
      </svg>
    </div>
  )
}
