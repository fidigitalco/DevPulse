import { Menu, ServerCrash, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Outlet, useLocation } from 'react-router-dom'
import { Button, IconButton } from '@/components/ui/Button'
import { useAuth } from '@/context/AuthContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { HelpProvider } from '@/help/HelpContext'
import { RealDataMoment } from '@/onboarding/RealDataMoment'
import { useT } from '@/i18n/I18nProvider'
import { ApiError } from '@/lib/api'
import { Logo, SidebarContent } from './Sidebar'
import { Notifications } from './Notifications'
import { DESKTOP, useMediaQuery } from '@/hooks/useMediaQuery'

export function AppShell() {
  const [drawer, setDrawer] = useState(false)
  const desktop = useMediaQuery(DESKTOP)
  const location = useLocation()
  const { t } = useT()
  const { state } = useAuth()
  const userId = state.status === 'signed-in' ? state.session.user.id : 0

  useEffect(() => setDrawer(false), [location.pathname])
  // While the menu is open the page behind it does not scroll.
  useEffect(() => {
    if (!drawer) return
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [drawer])
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [location.pathname])

  return (
    <HelpProvider userId={userId}>
      <div className="flex min-h-screen">
        <a href="#main" className="sr-only focus:not-sr-only focus:fixed focus:start-3 focus:top-3 focus:z-[70] focus:rounded focus:bg-accent focus:px-3 focus:py-1.5 focus:text-accent-fg">
          {t('nav.skip')}
        </a>
        <aside className="fixed inset-y-0 start-0 z-30 hidden w-56 border-e border-border bg-bg lg:block">
          <SidebarContent />
        </aside>

        {drawer && (
          <div className="fixed inset-0 z-50 lg:hidden" role="dialog" aria-modal="true" aria-label={t('nav.navigation')}>
            <div className="absolute inset-0 bg-black/60" onClick={() => setDrawer(false)} aria-hidden />
            <aside className="absolute inset-y-0 start-0 flex w-[min(15rem,78vw)] animate-fade-in flex-col overscroll-contain border-e border-border bg-bg pb-[env(safe-area-inset-bottom)] pt-[env(safe-area-inset-top)]">
              <IconButton label={t('nav.close')} onClick={() => setDrawer(false)} className="absolute end-2 top-[calc(env(safe-area-inset-top)+0.75rem)]">
                <X className="h-4 w-4" />
              </IconButton>
              <SidebarContent onNavigate={() => setDrawer(false)} />
            </aside>
          </div>
        )}

        <div className="flex min-w-0 flex-1 flex-col lg:ps-56">
          <header className="sticky top-0 z-20 box-content flex h-12 items-center justify-between border-b border-border bg-bg/85 px-3 pt-[env(safe-area-inset-top)] backdrop-blur lg:hidden">
            <div className="flex items-center gap-2">
              <IconButton label={t('nav.open')} onClick={() => setDrawer(true)} data-tour="nav.menu">
                <Menu className="h-4 w-4" />
              </IconButton>
              <Logo />
            </div>
            {/* One bell at a time: the header's on desktop, this one on small screens (one fetch). */}
            {!desktop && <Notifications />}
          </header>
          <main id="main" className="mx-auto w-full min-w-0 max-w-[1440px] flex-1 px-4 pb-[calc(3rem+env(safe-area-inset-bottom))] pt-5 sm:px-6 lg:px-8 lg:pt-6">
            <ApiOfflineBanner />
            <Outlet />
          <RealDataMoment />
          </main>
        </div>
      </div>
    </HelpProvider>
  )
}

/** Shown on every page when the backend can't be reached, with the command to start it. */
function ApiOfflineBanner() {
  const { settingsError, reloadSettings, invalidate } = useWorkspace()
  const { t } = useT()
  if (!(settingsError instanceof ApiError) || settingsError.status !== 0) return null
  return (
    <div role="alert" className="mb-5 flex flex-wrap items-start gap-3 rounded-lg border border-neg/30 bg-neg/5 p-4 text-xs leading-relaxed text-muted">
      <ServerCrash className="mt-px h-4 w-4 shrink-0 text-neg" aria-hidden />
      <div className="min-w-0 flex-1">
        <p className="text-[13px] font-medium text-fg">{t('offline.title')}</p>
        <p className="mt-1">{t('offline.body')}</p>
        <pre dir="ltr" className="mt-2 overflow-x-auto rounded-md border border-border bg-surface-2 px-3 py-2 font-mono text-2xs text-fg">
          cd backend{'\n'}source .venv/bin/activate   # Windows: .venv\Scripts\activate{'\n'}uvicorn app.main:app --reload --port 8000
        </pre>
      </div>
      <Button
        size="sm"
        onClick={async () => {
          await reloadSettings()
          invalidate()
        }}
      >
        {t('offline.retry')}
      </Button>
    </div>
  )
}
