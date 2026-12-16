import { Check, Copy, KeyRound, RotateCw } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Badge } from '@/components/ui/Badge'
import { Button, IconButton } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field } from '@/components/ui/Field'
import { Segmented } from '@/components/ui/Segmented'
import { Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useApi } from '@/hooks/useApi'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { formatNumber, timeAgo } from '@/lib/format'

type Lang = 'js' | 'kotlin' | 'swift' | 'curl'

function snippet(lang: Lang, base: string, key: string): string {
  const url = `${base}/api/ingest/v1`
  switch (lang) {
    case 'js':
      return `import { DevPulse } from './devpulse'

const devpulse = new DevPulse({ endpoint: '${url}', key: '${key}' })
devpulse.identify('user-123', { email: 'user@example.com', source: 'instagram',
  premium: { active: true, source: 'store' } })
devpulse.track('session_start')
devpulse.log('error', 'Upload failed', { context: 'upload' })
window.addEventListener('error', (e) => devpulse.crash(e.error ?? e.message))`
    case 'kotlin':
      return `// OkHttp
val body = """{"user_id":"user-123","platform":"android","app_version":"1.0.0",
  "events":[{"name":"session_start"}]}""".toRequestBody("application/json".toMediaType())
client.newCall(Request.Builder().url("${url}/events")
  .header("X-DevPulse-Key", "${key}").post(body).build()).enqueue(callback)`
    case 'swift':
      return `var req = URLRequest(url: URL(string: "${url}/events")!)
req.httpMethod = "POST"
req.setValue("application/json", forHTTPHeaderField: "Content-Type")
req.setValue("${key}", forHTTPHeaderField: "X-DevPulse-Key")
req.httpBody = try JSONSerialization.data(withJSONObject: ["user_id": "user-123",
  "platform": "ios", "app_version": "1.0.0", "events": [["name": "session_start"]]])
URLSession.shared.dataTask(with: req).resume()`
    case 'curl':
      return `curl -X POST ${url}/identify \\
  -H 'Content-Type: application/json' -H 'X-DevPulse-Key: ${key}' \\
  -d '{"user_id":"user-123","platform":"ios","email":"user@example.com","source":"tiktok"}'`
  }
}

export function SdkCard({ appId, isDemo }: { appId: number; isDemo: boolean }) {
  const { t } = useT()
  const toast = useToast()
  const [tick, setTick] = useState(0)
  const [lang, setLang] = useState<Lang>('js')
  const [copied, setCopied] = useState(false)
  const [rotate, setRotate] = useState(false)
  const [saJson, setSaJson] = useState('')
  const [saving, setSaving] = useState(false)
  const { hash } = useLocation()
  // Links such as "Set up the SDK" open the application at #sdk: bring this card into view.
  useEffect(() => {
    if (hash === '#sdk') document.getElementById('sdk')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [hash])
  const sdk = useApi(() => api.sdk(appId), [appId, tick])
  const s = sdk.data
  const base = window.location.origin

  const copy = async (text: string) => {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <Card id="sdk" className="scroll-mt-20">
      <CardHeader
        title={t('sdk.title')}
        description={t('sdk.desc')}
        actions={s && (s.users ? <Badge tone="pos">{t('sdk.receiving', { n: formatNumber(s.users), ago: timeAgo(s.last_seen_at) })}</Badge> : <Badge>{t('sdk.waiting')}</Badge>)}
      />
      {!s ? (
        <Skeleton className="m-4 h-24" />
      ) : (
        <div className="space-y-4 p-4">
          <div>
            <div className="mb-1.5 flex items-center gap-1.5 text-xs font-medium text-muted">
              <KeyRound className="h-3.5 w-3.5" aria-hidden />
              {t('sdk.key')}
            </div>
            <div className="flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate rounded-md border border-border bg-surface-2 px-3 py-1.5 text-xs" dir="ltr">
                {s.ingest_key}
              </code>
              <IconButton label={t('sdk.copy')} onClick={() => copy(s.ingest_key)}>
                {copied ? <Check className="h-3.5 w-3.5 text-pos" aria-hidden /> : <Copy className="h-3.5 w-3.5" aria-hidden />}
              </IconButton>
              <Button size="sm" icon={<RotateCw className="h-3.5 w-3.5" aria-hidden />} onClick={() => setRotate(true)}>
                {t('sdk.rotate')}
              </Button>
            </div>
            <p className="mt-1.5 text-2xs text-subtle">{t('sdk.keyHint')}</p>
          </div>
          <div>
            <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-medium text-muted">{t('sdk.quickstart')}</span>
              <Segmented
                size="sm"
                label={t('sdk.quickstart')}
                value={lang}
                onChange={setLang}
                options={[
                  { value: 'js', label: 'JS / React Native' },
                  { value: 'kotlin', label: 'Kotlin' },
                  { value: 'swift', label: 'Swift' },
                  { value: 'curl', label: 'cURL' },
                ]}
              />
            </div>
            <pre className="scrollbar-thin overflow-auto rounded-md bg-surface-2 p-3 text-2xs leading-relaxed text-muted" dir="ltr">
              {snippet(lang, base, s.ingest_key)}
            </pre>
            <p className="mt-1.5 text-2xs text-subtle">{t('sdk.docsHint')}</p>
            <Link to="/guide" className="mt-1 inline-flex text-2xs font-medium text-accent hover:underline">
              {t('sdk.guide')}
            </Link>
          </div>
          <div className="border-t border-border pt-4">
            <div className="mb-1 flex items-center gap-2 text-xs font-medium text-muted">
              {t('sdk.push')}
              {s.push_configured ? <Badge tone="pos">{s.push_project}</Badge> : <Badge>{t('sdk.pushOff')}</Badge>}
            </div>
            <p className="mb-2 text-2xs text-subtle">{isDemo ? t('sdk.pushDemo') : t('sdk.pushHint')}</p>
            {!isDemo && (
              <>
                <Field label={t('sdk.serviceAccount')} htmlFor={`sa-${appId}`}>
                  <textarea
                    id={`sa-${appId}`}
                    rows={3}
                    value={saJson}
                    onChange={(e) => setSaJson(e.target.value)}
                    placeholder='{"type": "service_account", "project_id": "…", …}'
                    autoComplete="off"
                    spellCheck={false}
                    className="w-full rounded-md border border-border-strong bg-surface-2 px-3 py-2 font-mono text-2xs text-fg focus:outline-none focus:ring-2 focus:ring-accent/30"
                  />
                </Field>
                <div className="mt-2 flex justify-end gap-2">
                  {s.push_configured && (
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={async () => {
                        await api.clearPushCredential(appId)
                        setTick((x) => x + 1)
                      }}
                    >
                      {t('sdk.pushRemove')}
                    </Button>
                  )}
                  <Button
                    size="sm"
                    variant="primary"
                    loading={saving}
                    disabled={!saJson.trim()}
                    onClick={async () => {
                      setSaving(true)
                      try {
                        await api.setPushCredential(appId, saJson)
                        setSaJson('')
                        toast(t('sdk.pushSaved'))
                        setTick((x) => x + 1)
                      } catch (e) {
                        toast((e as Error).message, 'error')
                      } finally {
                        setSaving(false)
                      }
                    }}
                  >
                    {t('sdk.pushSave')}
                  </Button>
                </div>
              </>
            )}
          </div>
        </div>
      )}
      <ConfirmDialog
        open={rotate}
        onClose={() => setRotate(false)}
        title={t('sdk.rotateTitle')}
        description={t('sdk.rotateBody')}
        confirmLabel={t('sdk.rotate')}
        danger
        onConfirm={async () => {
          await api.rotateSdkKey(appId)
          setRotate(false)
          setTick((x) => x + 1)
          toast(t('sdk.rotated'))
        }}
      />
    </Card>
  )
}
