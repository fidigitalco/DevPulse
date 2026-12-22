import { ExternalLink, Plus, Send, Trash2 } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { UpgradeButton } from '@/components/audience/ProGate'
import { Badge } from '@/components/ui/Badge'
import { Button, IconButton } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input, Select, Toggle } from '@/components/ui/Field'
import { Modal } from '@/components/ui/Modal'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useApi } from '@/hooks/useApi'
import { useIsOwner } from '@/hooks/useIsOwner'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { useHasFeature } from '@/lib/audience'
import { formatDate } from '@/lib/format'
import type { ChannelKind, MessageChannel, SettingsPayload } from '@/lib/types'

const KIND_NAME: Record<ChannelKind, string> = { telegram: 'Telegram', slack: 'Slack', discord: 'Discord' }
const HOURS = Array.from({ length: 24 }, (_, h) => h)

/** Telegram, Slack and Discord: the daily report and alerts. */
export function ChannelsCard({ settings }: { settings: SettingsPayload }) {
  const { t } = useT()
  const has = useHasFeature('channels')
  const owner = useIsOwner()
  const enabled = !!has && owner
  const { data, error, loading, reload } = useApi(() => (enabled ? api.channels() : Promise.resolve([])), [enabled])
  const [adding, setAdding] = useState(false)

  return (
    <Card>
      <CardHeader
        title={t('ch.title')}
        description={t('ch.desc')}
        actions={
          enabled && (
            <Button size="sm" icon={<Plus className="h-3.5 w-3.5" aria-hidden />} onClick={() => setAdding(true)}>
              {t('ch.add')}
            </Button>
          )
        }
      />
      <div className="p-4">
        {!has ? (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <p className="text-[13px] text-muted">{t('pro.lockedTitle', { module: t('ch.title') })}</p>
            <UpgradeButton />
          </div>
        ) : !owner ? (
          <p className="text-xs text-subtle">{t('auth.ownerOnly')}</p>
        ) : error ? (
          <ErrorState error={error} onRetry={reload} />
        ) : loading ? (
          <Skeleton className="h-20" />
        ) : !data?.length ? (
          <p className="text-xs text-subtle">{t('ch.empty')}</p>
        ) : (
          <ul className="space-y-3">
            {data.map((c) => (
              <ChannelRow key={c.id} channel={c} timezone={settings.workspace.timezone} onChanged={reload} />
            ))}
          </ul>
        )}
      </div>
      <AddChannel open={adding} ownBot={!settings.features.telegram_bot} onClose={() => setAdding(false)} onAdded={reload} />
    </Card>
  )
}

function ChannelRow({ channel: c, timezone, onChanged }: { channel: MessageChannel; timezone: string; onChanged: () => void }) {
  const { t } = useT()
  const toast = useToast()
  const [busy, setBusy] = useState(false)
  const [removing, setRemoving] = useState(false)

  const run = async (work: () => Promise<unknown>, done?: string) => {
    setBusy(true)
    try {
      await work()
      if (done) toast(done)
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy(false)
      onChanged()
    }
  }

  return (
    <li className="rounded-md border border-border p-3">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[13px] font-medium text-fg">{KIND_NAME[c.kind]}</span>
        {c.label !== KIND_NAME[c.kind] && <span className="min-w-0 truncate text-xs text-subtle">{c.label}</span>}
        <Badge tone={c.pending ? 'warn' : c.last_error ? 'neg' : 'pos'}>
          {t(c.pending ? 'ch.waiting' : c.last_error ? 'ch.failing' : 'ch.connected')}
        </Badge>
        <span className="ms-auto flex items-center gap-1.5">
          {!c.pending && (
            <Button
              size="sm"
              loading={busy}
              icon={<Send className="h-3.5 w-3.5" aria-hidden />}
              onClick={() => run(() => api.testChannel(c.id), t('ch.testSent'))}
            >
              {t('ch.test')}
            </Button>
          )}
          <IconButton label={`${t('common.delete')}: ${KIND_NAME[c.kind]}`} onClick={() => setRemoving(true)}>
            <Trash2 className="h-3.5 w-3.5" aria-hidden />
          </IconButton>
        </span>
      </div>
      {c.last_error && <p className="mt-2 text-xs text-neg">{c.last_error}</p>}
      {c.pending ? (
        <TelegramWaiting channel={c} onConnected={onChanged} />
      ) : (
        <div className="mt-1 divide-y divide-border">
          <Toggle
            label={t('ch.daily')}
            description={c.last_report_on ? t('ch.lastReport', { date: formatDate(c.last_report_on) }) : t('ch.dailyDesc')}
            checked={c.daily_report}
            disabled={busy}
            onChange={(v) => run(() => api.updateChannel(c.id, { daily_report: v }))}
          />
          {c.daily_report && (
            <div className="py-3">
              <Field label={t('ch.hour')} htmlFor={`hour-${c.id}`} hint={t('ch.hourHint', { tz: timezone })} className="max-w-[12rem]">
                <Select
                  id={`hour-${c.id}`}
                  value={c.report_hour}
                  disabled={busy}
                  onChange={(e) => run(() => api.updateChannel(c.id, { report_hour: Number(e.target.value) }))}
                >
                  {HOURS.map((h) => (
                    <option key={h} value={h}>
                      {String(h).padStart(2, '0')}:00
                    </option>
                  ))}
                </Select>
              </Field>
            </div>
          )}
          <Toggle
            label={t('ch.alerts')}
            description={t('ch.alertsDesc')}
            checked={c.alerts}
            disabled={busy}
            onChange={(v) => run(() => api.updateChannel(c.id, { alerts: v }))}
          />
        </div>
      )}
      <ConfirmDialog
        open={removing}
        onClose={() => setRemoving(false)}
        title={t('ch.removeTitle', { name: KIND_NAME[c.kind] })}
        description={t('ch.removeBody')}
        confirmLabel={t('common.delete')}
        onConfirm={async () => {
          await api.deleteChannel(c.id)
          onChanged()
        }}
      />
    </li>
  )
}

/** Shows the bot link and checks every few seconds whether the chat has sent the code. */
function TelegramWaiting({ channel: c, onConnected }: { channel: MessageChannel; onConnected: () => void }) {
  const { t } = useT()
  const [error, setError] = useState<string | null>(null)
  useEffect(() => {
    let tries = 0
    let alive = true
    const id = window.setInterval(() => {
      if (++tries > 60) return window.clearInterval(id)
      api
        .confirmChannel(c.id)
        .then((r) => alive && !r.pending && onConnected())
        .catch((e: Error) => alive && setError(e.message))
    }, 4000)
    return () => {
      alive = false
      window.clearInterval(id)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [c.id])
  return (
    <div className="mt-2 space-y-2 text-xs leading-relaxed text-muted">
      <p>{t('ch.tgOpen')}</p>
      <a
        href={c.connect_url ?? undefined}
        target="_blank"
        rel="noreferrer noopener"
        className="inline-flex h-8 items-center gap-1.5 rounded-md bg-accent px-3 text-[13px] font-medium text-accent-fg hover:bg-accent/90"
      >
        {t('ch.tgButton')} <ExternalLink className="h-3.5 w-3.5" aria-hidden />
        <span className="sr-only">{t('common.opensNewTab')}</span>
      </a>
      <p>
        {t('ch.tgGroup')} <code className="select-all break-all rounded bg-surface-3 px-1 py-0.5 text-[11px] text-fg">/start {c.code}</code>
      </p>
      {error && <p className="text-neg">{error}</p>}
    </div>
  )
}

function AddChannel({ open, ownBot, onClose, onAdded }: { open: boolean; ownBot: boolean; onClose: () => void; onAdded: () => void }) {
  const { t } = useT()
  const [kind, setKind] = useState<ChannelKind>('telegram')
  const [secret, setSecret] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const needsSecret = kind !== 'telegram' || ownBot
  const close = () => {
    setSecret('')
    setError(null)
    onClose()
  }
  const submit = async (e: FormEvent) => {
    e.preventDefault()
    if (busy || (needsSecret && !secret.trim())) return
    setBusy(true)
    setError(null)
    try {
      await api.addChannel(kind, needsSecret ? secret.trim() : '')
      close()
      onAdded()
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
      title={t('ch.add')}
      footer={
        <>
          <Button onClick={close}>{t('common.cancel')}</Button>
          <Button variant="primary" type="submit" form="add-channel" loading={busy} disabled={needsSecret && !secret.trim()}>
            {t('int.connect')}
          </Button>
        </>
      }
    >
      <form id="add-channel" onSubmit={submit} className="space-y-4" autoComplete="off">
        <Field label={t('ch.where')} htmlFor="ch-kind">
          <Select
            id="ch-kind"
            data-autofocus
            value={kind}
            onChange={(e) => {
              setKind(e.target.value as ChannelKind)
              setSecret('')
              setError(null)
            }}
          >
            {(Object.keys(KIND_NAME) as ChannelKind[]).map((k) => (
              <option key={k} value={k}>
                {KIND_NAME[k]}
              </option>
            ))}
          </Select>
        </Field>
        {needsSecret ? (
          <Field
            label={t(kind === 'telegram' ? 'ch.botToken' : 'ch.webhook')}
            htmlFor="ch-secret"
            hint={t(`ch.help.${kind}`)}
          >
            <Input id="ch-secret" type="password" autoComplete="off" spellCheck={false} className="font-mono" value={secret} onChange={(e) => setSecret(e.target.value)} />
          </Field>
        ) : (
          <p className="text-xs leading-relaxed text-muted">{t('ch.tgServerBot')}</p>
        )}
        {error && (
          <p role="alert" className="rounded-md border border-neg/25 bg-neg/5 p-2.5 text-xs text-neg">
            {error}
          </p>
        )}
      </form>
    </Modal>
  )
}
