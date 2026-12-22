import { PlugZap } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { ProGate } from '@/components/audience/ProGate'
import { useChartTheme } from '@/components/charts/theme'
import { PageHeader } from '@/components/layout/PageHeader'
import { Card, CardHeader } from '@/components/ui/Card'
import { Select } from '@/components/ui/Field'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { useFilters } from '@/context/FiltersContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useAppLabel } from '@/hooks/useAppLabel'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { localizeCountryText } from '@/lib/audience'
import { formatBytes, formatNumber, formatPercent } from '@/lib/format'
import type { AppLabel, ReportSection, ReportUnit } from '@/lib/types'

export default function AppReportsPage() {
  const { t } = useT()
  return (
    <>
      <PageHeader title={t('reports.title')} description={t('reports.desc')} />
      <ProGate feature="users">
        <ReportsContent />
      </ProGate>
    </>
  )
}

function formatValue(v: number | string | null | undefined, unit: ReportUnit | undefined, locale = 'en') {
  if (v === null || v === undefined) return '—'
  if (typeof v === 'string' || unit === 'text') return localizeCountryText(String(v), locale)
  if (unit === 'bytes') return formatBytes(v)
  if (unit === 'percent') return formatPercent(v)
  return formatNumber(v)
}

/**
 * Reports an app's own backend builds through its admin connector (overview, audience, sign-in
 * funnel, technical health, storage, versions…), drawn from generic sections.
 */
function ReportsContent() {
  const { t } = useT()
  const label = useAppLabel()
  const { apps } = useWorkspace()
  const { appId, setAppId } = useFilters()
  const connected = useMemo(() => (apps ?? []).filter((a) => a.admin_connector && !a.is_demo), [apps])
  const app = connected.find((a) => a.id === appId)?.id ?? connected[0]?.id
  const [key, setKey] = useState('')
  const [days, setDays] = useState('30')
  const [platform, setPlatform] = useState('all')
  const list = useApi(() => (app ? api.appReports(app) : Promise.resolve(undefined)), [app])
  const reports = list.data?.reports ?? []
  const current = reports.find((r) => r.key === key) ?? reports[0]
  useEffect(() => setKey(''), [app])
  const report = useApi(
    () => (app && current ? api.appReport(app, current.key, current.filters ? { days, platform } : {}) : Promise.resolve(undefined)),
    [app, current?.key, days, platform],
  )

  if (!apps) return <Skeleton className="h-40" />
  if (!connected.length) {
    return (
      <Card>
        <EmptyState
          icon={<PlugZap className="h-4 w-4" />}
          title={t('reports.noConnectorTitle')}
          description={t('reports.noConnectorBody')}
          action={
            <Link to="/applications" className="text-xs font-medium text-accent hover:underline">
              {t('reports.setUp')}
            </Link>
          }
          className="py-14"
        />
      </Card>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {connected.length > 1 && (
          <div className="w-48">
            <Select aria-label={t('push.app')} value={app} onChange={(e) => setAppId(Number(e.target.value))}>
              {connected.map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
            </Select>
          </div>
        )}
        {reports.length > 0 && (
          <Segmented
            label={t('reports.title')}
            value={current?.key ?? ''}
            onChange={setKey}
            options={reports.map((r) => ({ value: r.key, label: label(r.title) }))}
          />
        )}
        {current?.filters?.days && (
          <Segmented
            label={t('reports.days')}
            value={days}
            onChange={setDays}
            options={current.filters.days.map((d) => ({ value: String(d), label: t('sources.days', { n: d }) }))}
          />
        )}
        {current?.filters?.platform && (
          <Segmented
            label={t('users.platform')}
            value={platform}
            onChange={setPlatform}
            options={current.filters.platform.map((p) => ({
              value: p,
              label: p === 'all' ? t('reports.allPlatforms') : p === 'ios' ? 'iOS' : p === 'android' ? 'Android' : p,
            }))}
          />
        )}
      </div>

      {list.error && !list.data ? (
        <Card>
          <ErrorState error={list.error} onRetry={list.reload} />
        </Card>
      ) : list.data?.error ? (
        <Card>
          <p className="p-4 text-xs text-neg">{list.data.error}</p>
        </Card>
      ) : report.error && !report.data ? (
        <Card>
          <ErrorState error={report.error} onRetry={report.reload} />
        </Card>
      ) : !report.data ? (
        <div className="grid gap-4 md:grid-cols-2">
          <Skeleton className="h-40" />
          <Skeleton className="h-40" />
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {report.data.sections.map((s, i) => (
            <Section key={`${current?.key}-${i}`} section={s} label={label} />
          ))}
        </div>
      )}
    </div>
  )
}

function Section({ section: s, label }: { section: ReportSection; label: (l: AppLabel | undefined) => string }) {
  const { t, lang } = useT()
  const theme = useChartTheme()
  // A cell may hold one text per language, like a label.
  const resolve = (v: unknown) => (v && typeof v === 'object' ? label(v as AppLabel) : (v as number | string | null | undefined))
  if (s.type === 'kpis') {
    return (
      <div className="grid grid-cols-2 gap-3 lg:col-span-2 lg:grid-cols-4">
        {s.items.map((k, i) => (
          <Card key={i} className="p-4">
            <div className="text-2xs font-medium uppercase tracking-wider text-subtle">{label(k.label)}</div>
            <div className="mt-1 text-xl font-semibold tabular text-fg">{formatValue(resolve(k.value), k.unit, lang.code)}</div>
            {k.sub && <div className="mt-0.5 text-2xs text-subtle">{label(k.sub)}</div>}
          </Card>
        ))}
      </div>
    )
  }
  if (s.type === 'meter') {
    const share = s.total ? s.used / s.total : 0
    const tone = share >= 0.9 ? 'bg-neg' : share >= 0.75 ? 'bg-warn' : 'bg-accent'
    return (
      <Card className="lg:col-span-2">
        <CardHeader title={label(s.title)} description={s.note ? label(s.note) : undefined} />
        <div className="p-4">
          <div className="mb-1.5 flex justify-between text-xs text-muted">
            <span>{t('reports.used', { used: formatValue(s.used, s.unit), total: formatValue(s.total, s.unit) })}</span>
            <span className="tabular">{formatPercent(share)}</span>
          </div>
          <div className="h-2 overflow-hidden rounded-full bg-surface-3">
            <div className={`h-full ${tone}`} style={{ width: `${Math.min(100, share * 100)}%` }} />
          </div>
        </div>
      </Card>
    )
  }
  if (s.type === 'line') {
    const rows = s.points.map((p) => ({ label: p.label, value: p.value }))
    return (
      <Card>
        <CardHeader title={label(s.title)} />
        <div className="h-56 px-2 pb-3 pt-2">
          {rows.length === 0 ? (
            <p className="py-12 text-center text-xs text-subtle">{t('reports.noData')}</p>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={rows} margin={{ top: 8, right: 12, bottom: 0, left: 0 }}>
                <CartesianGrid vertical={false} stroke={theme.grid} />
                <XAxis dataKey="label" tick={{ fill: theme.axis, fontSize: 11 }} tickLine={false} axisLine={{ stroke: theme.grid }} minTickGap={24} />
                <YAxis allowDecimals={false} tick={{ fill: theme.axis, fontSize: 11 }} tickLine={false} axisLine={false} width={40} />
                <Tooltip contentStyle={{ background: theme.surface, border: `1px solid ${theme.grid}`, fontSize: 12 }} />
                <Line type="monotone" dataKey="value" stroke={theme.series[0]} strokeWidth={2} dot={false} isAnimationActive={false} />
              </LineChart>
            </ResponsiveContainer>
          )}
        </div>
      </Card>
    )
  }
  if (s.type === 'bars') {
    // A funnel's steps are shares of its first step (31 → 19 → 4 → 1 is 100/61/13/3%); other bars
    // are parts of one whole.
    const total = s.funnel ? s.items[0]?.value || 0 : s.items.reduce((n, x) => n + (x.value || 0), 0)
    const max = Math.max(0, ...s.items.map((x) => x.value || 0))
    return (
      <Card>
        <CardHeader title={label(s.title)} description={s.note ? label(s.note) : undefined} />
        <ul className="space-y-2.5 p-4">
          {s.items.length === 0 && <li className="text-xs text-subtle">{t('reports.noData')}</li>}
          {s.items.map((x, i) => (
            <li key={i}>
              <div className="mb-1 flex justify-between gap-3 text-[13px]">
                <span className="truncate text-fg">{localizeCountryText(label(x.label), lang.code)}</span>
                <span className="shrink-0 tabular text-muted">
                  {formatValue(x.value, s.unit)}
                  {total > 0 && s.unit !== 'bytes' && <span className="ms-1.5 text-2xs text-subtle">{formatPercent(x.value / total, 0)}</span>}
                </span>
              </div>
              <div className="h-1.5 overflow-hidden rounded-full bg-surface-3">
                <div className="h-full rounded-full" style={{ width: `${max ? (x.value / max) * 100 : 0}%`, background: theme.series[i % theme.series.length] }} />
              </div>
            </li>
          ))}
        </ul>
      </Card>
    )
  }
  // table
  return (
    <Card className="lg:col-span-2">
      <CardHeader title={label(s.title)} description={s.note ? label(s.note) : undefined} />
      {s.rows.length === 0 ? (
        <p className="p-4 text-xs text-subtle">{t('reports.noData')}</p>
      ) : (
        <div className="scrollbar-thin max-h-[28rem] overflow-auto">
          <table className="w-full text-start text-xs">
            <thead className="sticky top-0 bg-surface">
              <tr className="border-b border-border text-subtle">
                {s.columns.map((c) => (
                  <th key={c.key} scope="col" className={`px-4 py-2 font-medium ${c.align === 'right' ? 'text-end' : 'text-start'}`}>
                    {label(c.label)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {s.rows.map((r, i) => (
                <tr key={i} className="border-b border-border last:border-0">
                  {s.columns.map((c) => (
                    <td key={c.key} className={`px-4 py-2 text-muted ${c.align === 'right' ? 'text-end tabular' : ''}`}>
                      {formatValue(resolve(r[c.key]), c.unit, lang.code)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

