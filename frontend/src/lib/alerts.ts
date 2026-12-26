/**
 * Sound and desktop notifications for new activity (sign-ups, payments, …).
 *
 * The chime is synthesised with the Web Audio API, so there is no audio file to ship. Browsers
 * only allow audio after the person has interacted with the page, so the audio context is
 * unlocked on the first click or key press.
 */

let ctx: AudioContext | null = null

function audio(): AudioContext | null {
  if (typeof window === 'undefined') return null
  const Ctor = window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext
  if (!Ctor) return null
  ctx ??= new Ctor()
  return ctx
}

if (typeof window !== 'undefined') {
  const unlock = () => {
    void audio()?.resume()
    window.removeEventListener('pointerdown', unlock)
    window.removeEventListener('keydown', unlock)
  }
  window.addEventListener('pointerdown', unlock)
  window.addEventListener('keydown', unlock)
}

/** A short two-note chime. */
export function playChime(): void {
  const ac = audio()
  if (!ac) return
  void ac.resume()
  const start = ac.currentTime + 0.01
  for (const [i, freq] of [880, 1318.5].entries()) {
    const osc = ac.createOscillator()
    const gain = ac.createGain()
    const t = start + i * 0.14
    osc.type = 'sine'
    osc.frequency.value = freq
    gain.gain.setValueAtTime(0.0001, t)
    gain.gain.exponentialRampToValueAtTime(0.25, t + 0.02)
    gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.45)
    osc.connect(gain).connect(ac.destination)
    osc.start(t)
    osc.stop(t + 0.5)
  }
}

export type DesktopPermission = NotificationPermission | 'unsupported'

export function desktopPermission(): DesktopPermission {
  return typeof window !== 'undefined' && 'Notification' in window ? Notification.permission : 'unsupported'
}

export async function requestDesktop(): Promise<DesktopPermission> {
  if (desktopPermission() === 'unsupported') return 'unsupported'
  return Notification.requestPermission()
}

/** A system notification, shown only when the tab is not in front (the bell covers that case). */
export function showDesktop(title: string, body: string, onClick?: () => void): void {
  if (desktopPermission() !== 'granted' || document.visibilityState === 'visible') return
  try {
    const n = new Notification(title, { body, icon: '/favicon.svg', tag: `devpulse-${title}` })
    n.onclick = () => {
      window.focus()
      onClick?.()
      n.close()
    }
  } catch {
    // Some mobile browsers only allow notifications from a service worker.
  }
}
