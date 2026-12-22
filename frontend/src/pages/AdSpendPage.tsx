import { FileUp, Plus, Target, Trash2 } from 'lucide-react'
import { useRef, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { Assumptions } from '@/components/Assumptions'
import { BarList } from '@/components/charts/BarList'
import { ChartCard } from '@/components/charts/ChartCard'
import { KpiGrid } from '@/components/charts/KpiCard'
import { useChartTheme } from '@/components/charts/theme'
import { Waterfall } from '@/components/charts/Waterfall'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { PageHeader } from '@/components/layout/PageHeader'
import { AppIcon } from '@/components/ui/AppIcon'
import { Button, IconButton } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input, Select } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { DataTable } from '@/components/ui/Table'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useAnalytics, useMoneyFormatters } from '@/hooks/useAnalytics'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatNumber, formatPercent, toIsoDate, toMajor } from '@/lib/format'
import type { Application, BreakdownItem, SpendImportResult } from '@/lib/types'

const CHANNELS = ['TikTok Ads', 'Reddit Ads', 'X Ads', 'Snapchat Ads', 'YouTube', 'Influencer', 'Newsletter']

export default function AdSpendPage() {
  const { data, error, loading, fetching, reload } = useAnalytics(api.adSpend)
  const { money, moneyAxis, currency } = useMoneyFormatters()
  const { apps, invalidate } = useWorkspace()
  const theme = useChartTheme()
  const toast = useToast()
  const { t } = useT()
  const [dialog, setDialog] = useState<'add' | 'import' | null>(null)
  const [removing, setRemoving] = useState<BreakdownItem | null>(null)
  const byId = new Map(apps?.map((a) => [String(a.id), a]))
  const num = (r: BreakdownItem, k: string) => (r.extra[k] == null ? null : Number(r.extra[k]))
  const cpi = (r: BreakdownItem) => (num(r, 'cpi') === null ? '—' : money(num(r, 'cpi')!))
  const signed = (v: number) => <span className={v < 0 ? 'font-medium text-neg' : 'font-medium'}>{v < 0 ? `−${money(-v)}` : money(v)}</span>

  const assign = async (id: string, app: string) => {
    try {
      await api.assignCampaign(Number(id), app ? Number(app) : null)
      invalidate()
    } catch (e) {
      toast((e as Error).message, 'error')
    }
  }

  const buttons = (
    <>
      <Button icon={<FileUp className="h-3.5 w-3.5" aria-hidden />} onClick={() => setDialog('import')}>
        {t('spend.import')}
      </Button>
      <Button variant="primary" icon={<Plus className="h-3.5 w-3.5" aria-hidden />} onClick={() => setDialog('add')}>
        {t('spend.add')}
      </Button>
    </>
  )
  const done = () => {
    setDialog(null)
    invalidate()
  }
  const dialogs = (
    <>
      <AddSpend open={dialog === 'add'} apps={apps ?? []} onClose={() => setDialog(null)} onDone={done} />
      <ImportSpend open={dialog === 'import'} apps={apps ?? []} onClose={() => setDialog(null)} onDone={invalidate} />
    </>
  )
  const header = <PageHeader title={t('nav.adSpend')} description={t('spend.desc')} filters fetching={fetching && !loading} actions={buttons} />
  if (error && !data)
    return (
      <>
        {header}
        <Card>
          <ErrorState error={error} onRetry={reload} />
        </Card>
      </>
    )
  const campaigns = data?.breakdowns.campaigns ?? []
  const nothing = !!data && !data.kpis.some((k) => k.key === 'ad_spend' && (k.value || k.previous))
  if (nothing)
    return (
      <>
        {header}
        <Card>
          <EmptyState
            icon={<Target className="h-4 w-4" />}
            title={t('spend.none')}
            description={t('spend.noneBody')}
            className="py-16"
            action={
              <Link to="/integrations" className="inline-flex h-8 items-center rounded-md bg-accent px-3 text-[13px] font-medium text-accent-fg hover:bg-accent/90">
                {t('empty.goIntegrations')}
              </Link>
            }
          />
        </Card>
        {dialogs}
      </>
    )

  return (
    <>
      {header}
      <div className="space-y-4">
        <KpiGrid kpis={data?.kpis} currency={currency} period={data?.period} loading={loading} />
        <div className="grid gap-4 xl:grid-cols-3">
          <ChartCard
            className="xl:col-span-2"
            title={t('spend.chart')}
            description={t('spend.chartDesc')}
            data={data?.series}
            series={[
              { key: 'net', label: t('series.net'), slot: 1 },
              { key: 'spend', label: t('kpi.ad_spend'), slot: 2 },
              { key: 'after', label: t('kpi.after_ad_spend'), slot: 0 },
            ]}
            kind="line"
            format={money}
            formatAxis={moneyAxis}
            loading={loading}
            height={300}
          />
          <Card>
            <CardHeader title={t('spend.left')} description={t('spend.leftDesc')} />
            <div className="p-4">{loading || !data ? <Skeleton className="h-48" /> : <Waterfall items={data.breakdowns.waterfall} format={money} />}</div>
          </Card>
        </div>
        <div className="grid gap-4 xl:grid-cols-3">
          <Card>
            <CardHeader title={t('spend.byChannel')} />
            <div className="p-4">
              {loading ? <Skeleton className="h-32" /> : <BarList items={data!.breakdowns.channels} format={money} color={theme.series[2]} showChange={false} />}
            </div>
          </Card>
          <Card className="xl:col-span-2">
            <CardHeader title={t('spend.byApp')} />
            <div className="pt-2">
              {loading || !data ? (
                <Skeleton className="m-4 h-32" />
              ) : (
                <DataTable
                  caption={t('spend.byApp')}
                  rows={data.breakdowns.applications}
                  rowKey={(r) => r.key}
                  columns={[
                    {
                      key: 'app',
                      header: t('col.application'),
                      cell: (r) => {
                        const a = byId.get(r.key)
                        return (
                          <span className="flex items-center gap-2.5">
                            {a && <AppIcon icon={a.icon} color={a.color} size="sm" />}
                            <span className="font-medium">{r.key === '0' ? t('spend.unassigned') : r.label}</span>
                          </span>
                        )
                      },
                    },
                    { key: 'net', header: t('col.net'), align: 'right', hideBelow: 'sm', cell: (r) => money(num(r, 'net') ?? 0) },
                    { key: 'spend', header: t('kpi.ad_spend'), align: 'right', hideBelow: 'sm', cell: (r) => money(r.value) },
                    { key: 'after', header: t('kpi.after_ad_spend'), align: 'right', cell: (r) => signed(num(r, 'after') ?? 0) },
                    { key: 'roas', header: 'ROAS', align: 'right', hideBelow: 'md', cell: (r) => formatPercent(num(r, 'roas'), 0) },
                    { key: 'cpi', header: t('kpi.cpi'), align: 'right', hideBelow: 'lg', cell: cpi },
                  ]}
                />
              )}
            </div>
          </Card>
        </div>
        <Card>
          <CardHeader title={t('spend.campaigns')} description={t('spend.campaignsDesc')} />
          <div className="pt-2">
            {loading ? (
              <Skeleton className="m-4 h-40" />
            ) : !campaigns.length ? (
              <p className="p-8 text-center text-xs text-subtle">{t('common.noData')}</p>
            ) : (
              <DataTable
                caption={t('spend.campaigns')}
                rows={campaigns}
                rowKey={(r) => r.key}
                columns={[
                  {
                    key: 'name',
                    header: t('spend.campaign'),
                    cell: (r) => (
                      <span className="block max-w-[16rem]">
                        <span className="block truncate font-medium" title={r.label}>
                          {r.label}
                        </span>
                        <span className="block truncate text-2xs text-subtle">{r.extra.channel}</span>
                      </span>
                    ),
                  },
                  {
                    key: 'app',
                    header: t('col.application'),
                    cell: (r) => (
                      <Select
                        aria-label={t('int.linkTo', { name: r.label })}
                        className="h-7 min-w-[8rem] max-w-[11rem] text-xs"
                        value={String(r.extra.application_id ?? '')}
                        onChange={(e) => void assign(r.key, e.target.value)}
                      >
                        <option value="">{t('spend.unassigned')}</option>
                        {apps?.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.name}
                          </option>
                        ))}
                      </Select>
                    ),
                  },
                  { key: 'imp', header: t('col.impressions'), align: 'right', hideBelow: 'lg', cell: (r) => formatNumber(num(r, 'impressions')) },
                  { key: 'clk', header: t('col.clicks'), align: 'right', hideBelow: 'md', cell: (r) => formatNumber(num(r, 'clicks')) },
                  { key: 'ins', header: t('spend.installs'), align: 'right', hideBelow: 'sm', cell: (r) => formatNumber(num(r, 'installs')) },
                  { key: 'cpi', header: t('kpi.cpi'), align: 'right', hideBelow: 'md', cell: cpi },
                  { key: 'spend', header: t('kpi.ad_spend'), align: 'right', cell: (r) => <span className="font-medium">{money(r.value)}</span> },
                  {
                    key: 'del',
                    header: <span className="sr-only">{t('col.actions')}</span>,
                    align: 'right',
                    cell: (r) =>
                      r.extra.provider === 'manual' && (
                        <IconButton label={`${t('common.delete')}: ${r.label}`} onClick={() => setRemoving(r)}>
                          <Trash2 className="h-3.5 w-3.5" aria-hidden />
                        </IconButton>
                      ),
                  },
                ]}
              />
            )}
          </div>
        </Card>
        {data && <Assumptions items={data.assumptions} />}
      </div>
      {dialogs}
      <ConfirmDialog
        open={!!removing}
        onClose={() => setRemoving(null)}
        title={t('spend.deleteTitle', { name: removing?.label ?? '' })}
        description={t('spend.deleteBody')}
        confirmLabel={t('common.delete')}
        onConfirm={async () => {
          await api.deleteCampaign(Number(removing!.key))
          invalidate()
        }}
      />
    </>
  )
}

function AppSelect({ id, apps, value, onChange }: { id: string; apps: Application[]; value: string; onChange: (v: string) => void }) {
  const { t } = useT()
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{t('spend.unassigned')}</option>
      {apps.map((a) => (
        <option key={a.id} value={a.id}>
          {a.name}
        </option>
      ))}
    </Select>
  )
}

function CurrencySelect({ id, value, onChange }: { id: string; value: string; onChange: (v: string) => void }) {
  const { settings } = useWorkspace()
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value)}>
      {settings?.currencies
        .filter((c) => c.supported)
        .map((c) => (
          <option key={c.code}>{c.code}</option>
        ))}
    </Select>
  )
}

const Problem = ({ text }: { text: string | null }) =>
  text ? (
    <p role="alert" className="rounded-md border border-neg/25 bg-neg/5 p-2.5 text-xs text-neg">
      {text}
    </p>
  ) : null

interface DialogProps {
  open: boolean
  apps: Application[]
  onClose: () => void
  onDone: () => void
}

function AddSpend({ open, apps, onClose, onDone }: DialogProps) {
  const { t } = useT()
  const { currency: reporting } = useWorkspace()
  const toast = useToast()
  const today = toIsoDate(new Date())
  const empty = { channel: '', campaign: '', app: '', start: today, end: today, amount: '', currency: '', impressions: '', clicks: '', installs: '' }
  const [v, setV] = useState(empty)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const set = (k: keyof typeof empty) => (e: { target: { value: string } }) => setV((x) => ({ ...x, [k]: e.target.value }))
  const currency = v.currency || reporting
  const amount = Number(v.amount.replace(',', '.'))
  const valid = v.channel.trim() && amount > 0 && v.start && v.end && v.start <= v.end && v.end <= today
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (!valid || busy) return
    setBusy(true)
    setError(null)
    try {
      await api.addSpend({
        channel: v.channel.trim(),
        campaign: v.campaign.trim(),
        application_id: v.app ? Number(v.app) : null,
        start: v.start,
        end: v.end,
        amount_minor: Math.round(amount / toMajor(1, currency)),
        currency,
        impressions: Number(v.impressions) || 0,
        clicks: Number(v.clicks) || 0,
        installs: Number(v.installs) || 0,
      })
      toast(t('spend.saved'))
      setV(empty)
      onDone()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open={open}
      onClose={onClose}
      title={t('spend.add')}
      description={t('spend.addDesc')}
      footer={
        <>
          <Button onClick={onClose}>{t('common.cancel')}</Button>
          <Button variant="primary" type="submit" form="add-spend" loading={busy} disabled={!valid}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form id="add-spend" onSubmit={submit} className="grid gap-4 sm:grid-cols-6">
        <Field label={t('spend.channel')} htmlFor="sp-channel" className="sm:col-span-3">
          <Input id="sp-channel" data-autofocus list="sp-channels" maxLength={60} value={v.channel} onChange={set('channel')} placeholder="TikTok Ads" />
          <datalist id="sp-channels">
            {CHANNELS.map((c) => (
              <option key={c} value={c} />
            ))}
          </datalist>
        </Field>
        <Field label={`${t('spend.campaign')} (${t('int.optional')})`} htmlFor="sp-campaign" className="sm:col-span-3">
          <Input id="sp-campaign" maxLength={200} value={v.campaign} onChange={set('campaign')} />
        </Field>
        <Field label={t('col.application')} htmlFor="sp-app" className="sm:col-span-6">
          <AppSelect id="sp-app" apps={apps} value={v.app} onChange={(app) => setV((x) => ({ ...x, app }))} />
        </Field>
        <Field label={t('range.start')} htmlFor="sp-start" className="sm:col-span-3">
          <Input id="sp-start" type="date" max={today} value={v.start} onChange={set('start')} />
        </Field>
        <Field label={t('range.end')} htmlFor="sp-end" className="sm:col-span-3" hint={v.start < v.end ? t('spend.spread') : undefined}>
          <Input id="sp-end" type="date" min={v.start} max={today} value={v.end} onChange={set('end')} />
        </Field>
        <Field label={t('spend.amount')} htmlFor="sp-amount" className="sm:col-span-4">
          <Input id="sp-amount" inputMode="decimal" value={v.amount} onChange={set('amount')} placeholder="120.50" />
        </Field>
        <Field label={t('set.currency')} htmlFor="sp-currency" className="sm:col-span-2">
          <CurrencySelect id="sp-currency" value={currency} onChange={(c) => setV((x) => ({ ...x, currency: c }))} />
        </Field>
        {(['impressions', 'clicks', 'installs'] as const).map((k) => (
          <Field
            key={k}
            label={`${t(k === 'installs' ? 'spend.installs' : k === 'clicks' ? 'col.clicks' : 'col.impressions')} (${t('int.optional')})`}
            htmlFor={`sp-${k}`}
            className="sm:col-span-2"
          >
            <Input id={`sp-${k}`} type="number" min={0} value={v[k]} onChange={set(k)} />
          </Field>
        ))}
        <div className="sm:col-span-6">
          <Problem text={error} />
        </div>
      </form>
    </Modal>
  )
}

function ImportSpend({ open, apps, onClose, onDone }: DialogProps) {
  const { t } = useT()
  const { currency: reporting } = useWorkspace()
  const file = useRef<HTMLInputElement>(null)
  const [csv, setCsv] = useState('')
  const [name, setName] = useState('')
  const [channel, setChannel] = useState('')
  const [app, setApp] = useState('')
  const [currency, setCurrency] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<SpendImportResult | null>(null)
  const close = () => {
    setCsv('')
    setName('')
    setError(null)
    setResult(null)
    onClose()
  }
  const submit = async () => {
    setBusy(true)
    setError(null)
    try {
      setResult(await api.importSpend({ csv, channel: channel.trim(), application_id: app ? Number(app) : null, currency: currency || reporting }))
      onDone()
    } catch (err) {
      setError((err as Error).message)
    } finally {
      setBusy(false)
    }
  }
  return (
    <Modal
      open={open}
      onClose={close}
      title={t('spend.import')}
      description={t('spend.importDesc')}
      footer={
        result ? (
          <Button variant="primary" onClick={close}>
            {t('common.done')}
          </Button>
        ) : (
          <>
            <Button onClick={close}>{t('common.cancel')}</Button>
            <Button variant="primary" loading={busy} disabled={!csv} onClick={submit}>
              {t('spend.import')}
            </Button>
          </>
        )
      }
    >
      {result ? (
        <div className="space-y-2 text-[13px] text-muted" role="status">
          <p className="font-medium text-fg">{t('spend.imported', { rows: formatNumber(result.rows), campaigns: formatNumber(result.campaigns) })}</p>
          {result.skipped > 0 && <p className="text-warn">{t('spend.skipped', { n: formatNumber(result.skipped) })}</p>}
          <ul className="list-disc space-y-1 ps-4 text-xs">
            {result.errors.map((e) => (
              <li key={e}>{e}</li>
            ))}
          </ul>
        </div>
      ) : (
        <div className="space-y-4">
          <pre className="overflow-x-auto rounded-md bg-surface-2 p-3 text-[11px] leading-relaxed text-muted">
            {'date,campaign,app,spend,currency,impressions,clicks,installs\n2026-12-01,Launch,My App,42.10,USD,12000,310,58'}
          </pre>
          <div className="flex flex-wrap items-center gap-3">
            <Button data-autofocus icon={<FileUp className="h-3.5 w-3.5" aria-hidden />} onClick={() => file.current?.click()}>
              {t('spend.chooseFile')}
            </Button>
            <span className="min-w-0 truncate text-xs text-subtle">{name || t('spend.noFile')}</span>
            <input
              ref={file}
              type="file"
              accept=".csv,.tsv,.txt,text/csv"
              className="hidden"
              aria-label={t('spend.chooseFile')}
              onChange={async (e) => {
                const f = e.target.files?.[0]
                e.target.value = '' // the same file can be chosen again
                if (!f) return
                setError(null)
                setName(f.name)
                setCsv(await f.text())
              }}
            />
          </div>
          <p className="text-xs text-subtle">{t('spend.defaults')}</p>
          <div className="grid gap-4 sm:grid-cols-3">
            <Field label={t('spend.channel')} htmlFor="im-channel">
              <Input id="im-channel" maxLength={60} value={channel} onChange={(e) => setChannel(e.target.value)} placeholder="TikTok Ads" />
            </Field>
            <Field label={t('col.application')} htmlFor="im-app">
              <AppSelect id="im-app" apps={apps} value={app} onChange={setApp} />
            </Field>
            <Field label={t('set.currency')} htmlFor="im-currency">
              <CurrencySelect id="im-currency" value={currency || reporting} onChange={setCurrency} />
            </Field>
          </div>
          <Problem text={error} />
        </div>
      )}
    </Modal>
  )
}
