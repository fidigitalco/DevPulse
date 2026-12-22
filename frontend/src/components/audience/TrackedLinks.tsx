import { Copy, Link2, Plus, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Button, IconButton } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input, Select } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { DataTable } from '@/components/ui/Table'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatNumber } from '@/lib/format'
import type { TrackedLink, TrackedLinkInput } from '@/lib/types'

const SOURCES = ['instagram', 'tiktok', 'youtube', 'facebook', 'telegram', 'whatsapp', 'x', 'google_ads', 'referral', 'email']

const linkUrl = (l: TrackedLink) => `${window.location.origin}${l.path}`

/** Short links to share as text; clicks and the new users they bring are counted per source. */
export function TrackedLinks({ appId }: { appId: number | null }) {
  const { t, tx } = useT()
  const toast = useToast()
  const { dataVersion } = useWorkspace()
  const res = useApi(() => api.links(appId), [appId, dataVersion])
  const [creating, setCreating] = useState(false)
  const [deleting, setDeleting] = useState<TrackedLink | null>(null)

  const copy = async (l: TrackedLink) => {
    try {
      await navigator.clipboard.writeText(linkUrl(l))
      toast(t('links.copied'))
    } catch {
      window.prompt(t('links.copy'), linkUrl(l))
    }
  }

  return (
    <Card id="links">
      <CardHeader
        title={t('links.title')}
        description={t('links.desc')}
        actions={
          <Button variant="primary" icon={<Plus className="h-3.5 w-3.5" aria-hidden />} onClick={() => setCreating(true)}>
            {t('links.new')}
          </Button>
        }
      />
      {res.error && !res.data ? (
        <ErrorState error={res.error} onRetry={res.reload} />
      ) : !res.data ? (
        <div className="space-y-2 p-4">
          <Skeleton className="h-9" />
        </div>
      ) : res.data.length === 0 ? (
        <EmptyState icon={<Link2 className="h-4 w-4" />} title={t('links.emptyTitle')} description={t('links.empty')} />
      ) : (
        <DataTable
          caption={t('links.title')}
          rows={res.data}
          rowKey={(l) => l.id}
          columns={[
            {
              key: 'name',
              header: t('links.colName'),
              cell: (l) => (
                <span className="min-w-0">
                  <span className="block truncate font-medium">{l.name}</span>
                  <span className="block truncate text-xs text-subtle">
                    {tx(`sources.name.${l.source}`, l.source)} · {l.campaign}
                    {appId == null && ` · ${l.application_name}`}
                  </span>
                </span>
              ),
            },
            {
              key: 'url',
              header: t('links.colUrl'),
              cell: (l) => (
                <span className="flex items-center gap-1.5">
                  <code className="truncate font-mono text-xs text-muted">{linkUrl(l).replace(/^https?:\/\//, '')}</code>
                  <IconButton label={t('links.copy')} onClick={() => copy(l)}>
                    <Copy className="h-3.5 w-3.5" />
                  </IconButton>
                </span>
              ),
            },
            { key: 'clicks', header: t('links.colClicks'), align: 'right', cell: (l) => formatNumber(l.clicks) },
            { key: 'users', header: t('links.colUsers'), align: 'right', cell: (l) => <span className="text-accent">{formatNumber(l.users)}</span> },
            {
              key: 'del',
              header: <span className="sr-only">{t('col.actions')}</span>,
              align: 'right',
              className: 'w-10',
              cell: (l) => (
                <IconButton label={t('common.delete')} onClick={() => setDeleting(l)}>
                  <Trash2 className="h-3.5 w-3.5" />
                </IconButton>
              ),
            },
          ]}
        />
      )}
      <p className="border-t border-border px-4 py-3 text-xs leading-relaxed text-subtle">
        <span className="font-medium text-muted">{t('links.howTitle')}</span> {t('links.howBody')}
      </p>

      <LinkForm
        open={creating}
        appId={appId}
        onClose={() => setCreating(false)}
        onCreated={(l) => {
          setCreating(false)
          res.reload()
          toast(t('links.created'))
          void navigator.clipboard?.writeText(linkUrl(l)).catch(() => undefined)
        }}
      />
      <ConfirmDialog
        open={!!deleting}
        onClose={() => setDeleting(null)}
        title={t('links.deleteTitle', { name: deleting?.name ?? '' })}
        description={t('links.deleteBody')}
        confirmLabel={t('common.delete')}
        onConfirm={async () => {
          if (!deleting) return
          await api.deleteLink(deleting.id)
          res.reload()
          toast(t('links.deleted'))
        }}
      />
    </Card>
  )
}

function LinkForm({
  open,
  appId,
  onClose,
  onCreated,
}: {
  open: boolean
  appId: number | null
  onClose: () => void
  onCreated: (l: TrackedLink) => void
}) {
  const { t, tx } = useT()
  const { apps } = useWorkspace()
  const empty = (): TrackedLinkInput => ({
    application_id: appId ?? apps?.find((a) => !a.is_demo)?.id ?? apps?.[0]?.id ?? 0,
    name: '',
    source: 'instagram',
    campaign: '',
    ios_url: '',
    android_url: '',
    web_url: '',
  })
  const [v, setV] = useState<TrackedLinkInput>(empty)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const set = (k: keyof TrackedLinkInput) => (e: { target: { value: string } }) =>
    setV((s) => ({ ...s, [k]: k === 'application_id' ? Number(e.target.value) : e.target.value }))

  const close = () => {
    setV(empty())
    setError(null)
    onClose()
  }

  const submit = async (e?: FormEvent) => {
    e?.preventDefault()
    if (!v.name.trim() || !v.source.trim()) {
      setError(t('links.required'))
      return
    }
    setBusy(true)
    setError(null)
    try {
      const link = await api.createLink({ ...v, application_id: v.application_id || empty().application_id })
      setV(empty())
      onCreated(link)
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
      title={t('links.formTitle')}
      description={t('links.desc')}
      footer={
        <>
          <Button onClick={close}>{t('common.cancel')}</Button>
          <Button variant="primary" loading={busy} onClick={() => submit()}>
            {t('links.create')}
          </Button>
        </>
      }
    >
      <form onSubmit={submit} className="space-y-3" autoComplete="off">
        <Field label={t('links.app')} htmlFor="link-app">
          <Select id="link-app" value={v.application_id || empty().application_id} onChange={set('application_id')}>
            {(apps ?? []).map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </Select>
        </Field>
        <div className="grid gap-3 sm:grid-cols-2">
          <Field label={t('links.name')} htmlFor="link-name">
            <Input id="link-name" data-autofocus value={v.name} onChange={set('name')} placeholder={t('links.namePh')} maxLength={120} />
          </Field>
          <Field label={t('links.source')} htmlFor="link-source" hint={t('links.sourceHint')}>
            <Input id="link-source" list="link-sources" value={v.source} onChange={set('source')} maxLength={64} />
            <datalist id="link-sources">
              {SOURCES.map((s) => (
                <option key={s} value={s}>
                  {tx(`sources.name.${s}`, s)}
                </option>
              ))}
            </datalist>
          </Field>
        </div>
        <Field label={t('links.campaign')} htmlFor="link-campaign" hint={t('links.campaignHint')}>
          <Input id="link-campaign" value={v.campaign} onChange={set('campaign')} maxLength={120} placeholder="winter_sale" />
        </Field>
        <p className="pt-1 text-xs text-subtle">{t('links.destHint')}</p>
        <Field label={t('links.ios')} htmlFor="link-ios">
          <Input id="link-ios" type="url" value={v.ios_url} onChange={set('ios_url')} placeholder="https://apps.apple.com/app/id…" />
        </Field>
        <Field label={t('links.android')} htmlFor="link-android">
          <Input id="link-android" type="url" value={v.android_url} onChange={set('android_url')} placeholder="https://play.google.com/store/apps/details?id=…" />
        </Field>
        <Field label={t('links.web')} htmlFor="link-web">
          <Input id="link-web" type="url" value={v.web_url} onChange={set('web_url')} placeholder="https://…" />
        </Field>
        {error && (
          <p className="rounded-md border border-neg/25 bg-neg/5 p-2.5 text-xs text-neg" role="alert">
            {error}
          </p>
        )}
        <button type="submit" className="hidden" aria-hidden tabIndex={-1} />
      </form>
    </Modal>
  )
}
