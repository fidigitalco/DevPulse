import { ArrowLeft, Pencil, Plug, Trash2, Users } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ApplicationFormModal } from '@/components/ApplicationForm'
import { BarList } from '@/components/charts/BarList'
import { ChartCard } from '@/components/charts/ChartCard'
import { KpiGrid } from '@/components/charts/KpiCard'
import { SOURCE_SLOT, useChartTheme } from '@/components/charts/theme'
import { Waterfall } from '@/components/charts/Waterfall'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { useIsOwner } from '@/hooks/useIsOwner'
import { AppActionsCard } from '@/components/audience/AppActionsCard'
import { LockedCard } from '@/components/audience/ProGate'
import { SdkCard } from '@/components/audience/SdkCard'
import { PageHeader } from '@/components/layout/PageHeader'
import { PlatformTags } from '@/components/PlatformTags'
import { AppIcon } from '@/components/ui/AppIcon'
import { StatusBadge } from '@/components/ui/Badge'
import { Button, IconButton } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { useFilters } from '@/context/FiltersContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useMoneyFormatters } from '@/hooks/useAnalytics'
import { useT } from '@/i18n/I18nProvider'
import { api, ApiError } from '@/lib/api'
import { formatDate, formatNumber } from '@/lib/format'
import NotFoundPage from './NotFoundPage'

export default function ApplicationDetailPage() {
  const id = Number(useParams().id)
  const { query, setAppId } = useFilters()
  const { dataVersion, invalidate } = useWorkspace()
  const isOwner = useIsOwner()
  const toast = useToast()
  const navigate = useNavigate()
  const theme = useChartTheme()
  const { money, moneyAxis, count, countAxis, currency } = useMoneyFormatters()
  const [editOpen, setEditOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const { t, tx } = useT()

  const app = useApi(() => api.application(id), [id, dataVersion])
  const stats = useApi(
    () => api.applicationAnalytics(id, query),
    [id, query.preset, query.start, query.end, query.granularity, dataVersion],
  )

  if (!Number.isFinite(id) || (app.error instanceof ApiError && app.error.status === 404)) return <NotFoundPage what="application" />

  const a = app.data
  const back = (
    <IconButton label={t('apps.back')} onClick={() => navigate('/applications')} className="border border-border-strong">
      <ArrowLeft className="h-4 w-4 rtl:rotate-180" />
    </IconButton>
  )

  if (app.error && !a)
    return (
      <>
        <PageHeader title={t('col.application')} leading={back} />
        <Card>
          <ErrorState error={app.error} onRetry={app.reload} />
        </Card>
      </>
    )

  const s = stats.data
  return (
    <>
      <PageHeader
        leading={
          <>
            {back}
            {a ? <AppIcon icon={a.icon} color={a.color} size="lg" /> : <Skeleton className="h-11 w-11" />}
          </>
        }
        title={a?.name ?? <Skeleton className="h-5 w-32" />}
        description={a ? t('apps.platformCount', { category: tx(`category.${a.category}`, a.category), count: a.platforms.length }) : undefined}
        filters
        appFilter={false}
        fetching={stats.fetching && !stats.loading}
        actions={
          a && (
            <>
              <Button icon={<Pencil className="h-3.5 w-3.5" aria-hidden />} onClick={() => setEditOpen(true)}>
                {t('common.edit')}
              </Button>
              <Button variant="danger" icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />} onClick={() => setDeleteOpen(true)}>
                {t('common.delete')}
              </Button>
            </>
          )
        }
      />

      <div className="space-y-4">
        {a && (
          <Card>
            <CardHeader
              title={t('apps.usersTitle')}
              description={t('apps.usersDesc')}
              actions={
                <Button
                  icon={<Users className="h-3.5 w-3.5" aria-hidden />}
                  onClick={() => {
                    setAppId(a.id)
                    navigate('/users')
                  }}
                >
                  {t('apps.openUsers')}
                </Button>
              }
            />
            <dl className="grid grid-cols-2 gap-x-6 gap-y-3 p-4 text-[13px] sm:grid-cols-3">
              <Detail label={t('apps.usersTotal')}>
                <span className="text-lg font-semibold tabular-nums">{formatNumber(a.users)}</span>
              </Detail>
              <Detail label={t('apps.usersActive30')}>
                <span className="text-lg font-semibold tabular-nums">{formatNumber(a.active_users_30d)}</span>
              </Detail>
              {a.users === 0 && <p className="col-span-2 self-center text-xs text-subtle sm:col-span-1">{t('apps.usersNone')}</p>}
            </dl>
          </Card>
        )}
        {a?.locked ? (
          <LockedCard title={t('pro.lockedTitle', { module: a.name })} description={t('plan.freeDesc')} />
        ) : stats.error && !s ? (
          <Card>
            <ErrorState error={stats.error} onRetry={stats.reload} />
          </Card>
        ) : s && !s.status.has_data ? (
          <Card>
            <EmptyState
              icon={<Plug className="h-4 w-4" />}
              title={t('apps.noDataTitle')}
              description={
                a?.is_demo ? t('apps.noDataDemo') : t('apps.noDataUser')
              }
              action={
                <Link to="/integrations" className="inline-flex h-8 items-center rounded-md border border-border-strong bg-surface-2 px-3 text-[13px] hover:bg-surface-3">
                  {t('apps.viewIntegrations')}
                </Link>
              }
              className="py-14"
            />
          </Card>
        ) : (
          <>
            <KpiGrid kpis={s?.kpis} currency={currency} period={s?.period} loading={stats.loading} />
            {s?.store_kpis && s.store_kpis.length > 0 && (
              <section aria-label={t('apps.storeTitle')} className="space-y-2">
                <h2 className="text-xs font-medium text-muted">{t('apps.storeTitle')}</h2>
                <KpiGrid kpis={s.store_kpis} currency={currency} period={s.period} count={4} />
              </section>
            )}
            <div className="grid gap-4 xl:grid-cols-3">
              <ChartCard
                className="xl:col-span-2"
                title={t('dash.revenue')}
                description={t('apps.revenueDesc')}
                data={s?.series}
                series={[
                  { key: 'gross', label: t('series.gross'), slot: 0 },
                  { key: 'net', label: t('series.net'), slot: 1 },
                ]}
                kind="area"
                format={money}
                formatAxis={moneyAxis}
                loading={stats.loading}
              />
              <Card>
                <CardHeader title={t('dash.sources')} />
                <div className="p-4">
                  {stats.loading || !s ? (
                    <Skeleton className="h-28" />
                  ) : (
                    <BarList items={s.breakdowns.sources} format={money} labelPrefix="source" colorFor={(i) => theme.series[SOURCE_SLOT[i.key] ?? 0]} />
                  )}
                </div>
                <div className="border-t border-border px-4 pb-4 pt-3.5">
                  <h3 className="mb-3 text-[13px] font-medium">{t('dash.grossToNet')}</h3>
                  {stats.loading || !s ? <Skeleton className="h-32" /> : <Waterfall items={s.breakdowns.waterfall ?? []} format={money} />}
                </div>
              </Card>
            </div>
            <div className="grid gap-4 xl:grid-cols-2">
              <ChartCard
                title={t('series.downloads')}
                showGranularity={false}
                data={s?.series}
                series={[{ key: 'downloads', label: t('series.downloads'), slot: 1 }]}
                kind="bar"
                format={count}
                formatAxis={countAxis}
                loading={stats.loading}
                height={220}
              />
              <ChartCard
                title={t('series.dau')}
                showGranularity={false}
                description={t('apps.dauDesc')}
                data={s?.series}
                series={[{ key: 'active_users', label: t('series.dau'), slot: 3 }]}
                kind="line"
                format={count}
                formatAxis={countAxis}
                loading={stats.loading}
                height={220}
              />
            </div>
          </>
        )}

        <Card>
          <CardHeader title={t('apps.details')} />
          {a ? (
            <dl className="grid gap-x-6 gap-y-4 p-4 text-[13px] sm:grid-cols-2 lg:grid-cols-4">
              <Detail label={t('col.connection')}>
                <StatusBadge status={a.connection_status} />
              </Detail>
              <Detail label={t('col.platforms')}>
                <PlatformTags platforms={a.platforms} />
              </Detail>
              <Detail label={t('apps.bundle')}>
                <span className="font-mono text-xs">{a.bundle_id ?? '—'}</span>
              </Detail>
              <Detail label={t('apps.addedOn')}>{formatDate(a.created_at.slice(0, 10), true)}</Detail>
            </dl>
          ) : (
            <Skeleton className="m-4 h-12" />
          )}
        </Card>
        {a && <SdkCard appId={a.id} isDemo={a.is_demo} />}
        {a && isOwner && <AppActionsCard appId={a.id} isDemo={a.is_demo} />}
      </div>

      <ApplicationFormModal
        open={editOpen}
        app={a}
        onClose={() => setEditOpen(false)}
        onSaved={(saved) => {
          setEditOpen(false)
          invalidate()
          toast(t('apps.saved', { name: saved.name }))
        }}
      />
      <ConfirmDialog
        open={deleteOpen}
        onClose={() => setDeleteOpen(false)}
        title={t('apps.deleteTitle', { name: a?.name ?? t('apps.fallbackName') })}
        description={t('apps.deleteBody')}
        confirmLabel={t('apps.deleteConfirm')}
        onConfirm={async () => {
          await api.deleteApplication(id)
          toast(t('apps.deleted', { name: a?.name ?? t('apps.fallbackName') }))
          navigate('/applications', { replace: true })
          // Refresh shared data after this page unmounts so it doesn't refetch the deleted app.
          setTimeout(invalidate, 0)
        }}
      />
    </>
  )
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="mb-1 text-xs text-subtle">{label}</dt>
      <dd className="text-fg">{children}</dd>
    </div>
  )
}
