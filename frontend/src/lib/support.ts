/**
 * Telegram support bot. The bot's username comes from VITE_TELEGRAM_BOT_USERNAME at build time
 * (without "@", e.g. devpulse_support_bot); it is never written in code. Empty or not a valid
 * Telegram username = no support link, and the "Telegram support" button is hidden.
 */
const USERNAME = /^[A-Za-z][A-Za-z0-9_]{3,31}$/

export function telegramSupportUrl(raw: string | undefined = import.meta.env.VITE_TELEGRAM_BOT_USERNAME): string | null {
  const name = raw?.trim().replace(/^@/, '') ?? ''
  return USERNAME.test(name) ? `https://t.me/${name}?start=devpulse` : null
}

export const TELEGRAM_SUPPORT_URL = telegramSupportUrl()

/** Opens the support chat in a new browser tab. */
export function openTelegramSupport(url: string | null = TELEGRAM_SUPPORT_URL): void {
  if (url) window.open(url, '_blank', 'noopener,noreferrer')
}
