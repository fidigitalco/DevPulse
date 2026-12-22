import { BellRing, Send } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { ProGate } from '@/components/audience/ProGate'
import { PageHeader } from '@/components/layout/PageHeader'
import { AppCampaignsView } from '@/components/push/AppCampaignsView'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input, Select } from '@/components/ui/Field'
import { Segmented } from '@/components/ui/Segmented'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { DataTable } from '@/components/ui/Table'
import { useFilters } from '@/context/FiltersContext'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatDate, formatDateTime, formatNumber } from '@/lib/format'
import type { PushCampaign, PushTarget } from '@/lib/types'

const TARGETS: PushTarget[] = ['all', 'premium', 'free', 'trial', 'expiring', 'never_pro', 'inactive']
const STATUS_TONE = { sending: 'info', sent: 'pos', failed: 'neg', demo: 'warn' } as const

export default function PushPage() {
  const { t } = useT()
  return (
    <>
      <PageHeader title={t('push.title')} description={t('push.desc')} filters dateFilter={false} />
      <ProGate feature="push">
        <PushContent />
      </ProGate>
    </>
  )
}

function PushContent() {
  const { appId, setAppId } = useFilters()
  const { apps, dataVersion } = useWorkspace()
  const toast = useToast()
  const { t } = useT()
  const liveApps = useMemo(() => (apps ?? []).filter((a) => !a.is_demo), [apps])
  const [target, setTarget] = useState<PushTarget>('all')
  const [app, setApp] = useState<number | ''>('')
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [sending, setSending] = useState(false)
  const [version, setVersion] = useState(0)

  // The page's application filter and the form's application are one choice: picking either
  // updates the other, so the campaign list always shows the app the form sends to.
  useEffect(() => {
    if (appId && liveApps.some((a) => a.id === appId)) setApp(appId)
    else if (app === '' && liveApps.length) setApp(liveApps[0].id)
  }, [liveApps, appId, app])
  const chooseApp = (id: number) => {
    setApp(id)
    setAppId(id)
  }

  // An app whose admin connector sends its own campaigns uses them (its audiences, translation,
  // inbox and delivery); other apps send through Firebase from DevPulse.
  const appMode = useApi(() => (app ? api.appCampaigns(app) : Promise.resolve(undefined)), [app, version])
  const size = useApi(() => (app ? api.pushAudience(app, target) : Promise.resolve(undefined)), [app, target, version])
  const list = useApi(() => api.pushCampaigns(appId), [appId, dataVersion, version])

  // A campaign is sent in the background: refresh until none is still sending.
  useEffect(() => {
    if (!list.data?.some((c) => c.status === 'sending')) return
    const id = setTimeout(() => setVersion((v) => v + 1), 2000)
    return () => clearTimeout(id)
  }, [list.data])

  const send = async () => {
    if (!app) return
    setSending(true)
    try {
      await api.sendPush({ application_id: app, title: title.trim(), body: body.trim(), target })
      toast(t('push.queued'))
      setTitle('')
      setBody('')
      setVersion((v) => v + 1)
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setSending(false)
    }
  }

  const configured = size.data?.push_configured
  const picker = (
    <Field label={t('push.app')} htmlFor="push-app">
      <Select id="push-app" value={app} onChange={(e) => chooseApp(Number(e.target.value))}>
        {liveApps.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name}
          </option>
        ))}
      </Select>
    </Field>
  )
  if (app && appMode.data?.supported) {
    return (
      <AppCampaignsView
        appId={app}
        data={appMode.data}
        loading={appMode.loading}
        error={appMode.error}
        reload={() => setVersion((v) => v + 1)}
        appPicker={picker}
      />
    )
  }
  return (
    <div className="grid items-start gap-4 xl:grid-cols-5">
      <Card className="xl:col-span-2">
        <CardHeader title={t('push.compose')} description={t('push.composeDesc')} />
        <div className="space-y-3 p-4">
          {liveApps.length === 0 ? (
            <p className="text-[13px] text-subtle">{t('push.noLiveApps')}</p>
          ) : (
            <>
              {picker}
              <div>
                <div className="mb-1.5 text-xs font-medium text-muted">{t('push.audience')}</div>
                <Segmented label={t('push.audience')} value={target} onChange={setTarget} options={TARGETS.map((x) => ({ value: x, label: t(`push.target.${x}`) }))} />
                <p className="mt-1.5 text-2xs text-subtle">
                  {size.data ? t('push.audienceSize', { users: formatNumber(size.data.users), devices: formatNumber(size.data.devices) }) : '…'}
                </p>
              </div>
              <Field label={t('push.titleField')} htmlFor="push-title">
                <Input id="push-title" maxLength={120} value={title} onChange={(e) => setTitle(e.target.value)} />
              </Field>
              <Field label={t('push.bodyField')} htmlFor="push-body" hint={`${body.length}/500`}>
                <textarea
                  id="push-body"
                  maxLength={500}
                  rows={3}
                  value={body}
                  onChange={(e) => setBody(e.target.value)}
                  className="w-full rounded-md border border-border-strong bg-surface-2 px-3 py-2 text-[13px] text-fg focus:outline-none focus:ring-2 focus:ring-accent/30"
                />
              </Field>
              {configured === false && (
                <p className="rounded-md border border-warn/25 bg-warn/5 p-2.5 text-xs text-muted">
                  {t('push.needsFirebase')}{' '}
                  <Link to={`/applications/${app}`} className="text-accent hover:underline">
                    {t('push.openApp')}
                  </Link>
                </p>
              )}
              <div className="flex justify-end">
                <Button
                  variant="primary"
                  loading={sending}
                  disabled={!title.trim() || !body.trim() || !configured || !size.data?.devices}
                  icon={<Send className="h-3.5 w-3.5" aria-hidden />}
                  onClick={send}
                >
                  {t('push.send')}
                </Button>
              </div>
            </>
          )}
        </div>
      </Card>
      <Card className="xl:col-span-3">
        <CardHeader title={t('push.history')} />
        {list.error && !list.data ? (
          <ErrorState error={list.error} onRetry={list.reload} />
        ) : !list.data ? (
          <div className="space-y-2 p-4">
            <Skeleton className="h-10" />
            <Skeleton className="h-10" />
          </div>
        ) : list.data.length === 0 ? (
          <EmptyState icon={<BellRing className="h-4 w-4" />} title={t('push.emptyTitle')} description={t('push.emptyBody')} />
        ) : (
          <DataTable<PushCampaign>
            caption={t('push.history')}
            rows={list.data}
            rowKey={(c) => c.id}
            columns={[
              {
                key: 'msg',
                header: t('push.colMessage'),
                cell: (c) => (
                  <div className="min-w-0">
                    <div className="max-w-[14rem] truncate font-medium">{c.title}</div>
                    <div className="max-w-[14rem] truncate text-2xs text-subtle">{c.body}</div>
                    {c.error && <div className="max-w-[14rem] truncate text-2xs text-neg">{c.error}</div>}
                  </div>
                ),
              },
              { key: 'target', header: t('push.colAudience'), hideBelow: 'md', cell: (c) => t(`push.target.${c.target}`) },
              { key: 'rec', header: t('push.colRecipients'), align: 'right', cell: (c) => formatNumber(c.recipients) },
              { key: 'del', header: t('push.colDelivered'), align: 'right', cell: (c) => formatNumber(c.delivered) },
              { key: 'status', header: t('push.colStatus'), cell: (c) => <Badge tone={STATUS_TONE[c.status]}>{t(`push.status.${c.status}`)}</Badge> },
              { key: 'when', header: t('push.colSent'), align: 'right', hideBelow: 'lg', cell: (c) => <span className="whitespace-nowrap" title={formatDateTime(c.created_at)}>{formatDate(c.created_at)}</span> },
            ]}
          />
        )}
      </Card>
    </div>
  )
}
