import { BarChart3, Filter, MoreHorizontal, Pencil, Plus, Search, Smartphone, Trash2 } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ApplicationFormModal } from '@/components/ApplicationForm'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { PageHeader } from '@/components/layout/PageHeader'
import { PlatformTags } from '@/components/PlatformTags'
import { AppIcon } from '@/components/ui/AppIcon'
import { Badge, StatusBadge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Input, Select } from '@/components/ui/Field'
import { Popover } from '@/components/ui/Popover'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { DataTable } from '@/components/ui/Table'
import { useFilters } from '@/context/FiltersContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { PLATFORMS } from '@/lib/catalog'
import { formatMoney, formatNumber } from '@/lib/format'
import type { Application } from '@/lib/types'

const PROVIDER_NAMES: Record<string, string> = {
  app_store_connect: 'App Store',
  google_play_console: 'Google Play',
  admob: 'AdMob',
  revenuecat: 'RevenueCat',
  stripe: 'Stripe',
  paddle: 'Paddle',
  lemon_squeezy: 'Lemon Squeezy',
  applovin_max: 'AppLovin MAX',
  levelplay: 'Unity LevelPlay',
}
const providerName = (p: string) => PROVIDER_NAMES[p] ?? p

export default function ApplicationsPage() {
  const { apps, appsError, invalidate } = useWorkspace()
  const { setAppId } = useFilters()
  const toast = useToast()
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [platform, setPlatform] = useState('')
  const [editing, setEditing] = useState<Application | null>(null)
  const [formOpen, setFormOpen] = useState(false)
  const [deleting, setDeleting] = useState<Application | null>(null)
  const { t, tx } = useT()

  const filtered =
    apps?.filter(
      (a) =>
        (!query || a.name.toLowerCase().includes(query.toLowerCase()) || a.category.toLowerCase().includes(query.toLowerCase()) || tx(`category.${a.category}`, a.category).toLowerCase().includes(query.toLowerCase())) &&
        (!platform || a.platforms.includes(platform as Application['platforms'][number])),
    ) ?? []

  const openCreate = () => {
    setEditing(null)
    setFormOpen(true)
  }

  return (
    <>
      <PageHeader
        title={t('apps.title')}
        description={t('apps.desc')}
        actions={
          <Button variant="primary" icon={<Plus className="h-3.5 w-3.5" aria-hidden />} onClick={openCreate}>
            {t('apps.add')}
          </Button>
        }
      />

      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
          <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute start-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-subtle" aria-hidden />
            <Input
              type="search"
              placeholder={t('apps.search')}
              aria-label={t('apps.searchLabel')}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className="ps-8"
            />
          </div>
          <div className="w-40">
            <Select aria-label={t('apps.platformFilter')} value={platform} onChange={(e) => setPlatform(e.target.value)}>
              <option value="">{t('apps.allPlatforms')}</option>
              {PLATFORMS.map((p) => (
                <option key={p.value} value={p.value}>
                  {p.label}
                </option>
              ))}
            </Select>
          </div>
          {apps && (
            <span className="ms-auto text-xs text-subtle">
              {t('apps.countOf', { shown: filtered.length, total: apps.length })}
            </span>
          )}
        </div>

        {appsError && !apps ? (
          <ErrorState error={appsError} onRetry={invalidate} />
        ) : !apps ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2, 3].map((i) => (
              <Skeleton key={i} className="h-10" />
            ))}
          </div>
        ) : apps.length === 0 ? (
          <EmptyState
            icon={<Smartphone className="h-4 w-4" />}
            title={t('apps.emptyTitle')}
            description={t('apps.emptyBody')}
            action={
              <Button variant="primary" icon={<Plus className="h-3.5 w-3.5" aria-hidden />} onClick={openCreate}>
                {t('apps.add')}
              </Button>
            }
            className="py-16"
          />
        ) : filtered.length === 0 ? (
          <EmptyState title={t('apps.noMatch')} description={t('apps.noMatchBody')} />
        ) : (
          <DataTable
            caption={t('apps.title')}
            rows={filtered}
            rowKey={(a) => a.id}
            onRowClick={(a) => navigate(`/applications/${a.id}`)}
            dense
            columns={[
              {
                key: 'name',
                header: t('col.application'),
                cell: (a) => (
                  <span className="flex items-center gap-3">
                    <AppIcon icon={a.icon} color={a.color} />
                    <span className="block min-w-0 max-w-[8rem] sm:max-w-[14rem] 2xl:max-w-[20rem]">
                      <Link
                        to={`/applications/${a.id}`}
                        onClick={(e) => e.stopPropagation()}
                        className="block truncate font-medium text-fg hover:underline"
                      >
                        {a.name}
                      </Link>
                      {/* The category has its own column on the widest screens; repeat it here only below that. */}
                      {a.bundle_id ? (
                        <span className="block truncate text-xs text-subtle">{a.bundle_id}</span>
                      ) : (
                        <span className="block truncate text-xs text-subtle 2xl:hidden">{tx(`category.${a.category}`, a.category)}</span>
                      )}
                    </span>
                  </span>
                ),
              },
              { key: 'platform', header: t('col.platforms'), hideBelow: 'xl', cell: (a) => <PlatformTags platforms={a.platforms} /> },
              { key: 'category', header: t('col.category'), hideBelow: '2xl', cell: (a) => <span className="text-muted">{tx(`category.${a.category}`, a.category)}</span> },
              {
                key: 'status',
                header: t('col.connection'),
                hideBelow: 'xl',
                cell: (a) => (
                  <span className="flex flex-wrap items-center gap-1.5">
                    <StatusBadge status={a.connection_status} />
                    {!a.is_demo && (
                      <Badge className="hidden 2xl:inline-flex">
                        {a.created_by ? t('apps.fromSync', { provider: providerName(a.created_by) }) : t('apps.userAdded')}
                      </Badge>
                    )}
                  </span>
                ),
              },
              {
                key: 'users',
                header: t('col.users'),
                align: 'right',
                hideBelow: 'sm',
                cell: (a) =>
                  a.users ? (
                    <span>
                      {formatNumber(a.users)}
                      <span className="block text-xs text-subtle">{t('apps.usersActive', { n: formatNumber(a.active_users_30d) })}</span>
                    </span>
                  ) : !a.is_demo && !a.sdk_connected ? (
                    // Users only come from the SDK inside the app: say so instead of a bare dash.
                    <Link
                      to={`/applications/${a.id}#sdk`}
                      onClick={(e) => e.stopPropagation()}
                      title={t('apps.sdkMissingHint')}
                      className="inline-flex flex-col items-end gap-0.5 hover:underline"
                    >
                      <Badge tone="warn">{t('apps.sdkMissing')}</Badge>
                      <span className="text-2xs text-accent">{t('apps.sdkSetup')}</span>
                    </Link>
                  ) : (
                    <span className="text-subtle">—</span>
                  ),
              },
              {
                key: 'revenue',
                header: t('col.revenue30'),
                align: 'right',
                cell: (a) => (a.locked ? <Badge>Pro</Badge> : a.connection_status === 'not_connected' ? <span className="text-subtle">—</span> : formatMoney(a.revenue_30d_minor, a.currency)),
              },
              {
                key: 'subs',
                header: t('col.activeSubs'),
                align: 'right',
                cell: (a) => (a.locked ? <Badge>Pro</Badge> : a.connection_status === 'not_connected' ? <span className="text-subtle">—</span> : formatNumber(a.active_subscriptions)),
              },
              {
                key: 'actions',
                header: <span className="sr-only">{t('col.actions')}</span>,
                align: 'right',
                className: 'w-10',
                cell: (a) => (
                  <div onClick={(e) => e.stopPropagation()}>
                    <Popover
                      className="w-44 p-1"
                      trigger={({ toggle, open }) => (
                        <button
                          type="button"
                          onClick={toggle}
                          aria-expanded={open}
                          aria-label={t('apps.actionsFor', { name: a.name })}
                          className="inline-flex h-7 w-7 items-center justify-center rounded-md text-subtle hover:bg-surface-3 hover:text-fg"
                        >
                          <MoreHorizontal className="h-4 w-4" />
                        </button>
                      )}
                    >
                      {(close) => (
                        <div role="menu" className="text-[13px]">
                          <MenuItem
                            icon={<BarChart3 className="h-3.5 w-3.5" />}
                            onClick={() => {
                              close()
                              navigate(`/applications/${a.id}`)
                            }}
                          >
                            {t('apps.viewAnalytics')}
                          </MenuItem>
                          <MenuItem
                            icon={<Filter className="h-3.5 w-3.5" />}
                            onClick={() => {
                              close()
                              if (a.locked) return navigate('/billing')
                              setAppId(a.id)
                              navigate('/')
                            }}
                          >
                            {t('apps.filterDashboard')}
                          </MenuItem>
                          <MenuItem
                            icon={<Pencil className="h-3.5 w-3.5" />}
                            onClick={() => {
                              close()
                              setEditing(a)
                              setFormOpen(true)
                            }}
                          >
                            {t('apps.editDetails')}
                          </MenuItem>
                          <MenuItem
                            danger
                            icon={<Trash2 className="h-3.5 w-3.5" />}
                            onClick={() => {
                              close()
                              setDeleting(a)
                            }}
                          >
                            {t('common.delete')}
                          </MenuItem>
                        </div>
                      )}
                    </Popover>
                  </div>
                ),
              },
            ]}
          />
        )}
      </Card>

      <ApplicationFormModal
        open={formOpen}
        app={editing}
        onClose={() => setFormOpen(false)}
        onSaved={(a) => {
          setFormOpen(false)
          invalidate()
          toast(editing ? t('apps.saved', { name: a.name }) : t('apps.added', { name: a.name }))
        }}
      />
      <ConfirmDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        title={t('apps.deleteTitle', { name: deleting?.name ?? t('apps.fallbackName') })}
        description={
          <>
            {t('apps.deleteBody')}
            {deleting?.is_demo && ` ${t('apps.deleteDemoHint')}`}
          </>
        }
        confirmLabel={t('apps.deleteConfirm')}
        onConfirm={async () => {
          if (!deleting) return
          await api.deleteApplication(deleting.id)
          invalidate()
          toast(t('apps.deleted', { name: deleting.name }))
        }}
      />
    </>
  )
}

function MenuItem({ icon, children, onClick, danger }: { icon: ReactNode; children: ReactNode; onClick: () => void; danger?: boolean }) {
  return (
    <button
      type="button"
      role="menuitem"
      onClick={onClick}
      className={`flex w-full items-center gap-2 rounded px-2 py-1.5 text-start hover:bg-surface-2 ${danger ? 'text-neg' : 'text-muted hover:text-fg'}`}
    >
      <span aria-hidden>{icon}</span>
      {children}
    </button>
  )
}
