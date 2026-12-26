import { clsx } from 'clsx'
import { Bell, CheckCheck, CreditCard, Crown, Lightbulb, RefreshCw, Info, UserMinus, UserPlus } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { useNavigate } from 'react-router-dom'
import { Popover } from '@/components/ui/Popover'
import { Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { useNotificationText } from '@/i18n/labels'
import { playChime, showDesktop } from '@/lib/alerts'
import { api } from '@/lib/api'
import { timeAgo } from '@/lib/format'
import type { AppNotification } from '@/lib/types'

const ICONS = { sync: RefreshCw, insight: Lightbulb, system: Info } as const
const ACTIVITY_ICONS: Record<string, typeof Info> = {
  activity_new_user: UserPlus,
  activity_deleted_user: UserMinus,
  activity_new_premium: Crown,
  activity_payment: CreditCard,
}
const POLL_MS = 30_000

export function Notifications() {
  const { dataVersion, settings } = useWorkspace()
  const { data, error, loading, reload } = useApi(api.notifications, [dataVersion])
  const navigate = useNavigate()
  const toast = useToast()
  const unread = data?.filter((n) => !n.read_at).length ?? 0
  const { t } = useT()
  const textOf = useNotificationText()
  const soundOn = settings?.user.notification_prefs.sound ?? true

  // New activity arrives while the page is open: check every 30 seconds.
  useEffect(() => {
    const id = window.setInterval(reload, POLL_MS)
    return () => window.clearInterval(id)
  }, [reload])

  // Chime and show a desktop notification for notifications newer than the last ones seen.
  const seen = useRef<string | null>(null)
  useEffect(() => {
    if (!data) return
    const newest = data.reduce((m, n) => (n.created_at > m ? n.created_at : m), '')
    if (seen.current === null) {
      seen.current = newest // the first load is not news
      return
    }
    const fresh = data.filter((n) => !n.read_at && n.created_at > (seen.current ?? ''))
    seen.current = newest > seen.current ? newest : seen.current
    if (!fresh.length) return
    if (soundOn) playChime()
    for (const n of fresh.slice(0, 3)) {
      const text = textOf(n)
      showDesktop(text.title, text.body, () => n.link && navigate(n.link))
    }
  }, [data, soundOn, textOf, navigate])

  const open = async (n: AppNotification, close: () => void) => {
    close()
    if (!n.read_at) {
      try {
        await api.markRead(n.id)
        reload()
      } catch (e) {
        toast((e as Error).message, 'error')
      }
    }
    if (n.link) navigate(n.link)
  }

  return (
    <Popover
      className="w-[min(360px,calc(100vw-1.5rem))]"
      trigger={({ open: isOpen, toggle }) => (
        <button
          type="button"
          onClick={toggle}
          aria-expanded={isOpen}
          aria-label={unread ? t('notif.unread', { count: unread }) : t('notif.title')}
          className="relative inline-flex h-8 w-8 items-center justify-center rounded-md text-muted hover:bg-surface-2 hover:text-fg"
        >
          <Bell className="h-4 w-4" aria-hidden />
          {unread > 0 && <span className="absolute end-1.5 top-1.5 h-2 w-2 rounded-full border-2 border-bg bg-accent" aria-hidden />}
        </button>
      )}
    >
      {(close) => (
        <div>
          <div className="flex items-center justify-between border-b border-border px-3 py-2.5">
            <span className="text-[13px] font-medium">{t('notif.title')}</span>
            <button
              type="button"
              disabled={!unread}
              onClick={async () => {
                try {
                  await api.markAllRead()
                  reload()
                } catch (e) {
                  toast((e as Error).message, 'error')
                }
              }}
              className="inline-flex items-center gap-1 text-xs text-muted hover:text-fg disabled:opacity-40"
            >
              <CheckCheck className="h-3.5 w-3.5" aria-hidden /> {t('notif.markAll')}
            </button>
          </div>
          <div className="scrollbar-thin max-h-96 overflow-y-auto">
            {loading ? (
              <div className="space-y-3 p-3">
                <Skeleton className="h-10" />
                <Skeleton className="h-10" />
              </div>
            ) : error ? (
              <p className="p-4 text-xs text-neg">{error.message}</p>
            ) : !data?.length ? (
              <p className="p-6 text-center text-xs text-subtle">{t('notif.empty')}</p>
            ) : (
              <ul className="divide-y divide-border">
                {data.map((n) => {
                  const Icon = ACTIVITY_ICONS[n.template ?? ''] ?? ICONS[n.kind as keyof typeof ICONS] ?? Info
                  const text = textOf(n)
                  return (
                    <li key={n.id}>
                      <button
                        type="button"
                        onClick={() => open(n, close)}
                        className="flex w-full gap-3 px-3 py-2.5 text-start hover:bg-surface-2"
                      >
                        <Icon className={clsx('mt-0.5 h-3.5 w-3.5 shrink-0', n.read_at ? 'text-subtle' : 'text-accent')} aria-hidden />
                        <span className="min-w-0 flex-1">
                          <span className={clsx('block text-[13px]', n.read_at ? 'text-muted' : 'font-medium text-fg')}>{text.title}</span>
                          <span className="mt-0.5 block text-xs leading-relaxed text-subtle">{text.body}</span>
                          <span className="mt-1 block text-2xs text-subtle">{timeAgo(n.created_at)}</span>
                        </span>
                        {!n.read_at && <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent" aria-label={t('notif.unreadDot')} />}
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </div>
      )}
    </Popover>
  )
}
