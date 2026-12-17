import { ChevronLeft, ChevronRight, Search, Trash2, Users } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { PlatformIcon, PremiumBadge } from '@/components/audience/labels'
import { ProGate } from '@/components/audience/ProGate'
import { AppProfileSection } from '@/components/audience/AppProfileSection'
import { UserAdminActions } from '@/components/audience/UserAdminActions'
import { StatGrid, StatTile } from '@/components/audience/StatTile'
import { BarList } from '@/components/charts/BarList'
import { Legend, TrendChart } from '@/components/charts/TrendChart'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { PageHeader } from '@/components/layout/PageHeader'
import { Badge } from '@/components/ui/Badge'
import { Button, IconButton } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Input, Select } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { DataTable } from '@/components/ui/Table'
import { useFilters } from '@/context/FiltersContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { countryName, flag, platformLabel, providerLabel, toBreakdown } from '@/lib/audience'
import { formatBytes, formatDateTime, formatNumber, timeAgo } from '@/lib/format'
import type { AppUser } from '@/lib/types'

export default function UsersPage() {
  const { t } = useT()
  return (
    <>
      <PageHeader title={t('users.title')} description={t('users.desc')} filters dateFilter={false} />
      <ProGate feature="users">
        <UsersContent />
      </ProGate>
    </>
  )
}

type Status = 'all' | 'active' | 'inactive' | 'blocked'
type Sort = 'last_seen' | 'first_seen' | 'sessions' | 'name' | 'saves' | 'folders' | 'reminders' | 'storage_bytes'
const SORTS: Sort[] = ['last_seen', 'first_seen', 'sessions', 'name', 'saves', 'folders', 'reminders', 'storage_bytes']

function UsersContent() {
  const { appId } = useFilters()
  const { dataVersion } = useWorkspace()
  const { t, tx, lang } = useT()
  // /users?q=… opens the list on one account (the Logs page links here).
  const [q, setQ] = useState(() => new URLSearchParams(window.location.search).get('q') ?? '')
  const [query, setQuery] = useState(q)
  const [platform, setPlatform] = useState('')
  const [country, setCountry] = useState('')
  const [provider, setProvider] = useState('')
  const [premium, setPremium] = useState('')
  const [status, setStatus] = useState<Status>('all')
  const [sort, setSort] = useState<Sort>('last_seen')
  const [page, setPage] = useState(1)
  const [openId, setOpenId] = useState<number | null>(null)
  const [version, setVersion] = useState(0)

  useEffect(() => {
    const id = setTimeout(() => setQuery(q), 300)
    return () => clearTimeout(id)
  }, [q])
  useEffect(() => setPage(1), [appId, query, platform, country, provider, premium, status, sort])

  const stats = useApi(() => api.audienceStats(appId), [appId, dataVersion, version])
  const deleted = useApi(() => api.deletedUsers(appId), [appId, dataVersion, version])
  const list = useApi(
    () => api.audienceUsers({ app_id: appId, q: query, platform, country, provider, premium, status, sort, page, per_page: 25 }),
    [appId, query, platform, country, provider, premium, status, sort, page, dataVersion, version],
  )
  const s = stats.data
  // A country or sign-in method of the previous application may not exist in this one.
  useEffect(() => {
    setCountry('')
    setProvider('')
  }, [appId])
  const unknown = t('users.unknown')
  // Apps that report activity (saves, folders…) get those columns and sorts, like their own panel.
  const hasActivity = !!list.data?.items.some((u) => u.activity && Object.keys(u.activity).length > 0) || ['saves', 'folders', 'reminders', 'storage_bytes'].includes(sort)

  return (
    <div className="space-y-4">
      <StatGrid>
        <StatTile label={t('users.total')} value={formatNumber(s?.total)} loading={!s} />
        <StatTile
          label={t('users.active')}
          value={formatNumber(s?.active)}
          hint={s && t('users.activeHint', { days: s.active_window_days })}
          tone="pos"
          loading={!s}
        />
        <StatTile label={t('users.new30')} value={formatNumber(s?.new_30d)} loading={!s} />
        <StatTile label={t('users.pro')} value={formatNumber(s?.pro)} tone="accent" loading={!s} />
        <StatTile label={t('users.blocked')} value={formatNumber(s?.blocked)} tone={s?.blocked ? 'neg' : undefined} loading={!s} />
        <StatTile label={t('users.deleted')} value={formatNumber(s?.deleted)} tone={s?.deleted ? 'neg' : undefined} loading={!s} />
      </StatGrid>

      {stats.error && !s ? (
        <Card>
          <ErrorState error={stats.error} onRetry={stats.reload} />
        </Card>
      ) : (
        <>
          <Card>
            <CardHeader title={t('users.dailyTitle')} description={t('users.dailyDesc')} />
            <div className="px-4 pb-4 pt-3">
              {!s ? (
                <Skeleton className="h-56 w-full" />
              ) : (
                <>
                  <div className="mb-3">
                    <Legend
                      series={[
                        { key: 'active', label: t('users.seriesActive'), slot: 0 },
                        { key: 'signups', label: t('users.seriesSignups'), slot: 1 },
                      ]}
                    />
                  </div>
                  <TrendChart
                    data={s.daily.map((d) => ({ bucket: d.day, values: { active: d.active, signups: d.signups } }))}
                    series={[
                      { key: 'active', label: t('users.seriesActive'), slot: 0 },
                      { key: 'signups', label: t('users.seriesSignups'), slot: 1 },
                    ]}
                    kind="line"
                    granularity="day"
                    format={(v) => formatNumber(v)}
                    formatAxis={(v) => formatNumber(v, { compact: true })}
                    height={220}
                    ariaLabel={t('users.dailyTitle')}
                  />
                </>
              )}
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-3">
            <Card>
              <CardHeader title={t('users.byPlatform')} />
              <div className="p-4">
                <BarList
                  showChange={false}
                  format={(v) => formatNumber(v)}
                  items={toBreakdown((s?.platform ?? []).map((b) => ({ key: b.key, value: b.users, label: platformLabel(b.key, unknown) })))}
                />
              </div>
            </Card>
            <Card>
              <CardHeader title={t('users.byCountry')} />
              <div className="p-4">
                <BarList
                  showChange={false}
                  format={(v) => formatNumber(v)}
                  items={toBreakdown(
                    (s?.country ?? []).map((b) => ({
                      key: b.key,
                      value: b.users,
                      label: b.key ? `${flag(b.key)} ${countryName(b.key, lang.code)}` : unknown,
                    })),
                    { limit: 12, otherLabel: t('users.otherCountries') },
                  )}
                />
              </div>
            </Card>
            <Card>
              <CardHeader title={t('users.bySignIn')} />
              <div className="p-4">
                <BarList
                  showChange={false}
                  format={(v) => formatNumber(v)}
                  items={toBreakdown((s?.provider ?? []).map((b) => ({ key: b.key, value: b.users, label: providerLabel(b.key, unknown) })))}
                />
              </div>
            </Card>
          </div>

          {s && s.versions.length > 0 && (
            <Card>
              <CardHeader title={t('users.versions')} description={t('users.versionsDesc')} />
              <div className="grid gap-4 p-4 md:grid-cols-3">
                {s.versions.map((pv) => (
                  <div key={pv.platform}>
                    <div className="mb-2 flex items-center gap-1.5 text-xs font-medium text-muted">
                      <PlatformIcon platform={pv.platform} />
                      {platformLabel(pv.platform, unknown)}
                      <span className="ms-auto tabular text-subtle">{formatNumber(pv.users)}</span>
                    </div>
                    <BarList
                      showChange={false}
                      format={(v) => formatNumber(v)}
                      items={toBreakdown(
                        pv.versions.map((v) => ({ key: v.version, value: v.users, label: v.version || t('users.noVersion') })),
                        { limit: 6, otherLabel: t('users.otherVersions') },
                      )}
                    />
                  </div>
                ))}
              </div>
            </Card>
          )}
        </>
      )}

      <Card>
        <div className="flex flex-wrap items-center gap-2 border-b border-border p-3">
          <div className="relative min-w-[200px] flex-1 sm:max-w-xs">
            <Search className="pointer-events-none absolute start-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-subtle" aria-hidden />
            <Input
              type="search"
              placeholder={t('users.search')}
              aria-label={t('users.search')}
              value={q}
              onChange={(e) => setQ(e.target.value)}
              className="ps-8"
            />
          </div>
          <div className="w-36">
            <Select aria-label={t('users.platform')} value={platform} onChange={(e) => setPlatform(e.target.value)}>
              <option value="">{t('users.allPlatforms')}</option>
              <option value="ios">iOS</option>
              <option value="android">Android</option>
              <option value="web">Web</option>
            </Select>
          </div>
          <div className="w-44">
            <Select aria-label={t('users.colCountry')} value={country} onChange={(e) => setCountry(e.target.value)}>
              <option value="">{t('users.allCountries')}</option>
              {(s?.country ?? []).map((b) => (
                <option key={b.key} value={b.key || 'unknown'}>
                  {b.key ? `${flag(b.key)} ${countryName(b.key, lang.code)}` : unknown} ({formatNumber(b.users)})
                </option>
              ))}
            </Select>
          </div>
          <div className="w-44">
            <Select aria-label={t('users.signIn')} value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="">{t('users.allSignIns')}</option>
              {(s?.provider ?? []).map((b) => (
                <option key={b.key} value={b.key || 'unknown'}>
                  {providerLabel(b.key, unknown)} ({formatNumber(b.users)})
                </option>
              ))}
            </Select>
          </div>
          <div className="w-36">
            <Select aria-label={t('users.plan')} value={premium} onChange={(e) => setPremium(e.target.value)}>
              <option value="">{t('users.allPlans')}</option>
              <option value="true">{t('users.premiumOnly')}</option>
              <option value="false">{t('users.freeOnly')}</option>
            </Select>
          </div>
          <Segmented
            label={t('users.status')}
            value={status}
            onChange={setStatus}
            options={[
              { value: 'all', label: t('users.statusAll') },
              { value: 'active', label: t('users.statusActive') },
              { value: 'inactive', label: t('users.statusInactive') },
              { value: 'blocked', label: t('users.statusBlocked') },
            ]}
          />
          <div className="w-44">
            <Select aria-label={t('users.sortBy')} value={sort} onChange={(e) => setSort(e.target.value as Sort)}>
              {SORTS.filter((k) => !['saves', 'folders', 'reminders', 'storage_bytes'].includes(k) || hasActivity).map((k) => (
                <option key={k} value={k}>
                  {t(`users.sort.${k}`)}
                </option>
              ))}
            </Select>
          </div>
          {list.data && <span className="ms-auto text-xs text-subtle">{t('users.count', { n: formatNumber(list.data.total) })}</span>}
        </div>
        {list.error && !list.data ? (
          <ErrorState error={list.error} onRetry={list.reload} />
        ) : !list.data ? (
          <div className="space-y-2 p-4">
            {[0, 1, 2, 3, 4].map((i) => (
              <Skeleton key={i} className="h-9" />
            ))}
          </div>
        ) : list.data.items.length === 0 ? (
          q || platform || country || provider || premium || status !== 'all' ? (
            <EmptyState
              icon={<Users className="h-4 w-4" />}
              title={t('users.noMatch')}
              description={t('users.noMatchBody')}
              action={
                <Button
                  size="sm"
                  onClick={() => {
                    setQ('')
                    setQuery('')
                    setPlatform('')
                    setCountry('')
                    setProvider('')
                    setPremium('')
                    setStatus('all')
                  }}
                >
                  {t('users.clearFilters')}
                </Button>
              }
              className="py-14"
            />
          ) : (
            <EmptyState icon={<Users className="h-4 w-4" />} title={t('users.emptyTitle')} description={t('users.emptyBody')} className="py-14" />
          )
        ) : (
          <>
            <DataTable<AppUser>
              caption={t('users.title')}
              rows={list.data.items}
              rowKey={(u) => u.id}
              onRowClick={(u) => setOpenId(u.id)}
              columns={[
                {
                  key: 'user',
                  header: t('users.colUser'),
                  cell: (u) => (
                    <div className="min-w-0">
                      <div className="flex items-center gap-1.5 font-medium text-fg">
                        <span className="max-w-[14rem] truncate">{u.name || u.email || u.external_id}</span>
                        {u.premium && <PremiumBadge source={u.premium_source} label={t(`users.premium.${u.premium_source || 'store'}`)} />}
                        {u.blocked && <Badge tone="neg">{t('users.statusBlocked')}</Badge>}
                      </div>
                      <div className="max-w-[16rem] truncate text-2xs text-subtle">{u.email || u.external_id}</div>
                    </div>
                  ),
                },
                {
                  key: 'platform',
                  header: t('users.colPlatform'),
                  cell: (u) => (
                    <span className="inline-flex items-center gap-1.5 text-muted">
                      <PlatformIcon platform={u.platform} />
                      {platformLabel(u.platform, unknown)}
                      {u.app_version && <span className="text-2xs text-subtle">{u.app_version}</span>}
                    </span>
                  ),
                },
                { key: 'country', header: t('users.colCountry'), hideBelow: 'md', cell: (u) => (u.country ? <span title={u.country}>{`${flag(u.country)} ${countryName(u.country, lang.code)}`}</span> : '—') },
                { key: 'source', header: t('users.colSource'), hideBelow: 'lg', cell: (u) => (u.source ? tx(`sources.name.${u.source}`, u.source) : '—') },
                { key: 'app', header: t('users.colApp'), hideBelow: 'lg', cell: (u) => u.application },
                { key: 'sessions', header: t('users.colSessions'), align: 'right', hideBelow: 'md', cell: (u) => formatNumber(u.sessions) },
                ...(hasActivity
                  ? [
                      {
                        key: 'activity',
                        header: t('users.colActivity'),
                        hideBelow: 'lg' as const,
                        cell: (u: AppUser) => (
                          <span className="flex flex-wrap gap-1">
                            {u.activity?.saves !== undefined && <Badge>{t('users.savesN', { n: formatNumber(u.activity.saves) })}</Badge>}
                            {u.activity?.folders !== undefined && <Badge>{t('users.foldersN', { n: formatNumber(u.activity.folders) })}</Badge>}
                            {u.activity?.reminders !== undefined && (
                              <span title={t('users.remindersHint')}>
                                <Badge>{t('users.remindersN', { n: formatNumber(u.activity.reminders) })}</Badge>
                              </span>
                            )}
                          </span>
                        ),
                      },
                      {
                        key: 'storage',
                        header: t('users.colStorage'),
                        align: 'right' as const,
                        hideBelow: 'lg' as const,
                        cell: (u: AppUser) =>
                          u.activity?.storage_bytes ? (
                            formatBytes(u.activity.storage_bytes)
                          ) : u.activity?.saves ? (
                            <span className="text-subtle">{t('users.linksOnly')}</span>
                          ) : (
                            <span className="text-subtle">—</span>
                          ),
                      },
                    ]
                  : []),
                {
                  key: 'seen',
                  header: t('users.colLastSeen'),
                  align: 'right',
                  cell: (u) => (
                    <span className="inline-flex items-center gap-1.5">
                      {u.active && <span className="h-1.5 w-1.5 rounded-full bg-pos" aria-label={t('users.statusActive')} />}
                      {timeAgo(u.last_seen_at)}
                    </span>
                  ),
                },
              ]}
            />
            {list.data.pages > 1 && (
              <div className="flex items-center justify-end gap-2 border-t border-border px-4 py-2 text-xs text-subtle">
                {t('users.pageOf', { page: list.data.page, pages: list.data.pages })}
                <IconButton label={t('users.prev')} disabled={page <= 1} onClick={() => setPage((p) => p - 1)}>
                  <ChevronLeft className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden />
                </IconButton>
                <IconButton label={t('users.next')} disabled={page >= list.data.pages} onClick={() => setPage((p) => p + 1)}>
                  <ChevronRight className="h-3.5 w-3.5 rtl:rotate-180" aria-hidden />
                </IconButton>
              </div>
            )}
          </>
        )}
      </Card>

      {deleted.data && deleted.data.total > 0 && (
        <div className="grid gap-4 lg:grid-cols-3">
          <Card>
            <CardHeader title={t('users.deletedTitle')} description={t('users.deletedDesc', { n: deleted.data.last_30_days })} />
            <div className="p-4">
              {/* Who deleted: the person, an admin, or a merge into another account. */}
              <div className="mb-4 grid grid-cols-3 gap-2 text-center">
                {(['self', 'admin', 'merge'] as const).map((k) => (
                  <div key={k} className="rounded-md border border-border bg-surface-2/50 p-2">
                    <div className="text-base font-semibold tabular text-fg">{formatNumber(deleted.data!.by_source?.[k] ?? 0)}</div>
                    <div className="text-2xs text-subtle">{t(`users.deletedBy.${k}`)}</div>
                  </div>
                ))}
              </div>
              {!!deleted.data.by_admin?.length && (
                <div className="mb-4 flex flex-wrap items-center gap-1.5 text-2xs text-subtle">
                  {t('users.adminsWhoDeleted')}
                  {deleted.data.by_admin.map((a) => (
                    <Badge key={a.name} tone="neg">
                      {a.name} · {formatNumber(a.count)}
                    </Badge>
                  ))}
                </div>
              )}
              <BarList
                showChange={false}
                format={(v) => formatNumber(v)}
                items={toBreakdown(
                  Object.entries(deleted.data.by_reason)
                    .sort((a, b) => b[1] - a[1])
                    .map(([k, v]) => ({ key: k, value: v, label: t(`users.reason.${k || 'none'}` as 'users.reason.none') })),
                )}
              />
            </div>
          </Card>
          <Card className="lg:col-span-2">
            <CardHeader title={t('users.recentDeletions')} />
            <DataTable
              caption={t('users.recentDeletions')}
              rows={deleted.data.items.slice(0, 8)}
              rowKey={(d) => d.id}
              columns={[
                { key: 'when', header: t('users.colDeleted'), cell: (d) => formatDateTime(d.deleted_at) },
                { key: 'reason', header: t('users.colReason'), cell: (d) => t(`users.reason.${d.reason || 'none'}` as 'users.reason.none') },
                { key: 'platform', header: t('users.colPlatform'), hideBelow: 'md', cell: (d) => platformLabel(d.platform, unknown) },
                {
                  key: 'by',
                  header: t('users.colDeletedBy'),
                  cell: (d) =>
                    d.deleted_source === 'admin' ? (
                      <Badge tone="neg">{d.deleted_by || t('users.deletedByAdmin')}</Badge>
                    ) : d.deleted_source === 'merge' ? (
                      <Badge tone="info">{t('users.deletedByMerge')}</Badge>
                    ) : (
                      <Badge>{t('users.deletedBySelf')}</Badge>
                    ),
                },
                { key: 'via', header: t('users.colVia'), hideBelow: 'lg', cell: (d) => (d.via ? tx(`users.via.${d.via}`, d.via) : '—') },
                { key: 'pro', header: t('users.colWasPro'), hideBelow: 'md', cell: (d) => (d.was_premium ? <Badge tone="accent">Pro</Badge> : '—') },
              ]}
            />
          </Card>
        </div>
      )}

      <UserDrawer id={openId} onClose={() => setOpenId(null)} onErased={() => setVersion((v) => v + 1)} />
    </div>
  )
}

function UserDrawer({ id, onClose, onErased }: { id: number | null; onClose: () => void; onErased: () => void }) {
  const { t, tx, lang } = useT()
  const toast = useToast()
  const [confirm, setConfirm] = useState(false)
  const profile = useApi(() => (id ? api.audienceUser(id) : Promise.resolve(undefined)), [id])
  const u = id ? profile.data : undefined
  // The app's own view of the account, live from its admin connector (when it has one).
  const live = useApi(
    () => (id && u?.id === id && u.actions_available ? api.appProfile(id) : Promise.resolve(undefined)),
    [id, u?.id, u?.actions_available, u?.blocked, u?.premium, u?.premium_until],
  )
  const unknown = t('users.unknown')
  const row = (label: string, value: ReactNode) => (
    <div className="flex justify-between gap-4 py-1.5 text-[13px]">
      <span className="text-subtle">{label}</span>
      <span className="min-w-0 truncate text-end text-fg">{value || '—'}</span>
    </div>
  )
  return (
    <>
      <Modal open={id !== null} onClose={onClose} title={u ? u.name || u.email || u.external_id : t('users.profile')} size="lg">
        {!u || u.id !== id ? (
          <div className="space-y-2">
            <Skeleton className="h-6 w-1/2" />
            <Skeleton className="h-40" />
          </div>
        ) : (
          <div className="space-y-5">
            <div className="flex flex-wrap gap-1.5">
              {u.premium && <PremiumBadge source={u.premium_source} label={t(`users.premium.${u.premium_source || 'store'}`)} />}
              <Badge tone={u.active ? 'pos' : 'neutral'}>{u.active ? t('users.statusActive') : t('users.statusInactive')}</Badge>
              {u.blocked ? (
                <Badge tone="neg">{t('users.statusBlocked')}</Badge>
              ) : (
                !u.is_demo && <Badge tone="pos">{t('users.accountOpen')}</Badge>
              )}
              {u.is_demo && <Badge tone="warn">{t('demo.badge')}</Badge>}
            </div>
            <div className="grid gap-x-8 sm:grid-cols-2">
              <div className="divide-y divide-border">
                {row(t('users.email'), u.email)}
                {row(t('users.externalId'), <code className="text-xs">{u.external_id}</code>)}
                {row(t('users.colApp'), u.application)}
                {row(t('users.colPlatform'), `${platformLabel(u.platform, unknown)} ${u.app_version}`)}
                {row(t('users.device'), u.device)}
                {row(t('users.colCountry'), u.country ? `${flag(u.country)} ${countryName(u.country, lang.code)}` : '')}
              </div>
              <div className="divide-y divide-border">
                {row(t('users.signIn'), providerLabel(u.auth_provider))}
                {row(t('users.colSource'), [u.source && tx(`sources.name.${u.source}`, u.source), u.campaign].filter(Boolean).join(' · '))}
                {row(t('users.firstSeen'), formatDateTime(u.first_seen_at))}
                {row(t('users.colLastSeen'), formatDateTime(u.last_seen_at))}
                {row(t('users.colSessions'), formatNumber(u.sessions))}
                {row(t('users.pushDevices'), formatNumber(u.push_devices))}
              </div>
            </div>
            {u.premium_until && <p className="text-xs text-subtle">{t('users.premiumUntil', { date: formatDateTime(u.premium_until) })}</p>}

            {Object.keys(u.event_counts).length > 0 && (
              <section>
                <h3 className="mb-2 text-xs font-medium text-muted">{t('users.events')}</h3>
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(u.event_counts).map(([name, n]) => (
                    <Badge key={name}>
                      {name} · {formatNumber(n)}
                    </Badge>
                  ))}
                </div>
                <ul className="mt-3 max-h-40 space-y-1 overflow-y-auto text-xs text-muted">
                  {u.events.map((e, i) => (
                    <li key={i} className="flex justify-between gap-3">
                      <code>{e.name}</code>
                      <span className="text-subtle">{formatDateTime(e.at)}</span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {u.crashes.length > 0 && (
              <section>
                <h3 className="mb-2 text-xs font-medium text-muted">{t('users.crashes')}</h3>
                <ul className="space-y-1 text-xs">
                  {u.crashes.map((c, i) => (
                    <li key={i} className="flex justify-between gap-3">
                      <span className="truncate text-neg">{c.title}</span>
                      <span className="shrink-0 text-subtle">
                        {c.app_version} · {formatDateTime(c.at)}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {u.feedback.length > 0 && (
              <section>
                <h3 className="mb-2 text-xs font-medium text-muted">{t('users.feedback')}</h3>
                <ul className="space-y-2 text-[13px]">
                  {u.feedback.map((f) => (
                    <li key={f.id} className="rounded-md border border-border bg-surface-2 p-2.5">
                      <div className="mb-1 text-2xs text-subtle">
                        {t(`feedback.cat.${f.category}` as 'feedback.cat.other')} · {formatDateTime(f.at)}
                      </div>
                      {f.message}
                    </li>
                  ))}
                </ul>
              </section>
            )}
            {Object.keys(u.properties).length > 0 && (
              <section>
                <h3 className="mb-2 text-xs font-medium text-muted">{t('users.properties')}</h3>
                <pre className="scrollbar-thin max-h-40 overflow-auto rounded-md bg-surface-2 p-3 text-2xs text-muted">
                  {JSON.stringify(u.properties, null, 2)}
                </pre>
              </section>
            )}
            <AppProfileSection data={live.data} loading={live.loading} />
            <UserAdminActions
              user={u}
              live={live.data?.profile}
              onChanged={() => {
                profile.reload()
                onErased()
              }}
              onDeleted={() => {
                onClose()
                onErased()
              }}
            />
            <div className="flex items-center justify-end gap-3 border-t border-border pt-4">
              <span className="text-2xs text-subtle">{t('users.eraseHint')}</span>
              <Button size="sm" icon={<Trash2 className="h-3.5 w-3.5" aria-hidden />} onClick={() => setConfirm(true)}>
                {t('users.erase')}
              </Button>
            </div>
          </div>
        )}
      </Modal>
      <ConfirmDialog
        open={confirm}
        onClose={() => setConfirm(false)}
        title={t('users.eraseTitle')}
        description={t('users.eraseBody')}
        confirmLabel={t('users.erase')}
        danger
        onConfirm={async () => {
          if (!id) return
          await api.eraseAudienceUser(id)
          toast(t('users.erased'))
          setConfirm(false)
          onClose()
          onErased()
        }}
      />
    </>
  )
}
