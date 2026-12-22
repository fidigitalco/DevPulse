import { Suspense, type ReactNode } from 'react'
import { createBrowserRouter, Navigate, Outlet, RouterProvider, useLocation } from 'react-router-dom'
import { PageError } from '@/components/PageError'
import { ProPage } from '@/components/audience/ProGate'
import { AppShell } from '@/components/layout/AppShell'
import { Logo } from '@/components/layout/Sidebar'
import { Skeleton } from '@/components/ui/States'
import { AuthProvider, useAuth } from '@/context/AuthContext'
import { FiltersProvider } from '@/context/FiltersContext'
import { ToastProvider } from '@/context/ToastContext'
import { WorkspaceProvider } from '@/context/WorkspaceContext'
import { I18nProvider, useT } from '@/i18n/I18nProvider'
import { lazyPage } from '@/lib/lazyPage'
import NotFoundPage from '@/pages/NotFoundPage'

const DashboardPage = lazyPage(() => import('@/pages/DashboardPage'))
const RevenuePage = lazyPage(() => import('@/pages/RevenuePage'))
const SubscriptionsPage = lazyPage(() => import('@/pages/SubscriptionsPage'))
const AdvertisingPage = lazyPage(() => import('@/pages/AdvertisingPage'))
const AdSpendPage = lazyPage(() => import('@/pages/AdSpendPage'))
const ReviewsPage = lazyPage(() => import('@/pages/ReviewsPage'))
const PasswordPage = lazyPage(() => import('@/pages/PasswordPage'))
const InsightsPage = lazyPage(() => import('@/pages/InsightsPage'))
const ApplicationsPage = lazyPage(() => import('@/pages/ApplicationsPage'))
const ApplicationDetailPage = lazyPage(() => import('@/pages/ApplicationDetailPage'))
const IntegrationsPage = lazyPage(() => import('@/pages/IntegrationsPage'))
const SettingsPage = lazyPage(() => import('@/pages/SettingsPage'))
const AuthPage = lazyPage(() => import('@/pages/AuthPage'))
const UsersPage = lazyPage(() => import('@/pages/UsersPage'))
const PremiumPage = lazyPage(() => import('@/pages/PremiumPage'))
const SourcesPage = lazyPage(() => import('@/pages/SourcesPage'))
const PushPage = lazyPage(() => import('@/pages/PushPage'))
const FeedbackPage = lazyPage(() => import('@/pages/FeedbackPage'))
const AppReportsPage = lazyPage(() => import('@/pages/AppReportsPage'))
const CrashesPage = lazyPage(() => import('@/pages/CrashesPage'))
const LogsPage = lazyPage(() => import('@/pages/LogsPage'))
const BillingPage = lazyPage(() => import('@/pages/BillingPage'))
const HelpPage = lazyPage(() => import('@/pages/HelpPage'))
const LandingPage = lazyPage(() => import('@/pages/LandingPage'))
const AdminPage = lazyPage(() => import('@/pages/AdminPage'))
const GuidePage = lazyPage(() => import('@/pages/GuidePage'))

function PageFallback() {
  const { t } = useT()
  return (
    <div className="space-y-4" aria-busy="true" aria-label={t('nav.loadingPage')}>
      <Skeleton className="h-7 w-48" />
      <div className="grid grid-cols-2 gap-3 md:grid-cols-3 xl:grid-cols-6">
        {Array.from({ length: 6 }).map((_, i) => (
          <Skeleton key={i} className="h-28 rounded-lg" />
        ))}
      </div>
      <Skeleton className="h-80 rounded-lg" />
    </div>
  )
}

const page = (el: ReactNode) => <Suspense fallback={<PageFallback />}>{el}</Suspense>

function FullPageLoading() {
  const { t } = useT()
  return (
    <div className="flex min-h-screen items-center justify-center bg-bg" aria-busy="true" aria-label={t('nav.loading')}>
      <div className="animate-pulse">
        <Logo />
      </div>
    </div>
  )
}

/** Signed-in area: workspace data is only loaded once there is a session. */
function RequireAuth() {
  const { state } = useAuth()
  const location = useLocation()
  if (state.status === 'loading') return <FullPageLoading />
  if (state.status === 'signed-out') {
    // Visitors who are not signed in see the landing page at the root, and the sign-in page elsewhere.
    if (location.pathname === '/')
      return (
        <Suspense fallback={<FullPageLoading />}>
          <LandingPage />
        </Suspense>
      )
    return <Navigate to="/login" replace state={{ from: location }} />
  }
  const userId = state.session.user.id
  return (
    // Keyed by user so nothing from a previous account survives a sign-in on the same browser.
    <WorkspaceProvider key={userId}>
      <FiltersProvider userId={userId}>
        <Outlet />
      </FiltersProvider>
    </WorkspaceProvider>
  )
}

/** Sign-in and registration pages; a signed-in user is sent back where they came from. */
function PublicOnly({ children }: { children: ReactNode }) {
  const { state } = useAuth()
  const location = useLocation()
  if (state.status === 'loading') return <FullPageLoading />
  if (state.status === 'signed-in') {
    const from = (location.state as { from?: { pathname?: string } } | null)?.from?.pathname
    return <Navigate to={from && from !== '/login' && from !== '/register' ? from : '/'} replace />
  }
  return <Suspense fallback={<FullPageLoading />}>{children}</Suspense>
}

const router = createBrowserRouter([
  {
    errorElement: <PageError />,
    children: [
      {
        // The landing page, also reachable when signed in.
        path: 'welcome',
        element: (
          <Suspense fallback={<FullPageLoading />}>
            <LandingPage />
          </Suspense>
        ),
      },
      {
        // The integration guide for app developers, public so it can be shared before sign-up.
        path: 'guide',
        element: (
          <Suspense fallback={<FullPageLoading />}>
            <GuidePage />
          </Suspense>
        ),
      },
      {
        path: 'login',
        element: (
          <PublicOnly>
            <AuthPage mode="login" />
          </PublicOnly>
        ),
      },
      {
        path: 'register',
        element: (
          <PublicOnly>
            <AuthPage mode="register" />
          </PublicOnly>
        ),
      },
      // Links from e-mails: they work signed in and signed out.
      ...(['forgot-password', 'reset-password', 'verify-email'] as const).map((mode) => ({
        path: mode,
        element: (
          <Suspense fallback={<FullPageLoading />}>
            <PasswordPage mode={mode} />
          </Suspense>
        ),
      })),
      {
        element: <RequireAuth />,
        children: [
          {
            element: <AppShell />,
            children: [
              {
                errorElement: <PageError />,
                children: [
                  { index: true, element: page(<DashboardPage />) },
                  { path: 'revenue', element: page(<ProPage feature="revenue"><RevenuePage /></ProPage>) },
                  { path: 'subscriptions', element: page(<ProPage feature="subscriptions"><SubscriptionsPage /></ProPage>) },
                  { path: 'advertising', element: page(<ProPage feature="advertising"><AdvertisingPage /></ProPage>) },
                  { path: 'ad-spend', element: page(<ProPage feature="ad_spend"><AdSpendPage /></ProPage>) },
                  { path: 'reviews', element: page(<ProPage feature="reviews"><ReviewsPage /></ProPage>) },
                  { path: 'insights', element: page(<ProPage feature="insights"><InsightsPage /></ProPage>) },
                  { path: 'users', element: page(<UsersPage />) },
                  { path: 'app-reports', element: page(<AppReportsPage />) },
                  { path: 'premium', element: page(<PremiumPage />) },
                  { path: 'sources', element: page(<SourcesPage />) },
                  { path: 'push', element: page(<PushPage />) },
                  { path: 'feedback', element: page(<FeedbackPage />) },
                  { path: 'crashes', element: page(<CrashesPage />) },
                  { path: 'logs', element: page(<LogsPage />) },
                  { path: 'applications', element: page(<ApplicationsPage />) },
                  { path: 'applications/:id', element: page(<ApplicationDetailPage />) },
                  { path: 'integrations', element: page(<IntegrationsPage />) },
                  { path: 'settings', element: page(<SettingsPage />) },
                  { path: 'billing', element: page(<BillingPage />) },
                  { path: 'help', element: page(<HelpPage />) },
                  { path: 'admin', element: page(<AdminPage />) },
                  { path: '*', element: <NotFoundPage /> },
                ],
              },
            ],
          },
        ],
      },
    ],
  },
])

function Routes() {
  // Remount pages when the language changes so every locale-formatted value refreshes.
  const { lang } = useT()
  return <RouterProvider key={lang.code} router={router} />
}

export default function App() {
  return (
    <I18nProvider>
      <ToastProvider>
        <AuthProvider>
          <Routes />
        </AuthProvider>
      </ToastProvider>
    </I18nProvider>
  )
}
