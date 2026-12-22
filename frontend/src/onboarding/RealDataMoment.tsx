import { PartyPopper } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { Modal } from '@/components/ui/Modal'
import { useAuth } from '@/context/AuthContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useHelpContent } from '@/help'
import { api } from '@/lib/api'
import { formatNumber } from '@/lib/format'

const seenKey = (workspaceId: number) => `devpulse.realdata.v1.${workspaceId}`

function seen(workspaceId: number) {
  try {
    return localStorage.getItem(seenKey(workspaceId)) !== null
  } catch {
    return true
  }
}

/**
 * The "aha" moment: the first time a live integration has synced, tell the user their own numbers
 * are in and offer to remove the demo data that is still mixed in. Shown once per workspace.
 */
export function RealDataMoment() {
  const { settings, apps, integrations, invalidate } = useWorkspace()
  const { state } = useAuth()
  const { onboarding } = useHelpContent()
  const o = onboarding.real
  const toast = useToast()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const [busy, setBusy] = useState(false)

  const workspaceId = settings?.workspace.id
  const live = (integrations ?? []).filter((i) => i.status === 'connected' && i.last_synced_at)

  useEffect(() => {
    if (workspaceId && live.length > 0 && !seen(workspaceId)) setOpen(true)
  }, [workspaceId, live.length])

  if (!open || !workspaceId) return null

  const close = () => {
    try {
      localStorage.setItem(seenKey(workspaceId), new Date().toISOString())
    } catch {
      /* ignore */
    }
    setOpen(false)
  }

  const role = state.status === 'signed-in' ? state.session.workspaces.find((w) => w.id === workspaceId)?.role : undefined
  const isOwner = role === 'owner'
  const hasDemo = (apps ?? []).some((a) => a.is_demo) || (integrations ?? []).some((i) => i.status === 'demo')
  const inserted = live.reduce((n, i) => n + (i.last_sync && !i.last_sync.is_demo ? i.last_sync.records_inserted : 0), 0)

  const removeDemo = async () => {
    setBusy(true)
    try {
      await api.clearDemo()
      invalidate()
      toast(o.removed)
      close()
      navigate('/')
    } catch (e) {
      toast((e as Error).message)
      setBusy(false)
    }
  }

  return (
    <Modal
      open
      onClose={close}
      title={o.title}
      size="md"
      footer={
        hasDemo && isOwner ? (
          <>
            <Button onClick={close} disabled={busy}>
              {o.keep}
            </Button>
            <Button variant="primary" onClick={removeDemo} loading={busy}>
              {o.removeDemo}
            </Button>
          </>
        ) : (
          <Button
            variant="primary"
            onClick={() => {
              close()
              navigate('/')
            }}
          >
            {o.open}
          </Button>
        )
      }
    >
      <div className="flex gap-4">
        <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent/10 text-accent">
          <PartyPopper className="h-5 w-5" aria-hidden />
        </div>
        <div className="space-y-2 text-[13px] leading-relaxed text-muted">
          <p>{o.body.replace('{providers}', live.map((i) => i.display_name).join(', '))}</p>
          {inserted > 0 && <p className="text-fg">{o.records.replace('{n}', formatNumber(inserted))}</p>}
          {hasDemo && <p>{isOwner ? o.demoLeft : `${o.demoLeft} ${o.memberNote}`}</p>}
        </div>
      </div>
    </Modal>
  )
}
