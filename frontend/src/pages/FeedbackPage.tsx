import { Copy, Image as ImageIcon, MessageSquare, RotateCcw, Star, Trash2 } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { ProGate } from '@/components/audience/ProGate'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Select } from '@/components/ui/Field'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { useFilters } from '@/context/FiltersContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { FEEDBACK_CHANGED } from '@/lib/events'
import { formatDateTime, formatNumber } from '@/lib/format'
import type { AppFeedback, AppFeedbackGroup, FeedbackItem, FeedbackStatus } from '@/lib/types'

const CATEGORIES = ['bug', 'idea', 'question', 'praise', 'other'] as const
const TONE: Record<string, 'neg' | 'accent' | 'info' | 'pos' | 'neutral' | 'warn'> = {
  bug: 'neg',
  idea: 'accent',
  feature: 'accent',
  question: 'info',
  praise: 'pos',
  complaint: 'warn',
  other: 'neutral',
  general: 'neutral',
}
const STATUS_TONE: Record<string, 'accent' | 'neutral' | 'pos' | 'info'> = { new: 'accent', read: 'neutral', in_progress: 'info', resolved: 'pos' }

export default function FeedbackPage() {
  const { t } = useT()
  return (
    <>
      <PageHeader title={t('feedback.title')} description={t('feedback.desc')} filters dateFilter={false} />
      <ProGate feature="feedback">
        <FeedbackContent />
      </ProGate>
    </>
  )
}

function Stars({ n }: { n: number }) {
  return (
    <span className="inline-flex" aria-label={`${n}/5`}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Star key={i} className={i <= n ? 'h-3 w-3 fill-warn text-warn' : 'h-3 w-3 text-subtle'} aria-hidden />
      ))}
    </span>
  )
}

/** "×3 repeats" for a message the same person sent more than once. */
function Repeats({ count, first }: { count: number; first: string }) {
  const { t } = useT()
  if (count < 2) return null
  return (
    <span title={t('feedback.repeatsHint', { n: count, date: first })}>
      <Badge tone="warn">
        <Copy className="me-1 inline h-3 w-3" aria-hidden />
        {t('feedback.repeats', { n: count })}
      </Badge>
    </span>
  )
}

function FeedbackContent() {
  const { appId } = useFilters()
  const [version, setVersion] = useState(0)
  // With one application selected whose admin connector serves feedback, show the app's own.
  const appMode = useApi(() => (appId ? api.appFeedback(appId, 'new', '') : Promise.resolve(undefined)), [appId, version])
  if (appId && appMode.data?.supported) return <AppFeedbackView appId={appId} />
  if (appId && appMode.loading) return <Skeleton className="h-40" />
  return <NativeFeedback onChanged={() => setVersion((v) => v + 1)} />
}

function useChanged(onDone: () => void) {
  const toast = useToast()
  return async (fn: () => Promise<unknown>, msg: string) => {
    try {
      await fn()
      toast(msg)
      onDone()
      window.dispatchEvent(new Event(FEEDBACK_CHANGED))
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }
}

function NativeFeedback({ onChanged }: { onChanged: () => void }) {
  const { appId, setAppId } = useFilters()
  const { dataVersion } = useWorkspace()
  const { t } = useT()
  const [status, setStatus] = useState<FeedbackStatus | ''>('new')
  const [category, setCategory] = useState('')
  const [version, setVersion] = useState(0)
  const [remove, setRemove] = useState<FeedbackItem | null>(null)
  const res = useApi(() => api.feedback({ appId, status, category }), [appId, status, category, dataVersion, version])
  const d = res.data
  // "All apps" also lists the feedback apps keep on their own servers (admin connector), so this
  // list and the sidebar badge count the same "new" items.
  const connected = useApi(() => (appId ? Promise.resolve(undefined) : api.connectedFeedback(status, category)), [appId, status, category, dataVersion, version])
  const apps = (connected.data?.apps ?? []).map((a) => ({
    ...a,
    // A status or category a connector does not know must not fall back to "everything".
    items: a.items.filter((g) => (!status || g.status === status) && (!category || g.category === category)),
  }))
  const extra = (s: string) => apps.reduce((n, a) => n + (Number(a.counts[s]) || 0), 0)
  const count = (s: FeedbackStatus) => (d ? ` · ${d.counts[s] + extra(s)}` : '')
  const [open, setOpen] = useState<string | null>(null)
  const [removeApp, setRemoveApp] = useState<{ appId: number; g: AppFeedbackGroup } | null>(null)
  const act = useChanged(() => {
    setVersion((v) => v + 1)
    onChanged()
  })

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
        <Segmented
          label={t('feedback.status')}
          value={status || 'all'}
          onChange={(v) => setStatus(v === 'all' ? '' : (v as FeedbackStatus))}
          options={[
            { value: 'new', label: `${t('feedback.st.new')}${count('new')}` },
            { value: 'in_progress', label: `${t('feedback.st.in_progress')}${count('in_progress')}` },
            { value: 'resolved', label: `${t('feedback.st.resolved')}${count('resolved')}` },
            { value: 'all', label: t('feedback.all') },
          ]}
        />
        <div className="w-40">
          <Select aria-label={t('feedback.category')} value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">{t('feedback.allCategories')}</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>
                {t(`feedback.cat.${c}`)}
              </option>
            ))}
          </Select>
        </div>
        {d?.average_rating != null && (
          <span className="ms-auto inline-flex items-center gap-1.5 text-xs text-subtle">
            <Stars n={Math.round(d.average_rating)} />
            {t('feedback.avgRating', { avg: d.average_rating.toFixed(1), n: formatNumber(d.ratings) })}
          </span>
        )}
      </div>
      {res.error && !d ? (
        <ErrorState error={res.error} onRetry={res.reload} />
      ) : !d ? (
        <div className="space-y-2 p-4">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-20" />
          ))}
        </div>
      ) : d.items.length === 0 && apps.every((a) => !a.error && a.items.length === 0) ? (
        connected.loading ? (
          <div className="p-4">
            <Skeleton className="h-20" />
          </div>
        ) : (
          <EmptyState icon={<MessageSquare className="h-4 w-4" />} title={t('feedback.emptyTitle')} description={t('feedback.emptyBody')} className="py-14" />
        )
      ) : (
        <>
          {apps
            .filter((a) => a.error || a.items.length > 0)
            .map((a) => (
              <section key={a.id} className="border-b border-border">
                <div className="flex items-center justify-between gap-3 bg-accent/5 px-4 py-2 text-[13px]">
                  <span className="font-medium text-fg">
                    {a.name}
                    <span className="ms-2 text-2xs font-normal text-subtle">{t('feedback.groupsCount', { n: formatNumber(a.items.length) })}</span>
                  </span>
                  <Button size="sm" onClick={() => setAppId(a.id)}>
                    {t('feedback.openApp')}
                  </Button>
                </div>
                {a.error ? (
                  <p className="px-4 py-3 text-xs text-neg">{a.error}</p>
                ) : (
                  <ul className="divide-y divide-border">
                    {a.items.map((g) => {
                      const key = `${a.id}:${g.id}`
                      return (
                        <AppGroupRow
                          key={key}
                          appId={a.id}
                          g={g}
                          expanded={open === key}
                          onToggle={() => setOpen(open === key ? null : key)}
                          act={act}
                          onRemove={() => setRemoveApp({ appId: a.id, g })}
                        />
                      )
                    })}
                  </ul>
                )}
              </section>
            ))}
          <ul className="divide-y divide-border">
            {d.items.map((f) => (
              <li key={f.id} className="flex gap-4 p-4">
                <div className="min-w-0 flex-1">
                  <div className="mb-1.5 flex flex-wrap items-center gap-2 text-2xs text-subtle">
                    <Badge tone={TONE[f.category] ?? 'neutral'}>{t(`feedback.cat.${f.category}`)}</Badge>
                    <Repeats count={f.count} first={formatDateTime(f.first_at)} />
                    {f.rating && <Stars n={f.rating} />}
                    <span className="font-medium text-muted">{f.user || f.email || t('feedback.anonymous')}</span>
                    <span>·</span>
                    <span>{f.application}</span>
                    {f.app_version && <span>· {f.platform} {f.app_version}</span>}
                    <span>· {formatDateTime(f.created_at)}</span>
                  </div>
                  <p className="whitespace-pre-wrap text-[13px] leading-relaxed text-fg">{f.message}</p>
                  {f.email && (
                    <a href={`mailto:${f.email}`} className="mt-1 inline-block text-2xs text-accent hover:underline">
                      {f.email}
                    </a>
                  )}
                </div>
                <div className="flex shrink-0 items-start gap-1.5">
                  <Select
                    aria-label={t('feedback.status')}
                    value={f.status}
                    onChange={(e) => act(() => api.bulkFeedback(f.ids, e.target.value as FeedbackStatus), t('feedback.updated'))}
                    className="h-7 w-32 text-xs"
                  >
                    <option value="new">{t('feedback.st.new')}</option>
                    <option value="in_progress">{t('feedback.st.in_progress')}</option>
                    <option value="resolved">{t('feedback.st.resolved')}</option>
                  </Select>
                  <Button size="sm" icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />} onClick={() => setRemove(f)}>
                    {f.count > 1 ? `(${f.count})` : ''}
                  </Button>
                </div>
              </li>
            ))}
          </ul>
        </>
      )}
      <ConfirmDialog
        open={remove !== null}
        onClose={() => setRemove(null)}
        title={t('feedback.deleteTitle', { n: remove?.count ?? 1 })}
        description={t('feedback.deleteBody')}
        confirmLabel={t('feedback.delete')}
        onConfirm={async () => {
          if (!remove) return
          await act(() => api.bulkFeedback(remove.ids), t('feedback.deleted'))
          setRemove(null)
        }}
      />
      <ConfirmDialog
        open={removeApp !== null}
        onClose={() => setRemoveApp(null)}
        title={t('feedback.deleteTitle', { n: removeApp?.g.count ?? 1 })}
        description={t('feedback.deleteBody')}
        confirmLabel={t('feedback.delete')}
        onConfirm={async () => {
          if (!removeApp) return
          await act(() => api.appFeedbackDelete(removeApp.appId, removeApp.g.ids), t('feedback.deleted'))
          setRemoveApp(null)
        }}
      />
    </Card>
  )
}

/**
 * The app's own feedback through its admin connector: the same groups, statuses, categories,
 * screenshots and actions as the app's admin panel.
 */
function AppFeedbackView({ appId }: { appId: number }) {
  const { t, tx } = useT()
  const [status, setStatus] = useState('')
  const [category, setCategory] = useState('')
  const [version, setVersion] = useState(0)
  const [open, setOpen] = useState<number | null>(null)
  const [remove, setRemove] = useState<AppFeedbackGroup | null>(null)
  const res = useApi<AppFeedback>(() => api.appFeedback(appId, status, category), [appId, status, category, version])
  const d = res.data
  const act = useChanged(() => setVersion((v) => v + 1))
  useEffect(() => setOpen(null), [status, category])

  const counts = d?.counts ?? {}
  const statuses = d?.statuses ?? ['new', 'read', 'resolved']
  const groups = d?.items ?? []
  const submissions = groups.reduce((n, g) => n + g.count, 0)

  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
        <Segmented
          label={t('feedback.status')}
          value={status || 'all'}
          onChange={(v) => setStatus(v === 'all' ? '' : v)}
          options={[
            { value: 'all', label: `${t('feedback.all')}${counts.all !== undefined ? ` · ${counts.all}` : ''}` },
            ...statuses.map((s) => ({ value: s, label: `${tx(`feedback.st.${s}`, s)}${counts[s] !== undefined ? ` · ${counts[s]}` : ''}` })),
          ]}
        />
        <div className="w-44">
          <Select aria-label={t('feedback.category')} value={category} onChange={(e) => setCategory(e.target.value)}>
            <option value="">{t('feedback.allCategories')}</option>
            {(d?.categories ?? []).map((c) => (
              <option key={c} value={c}>
                {tx(`feedback.cat.${c}`, c)}
              </option>
            ))}
          </Select>
        </div>
        {d && (
          <span className="ms-auto text-xs text-subtle">
            {t('feedback.groupsCount', { n: formatNumber(groups.length) })}
            {submissions !== groups.length && ` · ${t('feedback.submissionsCount', { n: formatNumber(submissions) })}`}
          </span>
        )}
      </div>
      {res.error && !d ? (
        <ErrorState error={res.error} onRetry={res.reload} />
      ) : d?.error ? (
        <p className="p-4 text-xs text-neg">{d.error}</p>
      ) : !d ? (
        <div className="space-y-2 p-4">
          {[0, 1, 2].map((i) => (
            <Skeleton key={i} className="h-20" />
          ))}
        </div>
      ) : groups.length === 0 ? (
        <EmptyState icon={<MessageSquare className="h-4 w-4" />} title={t('feedback.emptyTitle')} description={t('feedback.emptyBody')} className="py-14" />
      ) : (
        <ul className="divide-y divide-border">
          {groups.map((g) => (
            <AppGroupRow
              key={g.id}
              appId={appId}
              g={g}
              expanded={open === g.id}
              onToggle={() => setOpen(open === g.id ? null : g.id)}
              act={act}
              onRemove={() => setRemove(g)}
            />
          ))}
        </ul>
      )}
      <ConfirmDialog
        open={remove !== null}
        onClose={() => setRemove(null)}
        title={t('feedback.deleteTitle', { n: remove?.count ?? 1 })}
        description={t('feedback.deleteBody')}
        confirmLabel={t('feedback.delete')}
        onConfirm={async () => {
          if (!remove) return
          await act(() => api.appFeedbackDelete(appId, remove.ids), t('feedback.deleted'))
          setRemove(null)
        }}
      />
    </Card>
  )
}

/** One group of the app's own feedback, with the same actions as the app's admin panel. */
function AppGroupRow({
  appId,
  g,
  expanded,
  onToggle,
  act,
  onRemove,
}: {
  appId: number
  g: AppFeedbackGroup
  expanded: boolean
  onToggle: () => void
  act: (fn: () => Promise<unknown>, msg: string) => Promise<void>
  onRemove: () => void
}) {
  const { t, tx } = useT()
  const n = g.count > 1 ? ` (${g.count})` : ''
  return (
    <li className="p-4">
      <div className="flex gap-3">
        <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-surface-3 text-xs font-medium text-fg">
          {(g.user || g.email || '?').charAt(0).toUpperCase()}
        </span>
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-1.5 text-2xs text-subtle">
            <span className="text-[13px] font-medium text-fg">{g.user || t('feedback.anonymous')}</span>
            {g.email && (
              <a href={`mailto:${g.email}`} className="text-accent hover:underline">
                {g.email}
              </a>
            )}
            <Badge tone={TONE[g.category] ?? 'neutral'}>{tx(`feedback.cat.${g.category}`, g.category)}</Badge>
            <Badge tone={STATUS_TONE[g.status] ?? 'neutral'}>{tx(`feedback.st.${g.status}`, g.status)}</Badge>
            <Repeats count={g.count} first={g.first_at} />
          </div>
          <button
            type="button"
            onClick={onToggle}
            className={`mt-1.5 block w-full text-start text-[13px] leading-relaxed text-fg ${expanded ? 'whitespace-pre-wrap' : 'line-clamp-3'}`}
          >
            {g.message}
          </button>
          <div className="mt-1 text-2xs text-subtle">
            {g.created_at}
            {g.count > 1 && ` · ${t('feedback.firstOn', { date: g.first_at })}`}
          </div>
          {g.screenshots.length > 0 && (
            <div className="mt-2">
              <div className="mb-1 flex items-center gap-1 text-2xs text-subtle">
                <ImageIcon className="h-3 w-3" aria-hidden />
                {t('feedback.screenshots', { n: g.screenshots.length })}
              </div>
              <div className="flex flex-wrap gap-2">
                {g.screenshots.map((src) => (
                  <a key={src} href={src} target="_blank" rel="noreferrer">
                    <img src={src} alt="" loading="lazy" className="h-24 w-24 rounded-md border border-border object-cover" />
                  </a>
                ))}
              </div>
            </div>
          )}
          <div className="mt-3 flex flex-wrap gap-1.5">
            {g.status === 'new' && (
              <ActionButton title={t('feedback.markReadHint')} onClick={() => act(() => api.appFeedbackStatus(appId, g.ids, 'read'), t('feedback.updated'))}>
                {t('feedback.markRead')}
              </ActionButton>
            )}
            {g.status !== 'resolved' ? (
              <ActionButton onClick={() => act(() => api.appFeedbackStatus(appId, g.ids, 'resolved'), t('feedback.updated'))}>
                {t('feedback.resolve')}
                {n}
              </ActionButton>
            ) : (
              <ActionButton icon={<RotateCcw className="h-3 w-3" aria-hidden />} onClick={() => act(() => api.appFeedbackStatus(appId, g.ids, 'new'), t('feedback.updated'))}>
                {t('feedback.reopen')}
              </ActionButton>
            )}
            <ActionButton icon={<Trash2 className="h-3 w-3" aria-hidden />} onClick={onRemove}>
              {t('feedback.delete')}
              {n}
            </ActionButton>
          </div>
        </div>
      </div>
    </li>
  )
}

function ActionButton({ children, onClick, icon, title }: { children: ReactNode; onClick: () => void; icon?: ReactNode; title?: string }) {
  return (
    <span title={title}>
      <Button size="sm" icon={icon} onClick={onClick}>
        {children}
      </Button>
    </span>
  )
}
