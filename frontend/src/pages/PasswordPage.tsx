import { useEffect, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Logo } from '@/components/layout/Sidebar'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Field'
import { useAuth } from '@/context/AuthContext'
import { useT } from '@/i18n/I18nProvider'
import { api, ApiError } from '@/lib/api'
import { PASSWORD_MIN_LENGTH } from '@/lib/types'

type Mode = 'forgot-password' | 'reset-password' | 'verify-email'

/** The token is in the fragment, so it reaches neither server logs nor the Referer header. */
function takeToken(): string {
  return new URLSearchParams(window.location.hash.slice(1)).get('token') ?? ''
}

/** Pages reached from e-mail links, and the form that asks for one. */
export default function PasswordPage({ mode }: { mode: Mode }) {
  if (mode === 'forgot-password') return <Forgot />
  if (mode === 'reset-password') return <Reset />
  return <Verify />
}

function Shell({ title, body, children }: { title: string; body?: ReactNode; children?: ReactNode }) {
  const { state } = useAuth()
  const { t } = useT()
  const signedIn = state.status === 'signed-in'
  return (
    <main className="flex min-h-screen items-center justify-center bg-bg px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-6 flex justify-center">
          <Link to="/" aria-label="DevPulse">
            <Logo />
          </Link>
        </div>
        <div className="rounded-lg border border-border bg-surface p-6 shadow-sm">
          <h1 className="text-[15px] font-semibold text-fg">{title}</h1>
          {body && <p className="mt-1 text-xs leading-relaxed text-subtle">{body}</p>}
          {children}
        </div>
        <p className="mt-4 text-center text-xs">
          <Link className="font-medium text-accent hover:underline" to={signedIn ? '/' : '/login'}>
            {t(signedIn ? 'nav.dashboard' : 'auth.backToSignIn')}
          </Link>
        </p>
      </div>
    </main>
  )
}

const Problem = ({ children }: { children: ReactNode }) => (
  <p role="alert" className="mt-4 rounded-md border border-neg/30 bg-neg/10 px-3 py-2 text-xs text-neg">
    {children}
  </p>
)

function Forgot() {
  const { t } = useT()
  const [email, setEmail] = useState('')
  const [busy, setBusy] = useState(false)
  const [sent, setSent] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await api.auth.forgotPassword(email.trim())
      setSent(true)
    } catch (err) {
      const status = err instanceof ApiError ? err.status : -1
      setError(
        status === 409 ? t('auth.noMail') : status === 429 ? t('auth.tooManyMails') : status === 0 ? t('common.unreachable') : (err as Error).message,
      )
    } finally {
      setBusy(false)
    }
  }
  if (sent) return <Shell title={t('auth.checkMail')} body={t('auth.checkMailBody', { email: email.trim() })} />
  return (
    <Shell title={t('auth.forgotTitle')} body={t('auth.forgotBody')}>
      <form className="mt-5 space-y-4" onSubmit={submit}>
        <Field label={t('auth.email')} htmlFor="forgot-email">
          <Input id="forgot-email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
        {error && <Problem>{error}</Problem>}
        <Button type="submit" variant="primary" className="w-full" loading={busy}>
          {t('auth.sendLink')}
        </Button>
      </form>
    </Shell>
  )
}

function Reset() {
  const { t } = useT()
  const { state, refresh } = useAuth()
  const [token] = useState(takeToken)
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const short = password.length > 0 && password.length < PASSWORD_MIN_LENGTH
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (short) return
    setBusy(true)
    setError(null)
    try {
      await api.auth.resetPassword(token, password)
      window.history.replaceState(null, '', window.location.pathname)
      setDone(true)
      if (state.status === 'signed-in') void refresh() // every session was closed
    } catch (err) {
      setError(err instanceof ApiError && err.status === 400 ? t('auth.linkInvalid') : (err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  if (done) return <Shell title={t('auth.passwordChanged')} body={t('auth.resetDone')} />
  if (!token) return <Shell title={t('auth.resetTitle')}><Problem>{t('auth.linkInvalid')}</Problem></Shell>
  return (
    <Shell title={t('auth.resetTitle')} body={t('auth.resetBody')}>
      <form className="mt-5 space-y-4" onSubmit={submit}>
        <Field
          label={t('auth.newPassword')}
          htmlFor="reset-password"
          hint={t('auth.passwordHint', { min: PASSWORD_MIN_LENGTH })}
          error={short ? t('auth.passwordHint', { min: PASSWORD_MIN_LENGTH }) : null}
        >
          <Input
            id="reset-password"
            type="password"
            autoComplete="new-password"
            required
            minLength={PASSWORD_MIN_LENGTH}
            maxLength={128}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </Field>
        {error && <Problem>{error}</Problem>}
        <Button type="submit" variant="primary" className="w-full" loading={busy} disabled={short}>
          {t('auth.setPassword')}
        </Button>
      </form>
    </Shell>
  )
}

function Verify() {
  const { t } = useT()
  const { refresh } = useAuth()
  const [state, setState] = useState<'busy' | 'ok' | 'bad'>('busy')
  const started = useRef(false)
  useEffect(() => {
    if (started.current) return // a link works once; StrictMode runs effects twice
    started.current = true
    api.auth
      .verifyEmail(takeToken() || '-')
      .then(() => {
        window.history.replaceState(null, '', window.location.pathname)
        setState('ok')
        void refresh()
      })
      .catch(() => setState('bad'))
  }, [refresh])
  if (state === 'busy') return <Shell title={t('auth.verifying')} />
  if (state === 'ok') return <Shell title={t('set.verified')} />
  return (
    <Shell title={t('auth.verifyFailed')}>
      <Problem>{t('auth.verifyInvalid')}</Problem>
    </Shell>
  )
}
