import { useEffect, useState } from 'react'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import type { AuthProviders } from '@/lib/types'

function GoogleLogo() {
  return (
    <svg viewBox="0 0 18 18" className="h-4 w-4 shrink-0" aria-hidden>
      <path fill="#4285F4" d="M17.64 9.2c0-.64-.06-1.25-.16-1.84H9v3.48h4.84a4.14 4.14 0 0 1-1.8 2.72v2.26h2.92c1.7-1.57 2.68-3.88 2.68-6.62z" />
      <path fill="#34A853" d="M9 18c2.43 0 4.47-.8 5.96-2.18l-2.92-2.26c-.8.54-1.84.86-3.04.86-2.34 0-4.32-1.58-5.03-3.7H.96v2.33A9 9 0 0 0 9 18z" />
      <path fill="#FBBC05" d="M3.97 10.72a5.4 5.4 0 0 1 0-3.44V4.95H.96a9 9 0 0 0 0 8.1l3.01-2.33z" />
      <path fill="#EA4335" d="M9 3.58c1.32 0 2.5.45 3.44 1.35l2.58-2.59A9 9 0 0 0 .96 4.95l3.01 2.33C4.68 5.16 6.66 3.58 9 3.58z" />
    </svg>
  )
}

function AppleLogo() {
  return (
    <svg viewBox="0 0 24 24" className="h-4 w-4 shrink-0" fill="currentColor" aria-hidden>
      <path d="M12.152 6.896c-.948 0-2.415-1.078-3.96-1.04-2.04.027-3.91 1.183-4.961 3.014-2.117 3.675-.546 9.103 1.519 12.09 1.013 1.454 2.208 3.09 3.792 3.039 1.52-.065 2.09-.987 3.935-.987 1.831 0 2.35.987 3.96.948 1.637-.026 2.676-1.48 3.676-2.948 1.156-1.688 1.636-3.325 1.662-3.415-.039-.013-3.182-1.221-3.22-4.857-.026-3.04 2.48-4.494 2.597-4.559-1.429-2.09-3.623-2.324-4.39-2.376-2-.156-3.675 1.09-4.61 1.09zM15.53 3.83c.843-1.012 1.4-2.427 1.245-3.83-1.207.052-2.662.805-3.532 1.818-.78.896-1.454 2.338-1.273 3.714 1.338.104 2.715-.688 3.559-1.701" />
    </svg>
  )
}

const LINK =
  'flex h-9 w-full items-center justify-center gap-2.5 rounded-md border border-border-strong bg-surface-2 px-3 text-[13px] font-medium text-fg transition-colors hover:bg-surface-3'

/** "Continue with Google / Apple", only the ones the server has set up. Plain links: the whole page leaves. */
export function OAuthButtons() {
  const { t } = useT()
  const [available, setAvailable] = useState<AuthProviders | null>(null)

  useEffect(() => {
    let live = true
    // Without an answer the password form still works, so nothing is shown.
    api.auth.providers().then((p) => live && setAvailable(p), () => undefined)
    return () => {
      live = false
    }
  }, [])

  if (!available?.google && !available?.apple) return null
  return (
    <div className="mt-5 space-y-2">
      {available.google && (
        <a className={LINK} href="/api/auth/oauth/google/start">
          <GoogleLogo />
          {t('auth.continueGoogle')}
        </a>
      )}
      {available.apple && (
        <a className={LINK} href="/api/auth/oauth/apple/start">
          <AppleLogo />
          {t('auth.continueApple')}
        </a>
      )}
      <div className="flex items-center gap-3 pt-2 text-xs text-subtle">
        <span className="h-px flex-1 bg-border" />
        {t('auth.or')}
        <span className="h-px flex-1 bg-border" />
      </div>
    </div>
  )
}
