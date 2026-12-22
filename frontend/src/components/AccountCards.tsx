import { Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { useAuth } from '@/context/AuthContext'
import { useToast } from '@/context/ToastContext'
import { useT } from '@/i18n/I18nProvider'
import { api, ApiError } from '@/lib/api'
import { PASSWORD_MIN_LENGTH } from '@/lib/types'

function usePasswordError() {
  const { t } = useT()
  return (e: unknown) => {
    if (e instanceof ApiError && e.status === 403) return t('auth.wrongCurrent')
    if (e instanceof ApiError && e.status === 429) return t('auth.tooMany')
    return (e as Error).message
  }
}

export function ChangePasswordCard() {
  const { t } = useT()
  const toast = useToast()
  const explain = usePasswordError()
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const short = next.length > 0 && next.length < PASSWORD_MIN_LENGTH

  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy || short || !current || !next) return
    setBusy(true)
    setError(null)
    try {
      await api.auth.changePassword(current, next)
      setCurrent('')
      setNext('')
      toast(t('auth.passwordChanged'))
    } catch (err) {
      setError(explain(err))
    } finally {
      setBusy(false)
    }
  }

  return (
    <Card>
      <CardHeader title={t('auth.changePassword')} description={t('auth.changePasswordDesc')} />
      <form onSubmit={submit}>
        <div className="grid gap-4 p-4 sm:grid-cols-2">
          <Field label={t('auth.currentPassword')} htmlFor="pw-current" error={error}>
            <Input id="pw-current" type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
          </Field>
          <Field
            label={t('auth.newPassword')}
            htmlFor="pw-new"
            hint={t('auth.passwordHint', { min: PASSWORD_MIN_LENGTH })}
            error={short ? t('auth.passwordHint', { min: PASSWORD_MIN_LENGTH }) : null}
          >
            <Input id="pw-new" type="password" autoComplete="new-password" maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} />
          </Field>
        </div>
        <div className="flex justify-end border-t border-border px-4 py-3">
          <Button type="submit" variant="primary" loading={busy} disabled={!current || !next || short}>
            {t('auth.changePassword')}
          </Button>
        </div>
      </form>
    </Card>
  )
}

export function DeleteAccountCard() {
  const { t } = useT()
  const { signOut } = useAuth()
  const explain = usePasswordError()
  const [open, setOpen] = useState(false)
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const close = () => {
    setOpen(false)
    setPassword('')
    setError(null)
  }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!password || busy) return
    setBusy(true)
    setError(null)
    try {
      await api.auth.deleteAccount(password)
      await signOut()
    } catch (err) {
      setError(explain(err))
      setBusy(false)
    }
  }
  return (
    <Card>
      <CardHeader title={t('auth.deleteAccount')} description={t('auth.deleteAccountDesc')} />
      <div className="flex justify-end p-4">
        <Button variant="danger" icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />} onClick={() => setOpen(true)}>
          {t('auth.deleteAccount')}
        </Button>
      </div>
      <Modal
        open={open}
        onClose={close}
        size="sm"
        title={t('auth.deleteAccountTitle')}
        footer={
          <>
            <Button onClick={close}>{t('common.cancel')}</Button>
            <Button variant="danger" type="submit" form="delete-account" loading={busy} disabled={!password}>
              {t('common.delete')}
            </Button>
          </>
        }
      >
        <form id="delete-account" onSubmit={submit} className="space-y-4">
          <p className="text-[13px] leading-relaxed text-muted">{t('auth.deleteAccountBody')}</p>
          <Field label={t('auth.currentPassword')} htmlFor="pw-delete" error={error}>
            <Input
              id="pw-delete"
              type="password"
              autoComplete="current-password"
              data-autofocus
              value={password}
              onChange={(e) => setPassword(e.target.value)}
            />
          </Field>
        </form>
      </Modal>
    </Card>
  )
}
