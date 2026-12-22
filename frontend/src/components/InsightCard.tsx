import { clsx } from 'clsx'
import { AlertTriangle, ArrowRight, Info, Sparkles, TrendingDown, TrendingUp } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useT } from '@/i18n/I18nProvider'
import { useInsightText } from '@/i18n/labels'
import type { Insight } from '@/lib/types'

const META = {
  positive: { icon: TrendingUp, cls: 'text-pos bg-pos/10 border-pos/25', label: 'sev.positive' },
  negative: { icon: TrendingDown, cls: 'text-neg bg-neg/10 border-neg/25', label: 'sev.negative' },
  warning: { icon: AlertTriangle, cls: 'text-warn bg-warn/10 border-warn/25', label: 'sev.warning' },
  neutral: { icon: Info, cls: 'text-info bg-info/10 border-info/25', label: 'sev.neutral' },
} as const

export function InsightCard({ insight, compact = false }: { insight: Insight; compact?: boolean }) {
  const m = META[insight.severity]
  const { t } = useT()
  const text = useInsightText(insight)
  return (
    <article className={clsx('flex gap-3 rounded-lg border border-border bg-surface', compact ? 'p-3' : 'p-4')}>
      <div className={clsx('flex h-7 w-7 shrink-0 items-center justify-center rounded-md border', m.cls)}>
        <m.icon className="h-3.5 w-3.5" aria-hidden />
        <span className="sr-only">{t(m.label)}</span>
      </div>
      <div className="min-w-0 flex-1">
        <div className="flex items-start justify-between gap-3">
          <h3 className="text-[13px] font-medium leading-snug text-fg">
            {text.title}
            {insight.id.startsWith('ai-') && (
              <span className="ms-1.5 inline-flex items-center gap-0.5 rounded border border-accent/30 bg-accent/10 px-1 align-middle text-2xs font-medium text-accent">
                <Sparkles className="h-2.5 w-2.5" aria-hidden />
                {t('ins.aiBadge')}
              </span>
            )}
          </h3>
          {insight.metric_value && (
            <span className="shrink-0 text-end">
              <span className="block text-[13px] font-semibold tabular text-fg">{text.metricValue ?? insight.metric_value}</span>
              {!compact && <span className="block text-2xs text-subtle">{text.metricLabel}</span>}
            </span>
          )}
        </div>
        <p className="mt-1 text-xs leading-relaxed text-subtle">{text.body}</p>
        {insight.link && !compact && (
          <Link to={insight.link} className="mt-2 inline-flex items-center gap-1 text-xs font-medium text-accent hover:underline">
            {t('common.viewDetails')} <ArrowRight className="h-3 w-3 rtl:rotate-180" aria-hidden />
          </Link>
        )}
      </div>
    </article>
  )
}
