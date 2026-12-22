import type { ReactNode } from 'react'
import { Badge } from '@/components/ui/Badge'
import { RefreshBar } from '@/components/ui/States'
import { useWorkspace } from '@/context/WorkspaceContext'
import { DESKTOP, useMediaQuery } from '@/hooks/useMediaQuery'
import { PageHelpButton } from '@/help/PageHelp'
import { useT } from '@/i18n/I18nProvider'
import { AppFilter } from './AppFilter'
import { DateRangePicker } from './DateRangePicker'
import { Notifications } from './Notifications'

export function PageHeader({
  title,
  description,
  actions,
  filters = false,
  appFilter = true,
  dateFilter = true,
  fetching = false,
  leading,
}: {
  title: ReactNode
  description?: ReactNode
  actions?: ReactNode
  /** Show the date range (and optionally application) filters. */
  filters?: boolean
  appFilter?: boolean
  /** With `filters`, show the date range picker (the audience pages filter by application only). */
  dateFilter?: boolean
  fetching?: boolean
  leading?: ReactNode
}) {
  const { demoMode } = useWorkspace()
  const desktop = useMediaQuery(DESKTOP)
  const { t } = useT()
  return (
    <div className="mb-5">
      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3">
        <div className="flex min-w-0 items-center gap-3">
          {leading}
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h1 className="truncate text-lg font-semibold tracking-tight">{title}</h1>
              {demoMode && (
                <Badge tone="warn" dot>
                  {t('demo.badge')}
                </Badge>
              )}
            </div>
            {description && <p className="mt-0.5 text-[13px] text-subtle">{description}</p>}
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {filters && (appFilter || dateFilter) && (
            <div data-tour="filters" className="flex flex-wrap items-center gap-2">
              {appFilter && <AppFilter />}
              {dateFilter && <DateRangePicker />}
            </div>
          )}
          {actions}
          <PageHelpButton />
          {desktop && <Notifications />}
        </div>
      </div>
      <div className="mt-4">
        <RefreshBar active={fetching} />
      </div>
    </div>
  )
}
