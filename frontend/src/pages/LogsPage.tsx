import { ScrollText, Search, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ProGate } from '@/components/audience/ProGate'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button, IconButton } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Input } from '@/components/ui/Field'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { useFilters } from '@/context/FiltersContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatDateTime, formatNumber } from '@/lib/format'
import type { LogItem, LogLevel, LogsData } from '@/lib/types'

const LEVEL_TONE = { debug: 'neutral', info: 'info', warning: 'warn', error: 'neg' } as const

export default function LogsPage() {
  const { t } = useT()
  return (
    <>
      <PageHeader title={t('logs.title')} description={t('logs.desc')} filters dateFilter={false} />
      <ProGate feature="logs">
        <LogsContent />
      </ProGate>
    </>
  )
}

function LogsContent() {
  const { appId } = useFilters()
  const { dataVersion } = useWorkspace()
  const toast = useToast()
  const { t } = useT()
  const [level, setLevel] = useState<LogLevel | 'all'>('all')
  const [q, setQ] = useState('')
  const [query, setQuery] = useState('')
  const [data, setData] = useState<LogsData>()
  const [error, setError] = useState<Error>()
  const [items, setItems] = useState<LogItem[]>([])
  const [loadingMore, setLoadingMore] = useState(false)
  const [confirm, setConfirm] = useState(false)
  const [open, setOpen] = useState<number | null>(null)
  const [tick, setTick] = useState(0)

  useEffect(() => {
    const id = setTimeout(() => setQuery(q), 300)
    return () => clearTimeout(id)
  }, [q])

  useEffect(() => {
    let alive = true
    api
      .logs({ appId, level: level === 'all' ? '' : level, q: query })
      .then((d) => {
        if (!alive) return
        setData(d)
        setItems(d.items)
        setError(undefined)
      })
      .catch((e: Error) => alive && setError(e))
    return () => {
      alive = false
    }
  }, [appId, level, query, dataVersion, tick])

  const more = async () => {
    setLoadingMore(true)
    try {
      const d = await api.logs({ appId, level: level === 'all' ? '' : level, q: query, beforeId: items[items.length - 1]?.id })
      setItems((prev) => [...prev, ...d.items])
      setData((prev) => (prev ? { ...prev, has_more: d.has_more } : d))
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setLoadingMore(false)
    }
  }

  const counts = data?.counts
  // Nothing to clear (or not loaded yet): keep the destructive button disabled.
  const clearable = counts ? (level === 'all' ? Object.values(counts).reduce((a, b) => a + b, 0) : counts[level]) > 0 : false
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
        <Segmented
          label={t('logs.level')}
          value={level}
          onChange={setLevel}
          options={[
            { value: 'all', label: t('logs.all') },
            ...(['error', 'warning', 'info', 'debug'] as const).map((l) => ({
              value: l,
              label: `${t(`logs.lv.${l}`)}${counts ? ` · ${formatNumber(counts[l])}` : ''}`,
            })),
          ]}
        />
        <div className="relative min-w-[180px] flex-1 sm:max-w-xs">
          <Search className="pointer-events-none absolute start-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-subtle" aria-hidden />
          <Input type="search" placeholder={t('logs.search')} aria-label={t('logs.search')} value={q} onChange={(e) => setQ(e.target.value)} className="ps-8" />
        </div>
        <Button size="sm" variant="danger" className="ms-auto" disabled={!clearable} icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />} onClick={() => setConfirm(true)}>
          {level === 'all' ? t('logs.clearAll') : t('logs.clearLevel', { level: t(`logs.lv.${level}`) })}
        </Button>
      </div>
      {error && !data ? (
        <ErrorState error={error} onRetry={() => setTick((x) => x + 1)} />
      ) : !data ? (
        <div className="space-y-1.5 p-4">
          {[0, 1, 2, 3, 4, 5].map((i) => (
            <Skeleton key={i} className="h-7" />
          ))}
        </div>
      ) : items.length === 0 ? (
        <EmptyState icon={<ScrollText className="h-4 w-4" />} title={t('logs.emptyTitle')} description={t('logs.emptyBody')} className="py-14" />
      ) : (
        <>
          <ul className="divide-y divide-border font-mono text-xs" dir="ltr">
            {items.map((e) => (
              <li key={e.id} className="group">
                <button
                  type="button"
                  onClick={() => setOpen(open === e.id ? null : e.id)}
                  className="flex w-full items-start gap-3 px-4 py-2 text-start hover:bg-surface-2/60"
                  aria-expanded={open === e.id}
                >
                  <span className="w-28 shrink-0 text-subtle">{formatDateTime(e.at)}</span>
                  <Badge tone={LEVEL_TONE[e.level]} className="w-16 shrink-0 justify-center">
                    {e.level}
                  </Badge>
                  <span className="min-w-0 flex-1 truncate text-fg">{e.message}</span>
                  <span className="hidden shrink-0 text-subtle md:inline">{e.context}</span>
                  <span className="hidden w-32 shrink-0 truncate text-end text-subtle lg:inline">{e.user || e.application}</span>
                </button>
                {open === e.id && (
                  <div className="space-y-1 bg-surface-2/50 px-4 py-3 text-2xs text-muted">
                    <div className="whitespace-pre-wrap break-words text-fg">{e.message}</div>
                    <div>
                      {e.application} · {e.platform} {e.app_version} {e.user && `· ${e.user}`}
                    </div>
                    {Object.keys(e.data).length > 0 && <pre className="overflow-auto">{JSON.stringify(e.data, null, 2)}</pre>}
                    <IconButton
                      label={t('logs.delete')}
                      onClick={async () => {
                        await api.deleteLog(e.id)
                        setItems((prev) => prev.filter((x) => x.id !== e.id))
                      }}
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden />
                    </IconButton>
                  </div>
                )}
              </li>
            ))}
          </ul>
          {data.has_more && (
            <div className="border-t border-border p-3 text-center">
              <Button size="sm" loading={loadingMore} onClick={more}>
                {t('logs.more')}
              </Button>
            </div>
          )}
        </>
      )}
      <ConfirmDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={t('logs.clearTitle')}
        description={t('logs.clearBody')}
        confirmLabel={t('logs.clear')}
        danger
        onConfirm={async () => {
          const r = await api.clearLogs(appId, level === 'all' ? '' : level)
          toast(t('logs.cleared', { n: formatNumber(r.deleted) }))
          setConfirm(false)
          setTick((x) => x + 1)
        }}
      />
    </Card>
  )
}
