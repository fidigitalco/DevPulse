import { Ban, Bell, Crown, Lock, Trash2, Unlock } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { useToast } from '@/context/ToastContext'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatDate } from '@/lib/format'
import type { AppProfile, AppUserProfile, UserActionName } from '@/lib/types'

const GRANTS: { days: number | null; key: 'users.grant7' | 'users.grant30' | 'users.grant90' | 'users.grant365' | 'users.grantForever' }[] = [
  { days: 7, key: 'users.grant7' },
  { days: 30, key: 'users.grant30' },
  { days: 90, key: 'users.grant90' },
  { days: 365, key: 'users.grant365' },
  { days: null, key: 'users.grantForever' },
]

type Confirm = 'block' | 'unblock' | 'delete' | null

/**
 * What the app's admin can do to this account, carried out by the app's own backend through
 * app actions: manual Pro, a notification to this person, block / unblock, delete.
 */
export function UserAdminActions({
  user,
  live,
  onChanged,
  onDeleted,
}: {
  user: AppUserProfile
  /** The app's own profile of the account: says which actions it allows (none for its staff). */
  live?: AppProfile
  onChanged: () => void
  onDeleted: () => void
}) {
  const { t } = useT()
  const toast = useToast()
  const [busy, setBusy] = useState<string | null>(null)
  const [confirm, setConfirm] = useState<Confirm>(null)
  const [notify, setNotify] = useState(false)

  if (user.is_demo) return null
  if (!user.actions_available) {
    return (
      <section className="rounded-md border border-border bg-surface-2/50 p-3 text-xs leading-relaxed text-muted">
        <h3 className="mb-1 flex items-center gap-1.5 text-[13px] font-medium text-fg">
          <Lock className="h-3.5 w-3.5 text-subtle" aria-hidden />
          {t('users.actionsOffTitle')}
        </h3>
        <p>{t('users.actionsOffBody')}</p>
        <Link to={`/applications/${user.application_id}#actions`} className="mt-1.5 inline-block font-medium text-accent hover:underline">
          {t('users.actionsSetup')}
        </Link>
      </section>
    )
  }

  const act = async (action: UserActionName, params: Record<string, unknown> = {}, key: string = action) => {
    setBusy(key)
    try {
      const r = await api.userAction(user.id, action, params)
      toast(t(`users.done.${action}`))
      if (r.deleted) onDeleted()
      else onChanged()
    } catch (e) {
      toast((e as Error).message, 'error')
      throw e
    } finally {
      setBusy(null)
    }
  }

  const allowed = { premium: true, block: true, delete: true, message: true, ...live?.actions }
  if (live?.staff) {
    return <p className="border-t border-border pt-4 text-xs text-subtle">{t('users.staffAccount')}</p>
  }
  // The app's word on the manual grant wins over DevPulse's copy of it.
  const grant = live?.grant ? live.grant.active : user.premium && user.premium_source === 'grant'
  const until = live?.grant ? live.grant.until : user.premium_until
  const grantState = !grant ? t('users.grantNone') : until ? t('users.grantUntil', { date: formatDate(until, true) }) : t('users.grantForeverState')

  return (
    <section className="space-y-3 border-t border-border pt-4">
      {allowed.premium && (
      <div className="rounded-md border border-border p-3">
        <div className="mb-2 flex flex-wrap items-center gap-2">
          <h3 className="flex items-center gap-1.5 text-[13px] font-medium text-fg">
            <Crown className="h-3.5 w-3.5 text-accent" aria-hidden />
            {t('users.manualPro')}
          </h3>
          <Badge tone={grant ? 'accent' : 'neutral'}>{grantState}</Badge>
          {grant && (
            <Button size="sm" className="ms-auto" loading={busy === 'revoke'} disabled={!!busy} onClick={() => void act('revoke_premium', {}, 'revoke').catch(() => undefined)}>
              {t('users.revokePro')}
            </Button>
          )}
        </div>
        <div className="flex flex-wrap gap-1.5">
          {GRANTS.map((g) => (
            <Button
              key={g.key}
              size="sm"
              loading={busy === `grant-${g.days}`}
              disabled={!!busy}
              onClick={() => void act('grant_premium', { days: g.days }, `grant-${g.days}`).catch(() => undefined)}
            >
              {t(g.key)}
            </Button>
          ))}
        </div>
        <p className="mt-2 text-2xs text-subtle">{t('users.grantNote')}</p>
      </div>
      )}

      <div className="flex flex-wrap justify-end gap-2">
        {allowed.message && (
          <Button size="sm" icon={<Bell className="h-3.5 w-3.5" aria-hidden />} disabled={!!busy} onClick={() => setNotify(true)}>
            {t('users.sendNotification')}
          </Button>
        )}
        {!allowed.block ? null : user.blocked ? (
          <Button size="sm" icon={<Unlock className="h-3.5 w-3.5" aria-hidden />} disabled={!!busy} onClick={() => setConfirm('unblock')}>
            {t('users.unblock')}
          </Button>
        ) : (
          <Button size="sm" icon={<Ban className="h-3.5 w-3.5" aria-hidden />} disabled={!!busy} onClick={() => setConfirm('block')}>
            {t('users.block')}
          </Button>
        )}
        {allowed.delete && (
          <Button size="sm" variant="danger" icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />} disabled={!!busy} onClick={() => setConfirm('delete')}>
            {t('users.deleteAccount')}
          </Button>
        )}
      </div>

      <ConfirmDialog
        open={confirm !== null}
        onClose={() => setConfirm(null)}
        danger={confirm === 'delete'}
        title={confirm ? t(`users.confirm.${confirm}`) : ''}
        description={
          <>
            <strong className="text-fg">{user.name || user.email || user.external_id}</strong>
            {user.email && user.name ? ` (${user.email})` : ''}
            {confirm === 'delete' ? ` — ${t('users.confirm.deleteNote')}` : ''}
            {confirm === 'block' ? ` — ${t('users.confirm.blockNote')}` : ''}
          </>
        }
        confirmLabel={confirm ? t(`users.confirmBtn.${confirm}`) : ''}
        onConfirm={async () => {
          if (!confirm) return
          await act(confirm)
          setConfirm(null)
        }}
      />
      <NotifyModal open={notify} user={user} onClose={() => setNotify(false)} onSend={(title, body) => act('notify', { title, body })} />
    </section>
  )
}

function NotifyModal({
  open,
  user,
  onClose,
  onSend,
}: {
  open: boolean
  user: AppUserProfile
  onClose: () => void
  onSend: (title: string, body: string) => Promise<void>
}) {
  const { t } = useT()
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [busy, setBusy] = useState(false)
  const close = () => {
    setTitle('')
    setBody('')
    onClose()
  }
  const send = async () => {
    setBusy(true)
    try {
      await onSend(title.trim(), body.trim())
      close()
    } catch {
      /* the toast says why */
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open={open}
      onClose={close}
      title={t('users.notifyTitle', { name: user.name || user.email || user.external_id })}
      description={user.email || undefined}
      footer={
        <>
          <Button onClick={close}>{t('common.cancel')}</Button>
          <Button variant="primary" loading={busy} disabled={!title.trim() || !body.trim()} onClick={() => void send()}>
            {t('users.notifySend')}
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <Field label={t('push.titleField')} htmlFor="notify-title">
          <Input id="notify-title" maxLength={100} value={title} onChange={(e) => setTitle(e.target.value)} />
        </Field>
        <Field label={t('push.bodyField')} htmlFor="notify-body" hint={`${body.length}/500`}>
          <textarea
            id="notify-body"
            maxLength={500}
            rows={4}
            value={body}
            onChange={(e) => setBody(e.target.value)}
            className="w-full rounded-md border border-border bg-surface-2 px-3 py-2 text-[13px] text-fg focus:border-accent focus:outline-none"
          />
        </Field>
      </div>
    </Modal>
  )
}
