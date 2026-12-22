import { clsx } from 'clsx'
import { ArrowRight, Check, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { IconButton } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useHelpContent } from '@/help'
import { api } from '@/lib/api'

const hiddenKey = (workspaceId: number) => `devpulse.onboarding.hidden.v1.${workspaceId}`

function readHidden(workspaceId: number) {
  try {
    return localStorage.getItem(hiddenKey(workspaceId)) !== null
  } catch {
    return false
  }
}

/** Whether any of the workspace's own applications has received data from the SDK. */
function useSdkReceiving(appIds: number[], dataVersion: number): boolean | undefined {
  const [receiving, setReceiving] = useState<boolean>()
  const key = appIds.join(',')
  useEffect(() => {
    if (!key) {
      setReceiving(false)
      return
    }
    let alive = true
    // Few apps per workspace; stop at the first that has data.
    ;(async () => {
      for (const id of key.split(',').map(Number).slice(0, 10)) {
        try {
          const s = await api.sdk(id)
          if (s.users > 0 || s.last_seen_at) {
            if (alive) setReceiving(true)
            return
          }
        } catch {
          /* no access or the app was removed: treat as no data */
        }
      }
      if (alive) setReceiving(false)
    })()
    return () => {
      alive = false
    }
  }, [key, dataVersion])
  return receiving
}

/**
 * Getting-started checklist on the dashboard. Each step is ticked from the workspace's real state
 * (own app added, live integration connected, SDK data received, e-mail alerts on), so it needs no
 * extra bookkeeping. It disappears when every step is done or when the user hides it.
 */
export function OnboardingChecklist() {
  const { settings, apps, integrations, dataVersion } = useWorkspace()
  const { onboarding: o } = useHelpContent()
  const navigate = useNavigate()
  const workspaceId = settings?.workspace.id
  const [hidden, setHidden] = useState(() => (workspaceId ? readHidden(workspaceId) : false))
  useEffect(() => {
    if (workspaceId) setHidden(readHidden(workspaceId))
  }, [workspaceId])

  const ownApps = (apps ?? []).filter((a) => !a.is_demo)
  const sdkReceiving = useSdkReceiving(
    ownApps.map((a) => a.id),
    dataVersion,
  )

  if (!settings || !apps || !integrations || sdkReceiving === undefined || hidden) return null

  const prefs = settings.user.notification_prefs
  const steps = [
    { id: 'app', text: o.steps.app, done: ownApps.length > 0, to: '/applications' },
    { id: 'integration', text: o.steps.integration, done: integrations.some((i) => i.status === 'connected'), to: '/integrations' },
    { id: 'sdk', text: o.steps.sdk, done: sdkReceiving, to: ownApps[0] ? `/applications/${ownApps[0].id}` : '/applications' },
    // Only offered when the server can send e-mail (SMTP configured).
    ...(settings.features.email
      ? [{ id: 'alerts', text: o.steps.alerts, done: prefs.weekly_digest || prefs.revenue_anomalies || prefs.integration_errors, to: '/settings' }]
      : []),
  ]
  const done = steps.filter((s) => s.done).length
  if (done === steps.length) return null

  const hide = () => {
    try {
      localStorage.setItem(hiddenKey(settings.workspace.id), new Date().toISOString())
    } catch {
      /* ignore */
    }
    setHidden(true)
  }

  return (
    <Card className="mb-5 p-4" aria-labelledby="onboarding-title">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0 flex-1">
          <h2 id="onboarding-title" className="text-[14px] font-semibold text-fg">
            {o.title}
          </h2>
          <div className="mt-2 flex items-center gap-3">
            <div
              className="h-1.5 w-full max-w-xs overflow-hidden rounded-full bg-surface-3"
              role="progressbar"
              aria-valuemin={0}
              aria-valuemax={steps.length}
              aria-valuenow={done}
              aria-label={o.title}
            >
              <div className="h-full rounded-full bg-accent transition-all" style={{ width: `${(done / steps.length) * 100}%` }} />
            </div>
            <span className="shrink-0 text-xs tabular text-subtle">
              {o.progress.replace('{done}', String(done)).replace('{total}', String(steps.length))}
            </span>
          </div>
        </div>
        <IconButton label={o.hide} onClick={hide} className="-me-1.5 -mt-1">
          <X className="h-4 w-4" aria-hidden />
        </IconButton>
      </div>
      <ol className={clsx('mt-4 grid gap-2.5 sm:grid-cols-2', steps.length === 4 ? 'xl:grid-cols-4' : 'xl:grid-cols-3')}>
        {steps.map((s, i) => (
          <li
            key={s.id}
            className={clsx('flex gap-3 rounded-md border p-3', s.done ? 'border-border bg-surface-2/40' : 'border-border-strong bg-surface-2')}
          >
            <span
              className={clsx(
                'mt-px flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-2xs font-semibold',
                s.done ? 'bg-accent text-accent-fg' : 'border border-border-strong text-subtle',
              )}
              aria-hidden
            >
              {s.done ? <Check className="h-3 w-3" /> : i + 1}
            </span>
            <div className="min-w-0">
              <div className={clsx('text-[13px] font-medium', s.done ? 'text-subtle line-through' : 'text-fg')}>{s.text.title}</div>
              <p className="mt-0.5 text-xs leading-relaxed text-subtle">{s.text.body}</p>
              {s.done ? (
                <span className="mt-1.5 inline-block text-xs text-pos">{o.done}</span>
              ) : (
                <button
                  type="button"
                  onClick={() => navigate(s.to)}
                  className="mt-1.5 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline"
                >
                  {s.text.action}
                  <ArrowRight className="h-3 w-3 rtl:rotate-180" aria-hidden />
                </button>
              )}
            </div>
          </li>
        ))}
      </ol>
    </Card>
  )
}
