import { Check, Copy, PlugZap, RotateCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input } from '@/components/ui/Field'
import { Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'

const EXAMPLE = `X-DevPulse-Timestamp: 1765900000
X-DevPulse-Signature: hex(HMAC_SHA256(secret, "<ts>\\n<METHOD>\\n<path>\\n" + body))

GET    /ping                 {"ok": true, "app": "…"}
GET    /users/<id>           profile: stats, fields, sessions, devices, storage…
POST   /users/<id>/premium   {"premium": true, "days": 30 | null} · {"premium": false}
POST   /users/<id>/block     {"blocked": true | false}
POST   /users/<id>/message   {"title": "…", "body": "…"}
DELETE /users/<id>`

/**
 * Lets DevPulse block, delete, grant Pro and notify users through the app's own backend.
 * Owner only: the API refuses everyone else.
 */
export function AppActionsCard({ appId, isDemo }: { appId: number; isDemo: boolean }) {
  const { t } = useT()
  const toast = useToast()
  const [tick, setTick] = useState(0)
  const state = useApi(() => (isDemo ? Promise.resolve(undefined) : api.appActions(appId)), [appId, isDemo, tick])
  const [url, setUrl] = useState('')
  const [pasted, setPasted] = useState('')
  const [secret, setSecret] = useState<string | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [copied, setCopied] = useState(false)
  const [confirmRemove, setConfirmRemove] = useState(false)
  const [confirmRotate, setConfirmRotate] = useState(false)
  const { hash } = useLocation()

  useEffect(() => {
    if (state.data) setUrl(state.data.url)
  }, [state.data])
  useEffect(() => {
    if (hash === '#actions') document.getElementById('actions')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [hash])

  if (isDemo) return null

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key)
    try {
      await fn()
    } catch (e) {
      toast((e as Error).message, 'error')
    } finally {
      setBusy(null)
    }
  }
  const save = () =>
    run('save', async () => {
      const r = await api.setAppActions(appId, url.trim(), pasted.trim() || undefined)
      if (r.secret) setSecret(r.secret)
      setPasted('')
      toast(t('actions.saved'))
      setTick((x) => x + 1)
    })
  const test = () =>
    run('test', async () => {
      const r = await api.testAppActions(appId)
      if (r.ok) toast(r.app ? t('actions.testOkApp', { app: r.app }) : t('actions.testOk'))
      else toast(t('actions.testFailed', { error: r.error ?? '' }), 'error')
    })
  const copy = async () => {
    if (!secret) return
    try {
      await navigator.clipboard.writeText(secret)
      setCopied(true)
      setTimeout(() => setCopied(false), 1500)
    } catch {
      /* the secret stays on screen to copy by hand */
    }
  }

  const configured = !!state.data?.configured
  return (
    <Card id="actions" className="scroll-mt-20">
      <CardHeader
        title={
          <span className="inline-flex items-center gap-2">
            <PlugZap className="h-3.5 w-3.5 text-accent" aria-hidden />
            {t('actions.title')}
          </span>
        }
        description={t('actions.desc')}
        actions={configured ? <Badge tone="pos">{t('actions.on')}</Badge> : <Badge>{t('actions.off')}</Badge>}
      />
      <div className="space-y-4 p-4 text-[13px]">
        {!state.data ? (
          <Skeleton className="h-20" />
        ) : (
          <>
            <Field label={t('actions.url')} htmlFor="actions-url" hint={t('actions.urlHint')}>
              <div className="flex gap-2">
                <Input
                  id="actions-url"
                  dir="ltr"
                  placeholder="https://api.example.com/api/devpulse/admin"
                  value={url}
                  onChange={(e) => setUrl(e.target.value)}
                />
                <Button variant="primary" loading={busy === 'save'} disabled={!url.trim() || !!busy} onClick={() => void save()}>
                  {t('actions.save')}
                </Button>
              </div>
            </Field>

            <Field label={t('actions.pasteSecret')} htmlFor="actions-secret" hint={t('actions.pasteHint')}>
              <Input
                id="actions-secret"
                dir="ltr"
                type="password"
                autoComplete="off"
                value={pasted}
                onChange={(e) => setPasted(e.target.value)}
              />
            </Field>

            {secret && (
              <div className="rounded-md border border-warn/30 bg-warn/5 p-3">
                <p className="mb-2 text-xs text-muted">{t('actions.secretOnce')}</p>
                <div className="flex items-center gap-2">
                  <code dir="ltr" className="min-w-0 flex-1 truncate rounded bg-surface-2 px-2 py-1.5 font-mono text-2xs text-fg">
                    {secret}
                  </code>
                  <Button size="sm" icon={copied ? <Check className="h-3.5 w-3.5" aria-hidden /> : <Copy className="h-3.5 w-3.5" aria-hidden />} onClick={() => void copy()}>
                    {copied ? t('actions.copied') : t('actions.copy')}
                  </Button>
                </div>
              </div>
            )}

            {configured && (
              <div className="flex flex-wrap gap-2">
                <Button size="sm" loading={busy === 'test'} disabled={!!busy} onClick={() => void test()}>
                  {t('actions.test')}
                </Button>
                <Button size="sm" icon={<RotateCw className="h-3.5 w-3.5" aria-hidden />} disabled={!!busy} onClick={() => setConfirmRotate(true)}>
                  {t('actions.rotate')}
                </Button>
                <Button size="sm" variant="danger" disabled={!!busy} onClick={() => setConfirmRemove(true)}>
                  {t('actions.remove')}
                </Button>
              </div>
            )}

            <details className="text-xs text-muted">
              <summary className="cursor-pointer font-medium text-fg">{t('actions.howTitle')}</summary>
              <p className="mt-2 leading-relaxed">{t('actions.howBody')}</p>
              <pre dir="ltr" className="scrollbar-thin mt-2 overflow-x-auto rounded-md bg-surface-2 p-3 font-mono text-2xs text-fg">
                {EXAMPLE}
              </pre>
            </details>
          </>
        )}
      </div>
      <ConfirmDialog
        open={confirmRotate}
        onClose={() => setConfirmRotate(false)}
        danger={false}
        title={t('actions.rotateTitle')}
        description={t('actions.rotateBody')}
        confirmLabel={t('actions.rotate')}
        onConfirm={async () => {
          const r = await api.rotateAppActions(appId)
          if (r.secret) setSecret(r.secret)
          setConfirmRotate(false)
          setTick((x) => x + 1)
        }}
      />
      <ConfirmDialog
        open={confirmRemove}
        onClose={() => setConfirmRemove(false)}
        title={t('actions.removeTitle')}
        description={t('actions.removeBody')}
        confirmLabel={t('actions.remove')}
        onConfirm={async () => {
          await api.removeAppActions(appId)
          setSecret(null)
          setUrl('')
          setConfirmRemove(false)
          setTick((x) => x + 1)
        }}
      />
    </Card>
  )
}
