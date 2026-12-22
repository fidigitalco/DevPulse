import { clsx } from 'clsx'
import { MessageSquareReply, Star } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { StatTile } from '@/components/audience/StatTile'
import { PageHeader } from '@/components/layout/PageHeader'
import { AppIcon } from '@/components/ui/AppIcon'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Select } from '@/components/ui/Field'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { useFilters } from '@/context/FiltersContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useIsOwner } from '@/hooks/useIsOwner'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatDate, formatNumber, formatPercent, getFormatLocale } from '@/lib/format'
import type { Application, StoreReview } from '@/lib/types'

const PAGE = 50
const STORE: Record<string, string> = { app_store_connect: 'App Store', google_play_console: 'Google Play' }
const MAX_REPLY: Record<string, number> = { app_store_connect: 5970, google_play_console: 350 }

function Stars({ n }: { n: number }) {
  const { t } = useT()
  return (
    <span className="inline-flex shrink-0" role="img" aria-label={t('reviews.stars', { n })}>
      {[1, 2, 3, 4, 5].map((i) => (
        <Star key={i} className={clsx('h-3.5 w-3.5', i <= n ? 'fill-warn text-warn' : 'text-border-strong')} aria-hidden />
      ))}
    </span>
  )
}

export default function ReviewsPage() {
  const { t } = useT()
  const { appId } = useFilters()
  const { apps, dataVersion } = useWorkspace()
  const [show, setShow] = useState<'all' | 'open'>('all')
  const [rating, setRating] = useState('')
  const [store, setStore] = useState('')
  const [extra, setExtra] = useState<StoreReview[]>([])
  const [answered, setAnswered] = useState<Record<number, StoreReview>>({})
  const [more, setMore] = useState(false)
  const toast = useToast()
  const query = { appId, rating, store, unanswered: show === 'open' }
  const { data, error, loading, fetching, reload } = useApi(() => api.reviews(query), [appId, rating, store, show, dataVersion])
  useEffect(() => setExtra([]), [data])

  const header = <PageHeader title={t('reviews.title')} description={t('reviews.desc')} filters dateFilter={false} fetching={fetching && !loading} />
  if (error && !data)
    return (
      <>
        {header}
        <Card>
          <ErrorState error={error} onRetry={reload} />
        </Card>
      </>
    )

  const items = [...(data?.items ?? []), ...extra].map((r) => answered[r.id] ?? r)
  const count = data ? Object.values(data.counts).reduce((a, b) => a + b, 0) : 0
  const loadMore = async () => {
    setMore(true)
    try {
      const next = await api.reviews({ ...query, offset: items.length })
      setExtra((e) => [...e, ...next.items])
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setMore(false)
    }
  }

  return (
    <>
      {header}
      <div className="mb-4 grid gap-3 md:grid-cols-[1fr_1fr_1fr_2fr]">
        <StatTile
          label={t('reviews.average')}
          loading={loading}
          value={data?.average == null ? '—' : new Intl.NumberFormat(getFormatLocale(), { minimumFractionDigits: 1, maximumFractionDigits: 1 }).format(data.average)}
        />
        <StatTile label={t('reviews.count')} loading={loading} value={formatNumber(count)} />
        <StatTile label={t('reviews.unanswered')} loading={loading} value={formatNumber(data?.unanswered)} />
        <Card className="p-4">
          <ul className="space-y-1">
            {[5, 4, 3, 2, 1].map((n) => {
              const c = data?.counts[n] ?? 0
              return (
                <li key={n} className="flex items-center gap-2 text-2xs tabular text-subtle">
                  <span className="w-2 text-end text-muted">{n}</span>
                  <Star className="h-2.5 w-2.5 fill-warn text-warn" aria-hidden />
                  <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-3">
                    <span className="block h-full rounded-full bg-warn" style={{ width: `${count ? (c / count) * 100 : 0}%` }} />
                  </span>
                  <span className="w-20 text-end">
                    {formatNumber(c)} · {formatPercent(count ? c / count : 0, 0)}
                  </span>
                </li>
              )
            })}
          </ul>
        </Card>
      </div>
      <Card>
        <CardHeader
          title={t('reviews.list')}
          actions={
            <>
              <Segmented
                label={t('reviews.show')}
                value={show}
                onChange={setShow}
                options={[
                  { value: 'all', label: t('reviews.all') },
                  { value: 'open', label: t('reviews.open') },
                ]}
              />
              <Select aria-label={t('reviews.rating')} value={rating} onChange={(e) => setRating(e.target.value)} className="h-7 text-xs">
                <option value="">{t('reviews.anyRating')}</option>
                {[5, 4, 3, 2, 1].map((n) => (
                  <option key={n} value={n}>
                    {'★'.repeat(n)}
                  </option>
                ))}
              </Select>
              <Select aria-label={t('reviews.store')} value={store} onChange={(e) => setStore(e.target.value)} className="h-7 text-xs">
                <option value="">{t('reviews.anyStore')}</option>
                {Object.entries(STORE).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v}
                  </option>
                ))}
              </Select>
            </>
          }
        />
        {loading ? (
          <div className="space-y-3 p-4">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-20" />
            ))}
          </div>
        ) : !items.length ? (
          <EmptyState
            icon={<Star className="h-4 w-4" />}
            title={t('reviews.none')}
            description={count ? undefined : t('reviews.noneBody')}
            action={
              !count && (
                <Link to="/integrations" className="text-xs font-medium text-accent hover:underline">
                  {t('empty.goIntegrations')} →
                </Link>
              )
            }
          />
        ) : (
          <ul className="mt-3 divide-y divide-border border-t border-border">
            {items.map((r) => (
              <Review
                key={r.id}
                review={r}
                app={apps?.find((a) => a.id === r.application_id)}
                onAnswered={(x) => setAnswered((a) => ({ ...a, [x.id]: x }))}
              />
            ))}
          </ul>
        )}
        {data && items.length < data.total && items.length >= PAGE && (
          <div className="flex justify-center border-t border-border p-3">
            <Button size="sm" loading={more} onClick={loadMore}>
              {t('reviews.more')}
            </Button>
          </div>
        )}
      </Card>
      <p className="mt-3 text-xs text-subtle">{t('reviews.note')}</p>
    </>
  )
}

function Review({ review: r, app, onAnswered }: { review: StoreReview; app?: Application; onAnswered: (r: StoreReview) => void }) {
  const { t } = useT()
  const toast = useToast()
  const owner = useIsOwner()
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState('')
  const [busy, setBusy] = useState(false)
  const max = MAX_REPLY[r.provider] ?? 350
  const send = async () => {
    setBusy(true)
    try {
      onAnswered(await api.replyToReview(r.id, text.trim()))
      setEditing(false)
      toast(t('reviews.replied'))
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy(false)
    }
  }
  return (
    <li className="p-4">
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-subtle">
        <Stars n={r.rating} />
        {app && (
          <span className="inline-flex items-center gap-1.5 text-muted">
            <AppIcon icon={app.icon} color={app.color} size="sm" />
            {app.name}
          </span>
        )}
        <Badge>{STORE[r.provider] ?? r.provider}</Badge>
        <span className="min-w-0 truncate">
          {[r.author, r.territory || r.language, r.app_version].filter(Boolean).join(' · ')}
        </span>
        <time className="ms-auto" dateTime={r.reviewed_at}>
          {formatDate(r.reviewed_at.slice(0, 10), true)}
        </time>
      </div>
      {r.title && <h3 className="mt-2 text-[13px] font-medium text-fg">{r.title}</h3>}
      <p className="mt-1 whitespace-pre-line break-words text-[13px] leading-relaxed text-muted" dir="auto">
        {r.body}
      </p>
      {r.reply && !editing && (
        <div className="mt-3 border-s-2 border-accent/50 ps-3 text-xs leading-relaxed">
          <p className="font-medium text-fg">
            {t('reviews.yourReply')}
            {r.replied_at && <span className="font-normal text-subtle"> · {formatDate(r.replied_at.slice(0, 10), true)}</span>}
          </p>
          <p className="mt-0.5 whitespace-pre-line text-muted" dir="auto">
            {r.reply}
          </p>
        </div>
      )}
      {editing ? (
        <div className="mt-3 space-y-2">
          <textarea
            autoFocus
            rows={3}
            maxLength={max}
            aria-label={t('reviews.yourReply')}
            value={text}
            onChange={(e) => setText(e.target.value)}
            className="w-full rounded-md border border-border-strong bg-surface-2 px-2.5 py-2 text-[13px] text-fg focus:border-accent/70 focus:outline-none focus:ring-2 focus:ring-accent/20"
          />
          <div className="flex flex-wrap items-center gap-2">
            <Button size="sm" variant="primary" loading={busy} disabled={!text.trim()} onClick={send}>
              {t('reviews.publish')}
            </Button>
            <Button size="sm" variant="ghost" onClick={() => setEditing(false)}>
              {t('common.cancel')}
            </Button>
            <span className="text-2xs text-subtle">{t('reviews.public')}</span>
            <span className="ms-auto text-2xs tabular text-subtle">
              {text.length}/{max}
            </span>
          </div>
        </div>
      ) : (
        owner &&
        !r.is_demo && (
          <Button
            size="sm"
            variant="ghost"
            className="mt-2"
            icon={<MessageSquareReply className="h-3.5 w-3.5" aria-hidden />}
            onClick={() => {
              setText(r.reply ?? '')
              setEditing(true)
            }}
          >
            {t(r.reply ? 'reviews.editReply' : 'reviews.reply')}
          </Button>
        )
      )}
    </li>
  )
}
