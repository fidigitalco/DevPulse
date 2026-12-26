import { useState, type FormEvent } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { LanguageSelect } from '@/components/LanguageSelect'
import { Logo } from '@/components/layout/Sidebar'
import { OAuthButtons } from '@/components/OAuthButtons'
import { Button } from '@/components/ui/Button'
import { Field, Input } from '@/components/ui/Field'
import { useAuth } from '@/context/AuthContext'
import { useT } from '@/i18n/I18nProvider'
import type { MessageKey } from '@/i18n/locales/en'
import { ApiError } from '@/lib/api'
import { PASSWORD_MIN_LENGTH } from '@/lib/types'

type Mode = 'login' | 'register'

function errorKey(e: unknown, mode: Mode): MessageKey | null {
  if (!(e instanceof ApiError)) return null
  if (e.status === 0) return 'common.unreachable'
  if (e.status === 401) return 'auth.invalid'
  if (e.status === 429) return 'auth.tooMany'
  if (mode === 'register' && e.status === 409) return 'auth.emailTaken'
  if (mode === 'register' && e.status === 403) return 'auth.registrationClosed'
  return null
}

/** Why a Google or Apple sign-in came back without a session (?oauth_error=…). Cancelling needs no message. */
function oauthErrorKey(code: string | null): MessageKey | null {
  if (!code || code === 'cancelled') return null
  if (code === 'closed') return 'auth.registrationClosed'
  if (code === 'unverified') return 'auth.oauthUnverified'
  if (code === 'disabled') return 'auth.oauthDisabled'
  return 'auth.oauthFailed'
}

/** Sign-in and registration: one centred card, built from the existing form components. */
export default function AuthPage({ mode }: { mode: Mode }) {
  const { signIn, register, state } = useAuth()
  const { t } = useT()
  const [name, setName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [busy, setBusy] = useState(false)
  const [search] = useSearchParams()
  const oauthError = oauthErrorKey(search.get('oauth_error'))
  const [error, setError] = useState<string | null>(() => (oauthError ? t(oauthError) : null))

  const isRegister = mode === 'register'
  const startupError = state.status === 'signed-out' ? state.error : undefined
  const tooShort = isRegister && password.length > 0 && password.length < PASSWORD_MIN_LENGTH

  async function onSubmit(e: FormEvent) {
    e.preventDefault()
    if (busy || tooShort) return
    setBusy(true)
    setError(null)
    try {
      if (isRegister) await register(name.trim(), email.trim(), password)
      else await signIn(email.trim(), password)
    } catch (err) {
      const key = errorKey(err, mode)
      setError(key ? t(key) : (err as Error).message)
      setBusy(false)
    }
  }

  return (
    <main className="relative flex min-h-screen items-center justify-center bg-bg px-4 py-10">
      <div className="absolute end-4 top-4 pt-[env(safe-area-inset-top)]">
        <LanguageSelect />
      </div>
      <div className="w-full max-w-sm">
        <div className="mb-6 flex justify-center">
          <Link to="/" aria-label="DevPulse">
            <Logo />
          </Link>
        </div>
        <div className="rounded-lg border border-border bg-surface p-6 shadow-sm">
          <h1 className="text-[15px] font-semibold text-fg">{t(isRegister ? 'auth.registerTitle' : 'auth.signInTitle')}</h1>
          <p className="mt-1 text-xs leading-relaxed text-subtle">
            {t(isRegister ? 'auth.registerSubtitle' : 'auth.signInSubtitle')}
          </p>

          <OAuthButtons />
          <form className="mt-5 space-y-4" onSubmit={onSubmit}>
            {isRegister && (
              <Field label={t('auth.name')} htmlFor="auth-name">
                <Input
                  id="auth-name"
                  autoComplete="name"
                  required
                  maxLength={120}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
              </Field>
            )}
            <Field label={t('auth.email')} htmlFor="auth-email">
              <Input
                id="auth-email"
                type="email"
                autoComplete="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
            </Field>
            <Field
              label={t('auth.password')}
              htmlFor="auth-password"
              hint={isRegister ? t('auth.passwordHint', { min: PASSWORD_MIN_LENGTH }) : undefined}
              error={tooShort ? t('auth.passwordHint', { min: PASSWORD_MIN_LENGTH }) : null}
            >
              <Input
                id="auth-password"
                type="password"
                autoComplete={isRegister ? 'new-password' : 'current-password'}
                required
                minLength={isRegister ? PASSWORD_MIN_LENGTH : undefined}
                maxLength={128}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </Field>

            {!isRegister && (
              <p className="-mt-2 text-end text-xs">
                <Link className="text-accent hover:underline" to="/forgot-password">
                  {t('auth.forgot')}
                </Link>
              </p>
            )}

            {(error || startupError) && (
              <p role="alert" className="rounded-md border border-neg/30 bg-neg/10 px-3 py-2 text-xs text-neg">
                {error ??
                  (startupError instanceof ApiError && startupError.status === 0
                    ? t('common.unreachable')
                    : startupError?.message)}
              </p>
            )}

            <Button type="submit" variant="primary" className="w-full" loading={busy} disabled={tooShort}>
              {t(isRegister ? 'auth.register' : 'auth.signIn')}
            </Button>
          </form>
        </div>
        <p className="mt-4 text-center text-xs text-subtle">
          {t(isRegister ? 'auth.haveAccount' : 'auth.noAccount')}{' '}
          <Link className="font-medium text-accent hover:underline" to={isRegister ? '/login' : '/register'}>
            {t(isRegister ? 'auth.signIn' : 'auth.register')}
          </Link>
        </p>
      </div>
    </main>
  )
}
