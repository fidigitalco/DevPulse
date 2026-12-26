import { clsx } from 'clsx'
import {
  BadgeDollarSign,
  BellRing,
  Bug,
  Star,
  Target,
  CircleHelp,
  CreditCard,
  Crown,
  Lock,
  MessageSquare,
  ScrollText,
  Share2,
  Users,
  FileBarChart,
  LayoutDashboard,
  Lightbulb,
  LogOut,
  Megaphone,
  Plug,
  Repeat,
  Settings,
  ShieldCheck,
  Smartphone,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useState } from 'react'
import { NavLink, useLocation } from 'react-router-dom'
import { IconButton } from '@/components/ui/Button'
import { useAuth } from '@/context/AuthContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'
import type { MessageKey } from '@/i18n/locales/en'
import { api } from '@/lib/api'
import { FEEDBACK_CHANGED } from '@/lib/events'
import type { ProFeature } from '@/lib/types'

interface NavItem {
  to: string
  label: MessageKey
  icon: LucideIcon
  end?: boolean
  /** Pro module: shows a lock on the free plan. */
  feature?: ProFeature
  /** Only for the operator of the installation (SUPERADMIN_EMAILS). */
  superadmin?: boolean
}

const NAV: { title: MessageKey; items: NavItem[] }[] = [
  { title: 'nav.overview', items: [{ to: '/', label: 'nav.dashboard', icon: LayoutDashboard, end: true }] },
  {
    title: 'nav.analytics',
    items: [
      { to: '/revenue', label: 'nav.revenue', icon: BadgeDollarSign, feature: 'revenue' },
      { to: '/subscriptions', label: 'nav.subscriptions', icon: Repeat, feature: 'subscriptions' },
      { to: '/advertising', label: 'nav.advertising', icon: Megaphone, feature: 'advertising' },
      { to: '/ad-spend', label: 'nav.adSpend', icon: Target, feature: 'ad_spend' },
      { to: '/insights', label: 'nav.insights', icon: Lightbulb, feature: 'insights' },
    ],
  },
  {
    title: 'nav.audience',
    items: [
      { to: '/users', label: 'nav.users', icon: Users, feature: 'users' },
      { to: '/app-reports', label: 'nav.appReports', icon: FileBarChart, feature: 'users' },
      { to: '/premium', label: 'nav.premium', icon: Crown, feature: 'premium' },
      { to: '/sources', label: 'nav.sources', icon: Share2, feature: 'sources' },
      { to: '/push', label: 'nav.push', icon: BellRing, feature: 'push' },
    ],
  },
  {
    title: 'nav.quality',
    items: [
      { to: '/reviews', label: 'nav.reviews', icon: Star, feature: 'reviews' },
      { to: '/feedback', label: 'nav.feedback', icon: MessageSquare, feature: 'feedback' },
      { to: '/crashes', label: 'nav.crashes', icon: Bug, feature: 'crashes' },
      { to: '/logs', label: 'nav.logs', icon: ScrollText, feature: 'logs' },
    ],
  },
  {
    title: 'nav.workspace',
    items: [
      { to: '/applications', label: 'nav.applications', icon: Smartphone },
      { to: '/integrations', label: 'nav.integrations', icon: Plug },
      { to: '/billing', label: 'nav.billing', icon: CreditCard },
      { to: '/settings', label: 'nav.settings', icon: Settings },
      { to: '/help', label: 'nav.help', icon: CircleHelp },
      { to: '/admin', label: 'nav.admin', icon: ShieldCheck, superadmin: true },
    ],
  },
]

export function Logo() {
  return (
    <div className="flex items-center gap-2">
      <svg viewBox="0 0 32 32" className="h-6 w-6" aria-hidden>
        <rect width="32" height="32" rx="7" className="fill-surface-3" />
        <path d="M5 17h5l3-8 5 15 3-7h6" fill="none" stroke="rgb(var(--accent))" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      </svg>
      <span className="text-[15px] font-semibold tracking-tight">DevPulse</span>
    </div>
  )
}

/** Unread feedback (DevPulse's own and each app connector's), refreshed every minute, on
 * navigation and when the Feedback page changes something. */
function useFeedbackBadge(enabled: boolean): number {
  const [n, setN] = useState(0)
  const { pathname } = useLocation()
  const { dataVersion } = useWorkspace()
  useEffect(() => {
    if (!enabled) return
    let alive = true
    const load = () =>
      api
        .feedbackBadge()
        .then((r) => alive && setN(r.new))
        .catch(() => undefined)
    load()
    const id = window.setInterval(load, 60_000)
    window.addEventListener(FEEDBACK_CHANGED, load)
    return () => {
      alive = false
      window.clearInterval(id)
      window.removeEventListener(FEEDBACK_CHANGED, load)
    }
  }, [enabled, pathname, dataVersion])
  return enabled ? n : 0
}

export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { settings, demoMode, apps } = useWorkspace()
  const { signOut, state } = useAuth()
  const isSuperadmin = state.status === 'signed-in' && !!state.session.user.is_superadmin
  const { t } = useT()
  const feedbackNew = useFeedbackBadge(!!settings?.plan?.features.includes('feedback'))
  return (
    <div className="flex h-full min-h-0 flex-1 flex-col">
      <div className="flex h-14 shrink-0 items-center px-4">
        <Logo />
      </div>
      <nav aria-label={t('nav.main')} className="scrollbar-thin min-h-0 flex-1 space-y-5 overflow-y-auto overscroll-contain px-2.5 py-2">
        {NAV.map((group) => (
          <div key={group.title} data-tour={group.title}>
            <div className="mb-1 px-2 text-2xs font-medium uppercase tracking-wider text-subtle">{t(group.title)}</div>
            <ul className="space-y-px">
              {group.items.filter((item) => !item.superadmin || isSuperadmin).map((item) => (
                <li key={item.to} data-tour={item.to === '/help' ? 'nav.help' : undefined}>
                  <NavLink
                    to={item.to}
                    end={item.end}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      clsx(
                        'group flex h-8 items-center gap-2.5 rounded-md px-2 text-[13px] transition-colors',
                        isActive ? 'bg-surface-3 font-medium text-fg' : 'text-muted hover:bg-surface-2 hover:text-fg',
                      )
                    }
                  >
                    {({ isActive }) => (
                      <>
                        <item.icon className={clsx('h-4 w-4', isActive ? 'text-accent' : 'text-subtle group-hover:text-muted')} aria-hidden />
                        {t(item.label)}
                        {item.feature && settings?.plan && !settings.plan.features.includes(item.feature) && (
                          <Lock className="ms-auto h-3 w-3 text-subtle" aria-label={t('pro.locked')} />
                        )}
                        {item.to === '/applications' && apps && (
                          <span className="ms-auto text-2xs tabular text-subtle">{apps.length}</span>
                        )}
                        {item.to === '/feedback' && feedbackNew > 0 && (
                          <span
                            className="ms-auto rounded-full bg-accent px-1.5 text-2xs font-medium tabular text-white"
                            aria-label={t('feedback.newCount', { n: feedbackNew })}
                          >
                            {feedbackNew > 99 ? '99+' : feedbackNew}
                          </span>
                        )}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ))}
      </nav>
      <div className="shrink-0 border-t border-border p-3">
        {demoMode && (
          <div className="mb-3 rounded-md border border-warn/25 bg-warn/5 px-2.5 py-2 text-2xs leading-relaxed text-muted">
            <span className="font-medium text-warn">{t('demo.sidebarTitle')}</span> {t('demo.sidebarBody')}
          </div>
        )}
        <div className="flex items-center gap-2.5 px-1">
          <div className="flex h-7 w-7 items-center justify-center rounded-full bg-surface-3 text-2xs font-semibold text-muted" aria-hidden>
            {settings?.user.name
              .split(' ')
              .map((p) => p[0])
              .slice(0, 2)
              .join('') ?? '··'}
          </div>
          <div className="min-w-0 flex-1">
            <div className="truncate text-xs font-medium text-fg">{settings?.workspace.name ?? t('nav.loading')}</div>
            <div className="truncate text-2xs text-subtle">{settings?.user.email ?? ''}</div>
          </div>
          <IconButton label={t('auth.signOut')} title={t('auth.signOut')} onClick={() => void signOut()}>
            <LogOut className="h-3.5 w-3.5" aria-hidden />
          </IconButton>
        </div>
      </div>
    </div>
  )
}
