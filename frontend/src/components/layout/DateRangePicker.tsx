import { clsx } from 'clsx'
import { CalendarDays, Check, ChevronDown, Lock } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { Input } from '@/components/ui/Field'
import { Popover } from '@/components/ui/Popover'
import { useFilters } from '@/context/FiltersContext'
import { formatRange, toIsoDate } from '@/lib/format'
import { useT } from '@/i18n/I18nProvider'
import type { MessageKey } from '@/i18n/locales/en'
import { isLockedPreset, MAX_RANGE_DAYS, oldestDay, PRESETS, resolveRange } from '@/lib/period'

export function DateRangePicker() {
  const { preset, start, end, setPreset, setCustomRange, historyDays } = useFilters()
  const [range0, range1] = resolveRange(preset, start, end)
  const { t } = useT()
  const navigate = useNavigate()

  return (
    <Popover
      align="right"
      className="w-[min(300px,calc(100vw-2rem))]"
      trigger={({ open, toggle }) => (
        <button
          type="button"
          onClick={toggle}
          aria-expanded={open}
          aria-haspopup="dialog"
          className="inline-flex h-8 items-center gap-2 rounded-md border border-border-strong bg-surface-2 px-2.5 text-[13px] text-fg hover:bg-surface-3"
        >
          <CalendarDays className="h-3.5 w-3.5 text-subtle" aria-hidden />
          <span className="font-medium">{t(`preset.${preset}` as MessageKey)}</span>
          <span className="hidden text-subtle sm:inline">{formatRange(range0, range1)}</span>
          <ChevronDown className="h-3.5 w-3.5 text-subtle" aria-hidden />
        </button>
      )}
    >
      {(close) => (
        <div role="dialog" aria-label={t('filter.selectRange')} className="p-1.5">
          <ul className="space-y-px">
            {PRESETS.map((p) => {
              const locked = isLockedPreset(p.value, '', historyDays)
              return (
              <li key={p.value}>
                <button
                  type="button"
                  onClick={() => {
                    if (locked) navigate('/billing')
                    else setPreset(p.value)
                    close()
                  }}
                  className={clsx(
                    'flex w-full items-center justify-between rounded px-2.5 py-1.5 text-start text-[13px] hover:bg-surface-2',
                    preset === p.value ? 'text-fg' : 'text-muted',
                  )}
                >
                  {t(`preset.${p.value}` as MessageKey)}
                  {preset === p.value && <Check className="h-3.5 w-3.5 text-accent" aria-hidden />}
                  {locked && (
                    <span className="inline-flex items-center gap-1 text-2xs text-subtle">
                      <Lock className="h-3 w-3" aria-hidden /> Pro
                    </span>
                  )}
                </button>
              </li>
              )
            })}
          </ul>
          <CustomRange
            initialStart={range0}
            initialEnd={range1}
            active={preset === 'custom'}
            min={historyDays === null ? undefined : oldestDay(historyDays)}
            onApply={(s, e) => {
              setCustomRange(s, e)
              close()
            }}
          />
        </div>
      )}
    </Popover>
  )
}

function CustomRange({
  initialStart,
  initialEnd,
  active,
  min,
  onApply,
}: {
  initialStart: string
  initialEnd: string
  active: boolean
  /** First day the plan shows. */
  min?: string
  onApply: (s: string, e: string) => void
}) {
  const [s, setS] = useState(initialStart)
  const [e, setE] = useState(initialEnd)
  const { t } = useT()
  const today = toIsoDate(new Date())
  let error: string | null = null
  if (!s || !e) error = t('range.errBoth')
  else if (s > today || e > today) error = t('range.errFuture')
  else if (s > e) error = t('range.errOrder')
  else if (min && s < min) error = t('range.errPlan')
  else if ((new Date(e).getTime() - new Date(s).getTime()) / 86_400_000 + 1 > MAX_RANGE_DAYS)
    error = t('range.errMax', { days: MAX_RANGE_DAYS })

  return (
    <div className="mt-1.5 border-t border-border px-1.5 pb-1 pt-2.5">
      <div className="mb-2 flex items-center justify-between text-xs font-medium text-muted">
        {t('preset.custom')} {active && <Check className="h-3.5 w-3.5 text-accent" aria-hidden />}
      </div>
      <div className="grid grid-cols-2 gap-2">
        <label className="space-y-1 text-2xs text-subtle">
          {t('range.start')}
          <Input type="date" value={s} min={min} max={today} onChange={(ev) => setS(ev.target.value)} className="h-7 px-2 text-xs" />
        </label>
        <label className="space-y-1 text-2xs text-subtle">
          {t('range.end')}
          <Input type="date" value={e} min={min} max={today} onChange={(ev) => setE(ev.target.value)} className="h-7 px-2 text-xs" />
        </label>
      </div>
      {error && s && e && <p className="mt-1.5 text-2xs text-neg">{error}</p>}
      <Button variant="primary" size="sm" className="mt-2.5 w-full" disabled={!!error} onClick={() => onApply(s, e)}>
        {t('range.apply')}
      </Button>
    </div>
  )
}
