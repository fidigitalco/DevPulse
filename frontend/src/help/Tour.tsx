import { X } from 'lucide-react'
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { Button, IconButton } from '@/components/ui/Button'
import type { HelpUi, TourStep } from './types'

const GAP = 14
const EDGE = 12
const PAD = 6

function visible(target: string): HTMLElement | null {
  const all = document.querySelectorAll<HTMLElement>(`[data-tour="${CSS.escape(target)}"]`)
  for (const el of all) {
    const r = el.getBoundingClientRect()
    if (r.width > 0 && r.height > 0) return el
  }
  return null
}

/**
 * The visible element marked `data-tour="<target>"` (the sidebar exists twice: desktop and mobile drawer).
 * On a phone the sidebar is closed, so its steps point at the menu button instead.
 */
function findTarget(target: string | undefined): HTMLElement | null {
  if (!target) return null
  return visible(target) ?? (target.startsWith('nav.') ? visible('nav.menu') : null)
}

const clamp = (v: number, min: number, max: number) => Math.max(min, Math.min(v, Math.max(min, max)))

/**
 * Guided tour: dims the page, outlines one element per step and explains it in a small card.
 * Steps whose element is missing or hidden (e.g. the sidebar on a phone) are shown centred.
 * Keyboard: → / Enter next, ← back, Escape closes.
 */
export function Tour({ steps, ui, onClose }: { steps: TourStep[]; ui: HelpUi; onClose: () => void }) {
  const [index, setIndex] = useState(0)
  const [rect, setRect] = useState<DOMRect | null>(null)
  const [cardSize, setCardSize] = useState({ w: 340, h: 200 })
  const cardRef = useRef<HTMLDivElement>(null)
  const nextRef = useRef<HTMLButtonElement>(null)
  const titleId = useId()
  const bodyId = useId()
  const step = steps[index]
  const last = index === steps.length - 1

  // Find the step's element; it may appear a moment later (lazy pages), so retry for about a second.
  useEffect(() => {
    let tries = 0
    let timer = 0
    let el: HTMLElement | null = null
    const measure = () => setRect(el ? el.getBoundingClientRect() : null)
    const locate = () => {
      el = findTarget(step.target)
      if (el) {
        el.scrollIntoView({ block: 'nearest', inline: 'nearest' })
        measure()
      } else {
        setRect(null)
        if (step.target && tries++ < 10) timer = window.setTimeout(locate, 100)
      }
    }
    locate()
    window.addEventListener('resize', measure)
    window.addEventListener('scroll', measure, true)
    return () => {
      window.clearTimeout(timer)
      window.removeEventListener('resize', measure)
      window.removeEventListener('scroll', measure, true)
    }
  }, [step.target])

  useLayoutEffect(() => {
    const node = cardRef.current
    if (!node) return
    const { width, height } = node.getBoundingClientRect()
    if (Math.abs(width - cardSize.w) > 1 || Math.abs(height - cardSize.h) > 1) setCardSize({ w: width, h: height })
  }, [index, cardSize.w, cardSize.h])

  useEffect(() => {
    nextRef.current?.focus()
  }, [index])

  const next = useCallback(() => (last ? onClose() : setIndex((i) => i + 1)), [last, onClose])
  const back = useCallback(() => setIndex((i) => Math.max(0, i - 1)), [])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
      else if (e.key === 'ArrowRight') next()
      else if (e.key === 'ArrowLeft') back()
      else if (e.key === 'Tab') {
        // Keep focus inside the card.
        const els = Array.from(cardRef.current?.querySelectorAll<HTMLElement>('button') ?? [])
        if (!els.length) return
        const [a, b] = [els[0], els[els.length - 1]]
        if (e.shiftKey && document.activeElement === a) {
          e.preventDefault()
          b.focus()
        } else if (!e.shiftKey && document.activeElement === b) {
          e.preventDefault()
          a.focus()
        }
      }
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [next, back, onClose])

  const vw = window.innerWidth
  const vh = window.innerHeight
  let pos: { left: number; top: number }
  if (vw < 640) {
    // Phones: the card sits at the bottom, clear of the home bar; the ring still marks the target.
    const underTarget = rect && rect.bottom > vh - cardSize.h - 56
    pos = { left: (vw - cardSize.w) / 2, top: underTarget ? EDGE + 44 : vh - cardSize.h - 40 }
  } else if (!rect) {
    pos = { left: (vw - cardSize.w) / 2, top: (vh - cardSize.h) / 2 }
  } else if (rect.right + GAP + cardSize.w <= vw - EDGE) {
    pos = { left: rect.right + GAP, top: clamp(rect.top, EDGE, vh - cardSize.h - EDGE) }
  } else if (rect.left - GAP - cardSize.w >= EDGE) {
    pos = { left: rect.left - GAP - cardSize.w, top: clamp(rect.top, EDGE, vh - cardSize.h - EDGE) }
  } else {
    const below = rect.bottom + GAP
    const top = below + cardSize.h <= vh - EDGE ? below : rect.top - GAP - cardSize.h
    pos = { left: clamp(rect.right - cardSize.w, EDGE, vw - cardSize.w - EDGE), top: clamp(top, EDGE, vh - cardSize.h - EDGE) }
  }

  return createPortal(
    <div className="fixed inset-0 z-[80]">
      {/* Blocks clicks on the page underneath while the tour is open. */}
      <div className={rect ? 'absolute inset-0' : 'absolute inset-0 bg-black/60'} onClick={onClose} aria-hidden />
      {rect && (
        <div
          aria-hidden
          className="pointer-events-none absolute rounded-lg ring-2 ring-accent transition-all duration-200"
          style={{
            left: rect.left - PAD,
            top: rect.top - PAD,
            width: rect.width + PAD * 2,
            height: rect.height + PAD * 2,
            boxShadow: '0 0 0 9999px rgba(0, 0, 0, 0.6)',
          }}
        />
      )}
      <div
        ref={cardRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        aria-describedby={bodyId}
        className="absolute w-[min(300px,calc(100vw-32px))] animate-fade-in rounded-lg border border-border-strong bg-surface p-3 shadow-2xl shadow-black/40 sm:w-[min(340px,calc(100vw-24px))] sm:p-4"
        style={{ left: pos.left, top: pos.top }}
      >
        <div className="flex items-start justify-between gap-3">
          <h2 id={titleId} className="text-[13px] font-semibold text-fg sm:text-[14px]">
            {step.title}
          </h2>
          <IconButton label={ui.tourSkip} onClick={onClose} className="-me-2 -mt-1.5 h-7 w-7">
            <X className="h-3.5 w-3.5" aria-hidden />
          </IconButton>
        </div>
        <p id={bodyId} className="mt-1 text-xs leading-relaxed text-muted sm:mt-1.5 sm:text-[13px]">
          {step.body}
        </p>
        <div className="mt-4 flex items-center justify-between gap-2">
          <div className="flex items-center gap-1" aria-label={ui.tourStepOf.replace('{n}', String(index + 1)).replace('{total}', String(steps.length))}>
            {steps.map((s, i) => (
              <span key={s.title} aria-hidden className={i === index ? 'h-1.5 w-4 rounded-full bg-accent' : 'h-1.5 w-1.5 rounded-full bg-surface-3'} />
            ))}
          </div>
          <div className="flex items-center gap-2">
            {index > 0 ? (
              <Button size="sm" variant="ghost" onClick={back}>
                {ui.tourBack}
              </Button>
            ) : (
              <Button size="sm" variant="ghost" onClick={onClose}>
                {ui.tourSkip}
              </Button>
            )}
            <Button ref={nextRef} size="sm" variant="primary" onClick={next}>
              {last ? ui.tourDone : ui.tourNext}
            </Button>
          </div>
        </div>
      </div>
    </div>,
    document.body,
  )
}
