import { Cpu, Lightbulb, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { InsightCard } from '@/components/InsightCard'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Card, CardHeader } from '@/components/ui/Card'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { useAnalytics } from '@/hooks/useAnalytics'
import { useServerAdmin } from '@/hooks/useServerAdmin'
import { useT } from '@/i18n/I18nProvider'
import type { MessageKey } from '@/i18n/locales/en'
import { api } from '@/lib/api'
import { formatRange } from '@/lib/format'
import type { Insight } from '@/lib/types'

type Filter = 'all' | Insight['category']

export default function InsightsPage() {
  const { t, lang } = useT()
  const { data, error, loading, fetching, reload } = useAnalytics((q) => api.insights({ ...q, lang: lang.code }))
  const [filter, setFilter] = useState<Filter>('all')
  const admin = useServerAdmin()
  const items = data?.insights.filter((i) => filter === 'all' || i.category === filter) ?? []

  return (
    <>
      <PageHeader
        title={t('ins.title')}
        description={t('ins.desc')}
        filters
        fetching={fetching && !loading}
      />
      <div className="grid gap-4 xl:grid-cols-3">
        <div className="space-y-3 xl:col-span-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <Segmented
              label={t('ins.category')}
              value={filter}
              onChange={setFilter}
              options={[
                { value: 'all', label: t('ins.all') },
                { value: 'revenue', label: t('ins.cat.revenue') },
                { value: 'subscriptions', label: t('ins.cat.subscriptions') },
                { value: 'advertising', label: t('ins.cat.advertising') },
                { value: 'applications', label: t('ins.cat.applications') },
              ]}
            />
            {data && (
              <span className="text-xs text-subtle">
                {t('ins.compare', {
                  range: formatRange(data.period.start, data.period.end),
                  prev: formatRange(data.period.previous_start, data.period.previous_end),
                })}
              </span>
            )}
          </div>
          {loading ? (
            [0, 1, 2, 3].map((i) => <Skeleton key={i} className="h-24" />)
          ) : error && !data ? (
            <Card>
              <ErrorState error={error} onRetry={reload} />
            </Card>
          ) : items.length ? (
            items.map((i) => <InsightCard key={i.id} insight={i} />)
          ) : (
            <Card>
              <EmptyState
                icon={<Lightbulb className="h-4 w-4" />}
                title={data?.insights.length ? t('ins.noneInCat') : t('ins.none')}
                description={
                  data?.insights.length ? t('ins.noneInCatBody') : t('ins.noneBody')
                }
              />
            </Card>
          )}
        </div>
        <div className="space-y-4">
          <Card>
            <CardHeader title={<span className="inline-flex items-center gap-2"><Cpu className="h-3.5 w-3.5 text-subtle" aria-hidden />{t('ins.engine')}</span>} />
            <div className="space-y-3 p-4 text-xs leading-relaxed text-muted">
              <div className="flex items-center justify-between">
                <span>{t('ins.generator')}</span>
                <Badge tone="info">{data?.generator ?? 'rules'}</Badge>
              </div>
              <div className="flex items-center justify-between">
                <span>{t('ins.aiProvider')}</span>
                {data?.ai ? (
                  <Badge tone="pos">
                    <Sparkles className="me-1 inline h-3 w-3" aria-hidden />
                    {t('ins.aiOn')}
                  </Badge>
                ) : (
                  <Badge>{t('ins.notConfigured')}</Badge>
                )}
              </div>
              {data?.fallback_reason && (
                <p className="rounded-md border border-warn/25 bg-warn/5 p-2 text-warn">
                  {t('ins.aiFallback', { reason: data.fallback_reason })}
                </p>
              )}
              <p>{data?.ai ? t('ins.engineDescAi') : t('ins.engineDesc')}</p>
              {admin && <p>{t('ins.engineArch')}</p>}
            </div>
          </Card>
          <Card>
            <CardHeader title={t('ins.rules')} />
            <ul className="list-disc space-y-1 pb-4 pe-4 ps-8 pt-3 text-xs text-muted marker:text-subtle">
              {[1, 2, 3, 4, 5, 6, 7].map((n) => (
                <li key={n}>{t(`ins.rule${n}` as MessageKey)}</li>
              ))}
            </ul>
          </Card>
        </div>
      </div>
    </>
  )
}
