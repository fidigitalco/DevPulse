import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { useHelpContent } from '.'
import { Tour } from './Tour'

interface HelpState {
  /** Opens the dashboard and starts the guided tour. */
  startTour: () => void
}

const Ctx = createContext<HelpState | null>(null)

const seenKey = (userId: number) => `devpulse.tour.v1.${userId}`

function hasSeen(userId: number) {
  try {
    return localStorage.getItem(seenKey(userId)) !== null
  } catch {
    return true // storage blocked: do not show the tour on every visit
  }
}

function markSeen(userId: number) {
  try {
    localStorage.setItem(seenKey(userId), new Date().toISOString())
  } catch {
    /* ignore */
  }
}

/** Guided tour state. The tour opens by itself once per user, on the first visit after sign-in. */
export function HelpProvider({ userId, children }: { userId: number; children: ReactNode }) {
  const [open, setOpen] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const content = useHelpContent()

  const startTour = useCallback(() => {
    if (location.pathname !== '/') navigate('/')
    setOpen(true)
  }, [location.pathname, navigate])

  useEffect(() => {
    if (hasSeen(userId) || location.pathname === '/help') return
    const timer = window.setTimeout(() => setOpen(true), 700)
    return () => window.clearTimeout(timer)
    // Only on the first render for this user.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [userId])

  const close = useCallback(() => {
    markSeen(userId)
    setOpen(false)
  }, [userId])

  const value = useMemo(() => ({ startTour }), [startTour])

  return (
    <Ctx.Provider value={value}>
      {children}
      {open && <Tour steps={content.tour} ui={content.ui} onClose={close} />}
    </Ctx.Provider>
  )
}

// eslint-disable-next-line react-refresh/only-export-components
export function useHelp() {
  const v = useContext(Ctx)
  if (!v) throw new Error('useHelp must be used inside HelpProvider')
  return v
}
