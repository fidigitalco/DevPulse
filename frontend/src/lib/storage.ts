/**
 * DevPulse authenticates with an HttpOnly session cookie and never needs a token in script-readable
 * storage. Remove anything token-shaped (JWTs, "token"/"auth" keys) left by older builds or other
 * code on this origin, so a cross-site scripting bug could not read it.
 */
const JWT = /^(Bearer\s+)?eyJ[\w-]+\.[\w-]+\.[\w-]*$/
const TOKEN_KEY = /(^|[._-])(token|jwt|access|refresh|auth|session)([._-]|$)/i

export function purgeStoredTokens(): void {
  for (const store of [safe(() => window.localStorage), safe(() => window.sessionStorage)]) {
    if (!store) continue
    try {
      for (let i = store.length - 1; i >= 0; i--) {
        const key = store.key(i)
        if (!key) continue
        const value = store.getItem(key) ?? ''
        if (JWT.test(value.trim()) || (TOKEN_KEY.test(key) && !key.startsWith('devpulse.'))) store.removeItem(key)
      }
    } catch {
      /* storage blocked: nothing to clean */
    }
  }
}

function safe<T>(get: () => T): T | undefined {
  try {
    return get()
  } catch {
    return undefined
  }
}
