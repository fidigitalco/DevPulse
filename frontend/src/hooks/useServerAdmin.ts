import { useAuth } from '@/context/AuthContext'

/** True for the server operator (superadmin). Server configuration (env variables, backend/.env)
 * is shown only to them; app owners using a hosted DevPulse cannot change it anyway. */
export function useServerAdmin(): boolean {
  const { state } = useAuth()
  return state.status === 'signed-in' && !!state.session.user.is_superadmin
}

/** Help text that is about configuring the server rather than using the app. */
export function isServerSetup(text: string): boolean {
  return /backend\/\.env|frontend\/\.env|\bSMTP_|BILLING_STRIPE|INSIGHTS_PROVIDER|ANTHROPIC_API_KEY|VITE_/.test(text)
}
