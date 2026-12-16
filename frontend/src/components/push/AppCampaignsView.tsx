import {
  AtSign,
  BellRing,
  CalendarClock,
  Crown,
  Hourglass,
  Languages,
  Moon,
  RotateCw,
  Send,
  Trash2,
  User,
  UserX,
  Users,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Field, Input } from '@/components/ui/Field'
import { EmptyState, ErrorState, Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useAppLabel } from '@/hooks/useAppLabel'
import { useT } from '@/i18n/I18nProvider'
import { api, ApiError } from '@/lib/api'
import { formatNumber } from '@/lib/format'
import type { AppCampaign, AppCampaigns, AppCampaignTarget, CampaignTranslations } from '@/lib/types'

const TARGETS: { key: AppCampaignTarget; icon: LucideIcon }[] = [
  { key: 'all', icon: Users },
  { key: 'premium', icon: Crown },
  { key: 'free', icon: User },
  { key: 'never_pro', icon: UserX },
  { key: 'trial', icon: Hourglass },
  { key: 'expiring', icon: CalendarClock },
  { key: 'inactive', icon: Moon },
  { key: 'user', icon: AtSign },
]
const ICON = Object.fromEntries(TARGETS.map((x) => [x.key, x.icon])) as Record<string, LucideIcon>
const LANG_NAMES: Record<string, string> = {
  az: 'Azərbaycan', en: 'English', tr: 'Türkçe', ru: 'Русский', es: 'Español', de: 'Deutsch', fr: 'Français',
  ar: 'العربية', zh: '中文', pt: 'Português', it: 'Italiano', ja: '日本語', ko: '한국어', hi: 'हिन्दी', nl: 'Nederlands', pl: 'Polski',
}

/**
 * Notifications sent by the app's own backend through its admin connector: the app's audiences
 * (with live counts), translation into every language it speaks, its in-app inbox and push
 * delivery, the history with delivery counts, resend and delete, and its automatic messages.
 */
export function AppCampaignsView({
  appId,
  data,
  loading,
  error,
  reload,
  appPicker,
}: {
  appId: number
  data: AppCampaigns | undefined
  loading: boolean
  error: Error | undefined
  reload: () => void
  appPicker: ReactNode
}) {
  const { t } = useT()
  const toast = useToast()
  const label = useAppLabel()
  const [title, setTitle] = useState('')
  const [body, setBody] = useState('')
  const [target, setTarget] = useState<AppCampaignTarget>('all')
  const [emails, setEmails] = useState('')
  const [translations, setTranslations] = useState<CampaignTranslations>({})
  const [translatedFrom, setTranslatedFrom] = useState<string | null>(null)
  const [cleared, setCleared] = useState(false)
  const [busy, setBusy] = useState<'send' | 'translate' | null>(null)
  const [sent, setSent] = useState<number | null>(null)
  const [resend, setResend] = useState<AppCampaign | null>(null)
  const [remove, setRemove] = useState<AppCampaign | null>(null)

  // Editing the text after translating makes the translations stale: drop them and say so.
  useEffect(() => {
    if (translatedFrom !== null && translatedFrom !== `${title}\n${body}`) {
      setTranslations({})
      setTranslatedFrom(null)
      setCleared(true)
    }
  }, [title, body, translatedFrom])

  // A send runs in the app's background: refresh until its delivery count arrives.
  useEffect(() => {
    if (!data?.items?.some((c) => c.delivered === null)) return
    const id = setTimeout(reload, 4000)
    return () => clearTimeout(id)
  }, [data, reload])

  const count = target === 'user' ? null : data?.targets?.[target] ?? null
  const hasTranslations = Object.keys(translations).length > 0
  const auto = Object.fromEntries((data?.automatic ?? []).map((a) => [a.kind, a]))

  const translate = async () => {
    setBusy('translate')
    try {
      const r = await api.translateAppCampaign(appId, title.trim(), body.trim())
      setTranslations(r.translations)
      setTranslatedFrom(`${title}\n${body}`)
      setCleared(false)
    } catch (e) {
      toast(e instanceof ApiError && e.code === 'translate_failed' ? t('pushApp.translateFailed') : (e as Error).message, 'error')
    } finally {
      setBusy(null)
    }
  }

  const sendCampaign = async (c: { title: string; body: string; target: AppCampaignTarget; target_email: string; translations: CampaignTranslations }) => {
    try {
      const r = await api.sendAppCampaign(appId, c)
      setSent(r.recipients)
      reload()
      return true
    } catch (e) {
      toast(e instanceof ApiError && e.code === 'no_audience' ? t('pushApp.nobody') : (e as Error).message, 'error')
      return false
    }
  }

  const send = async () => {
    setBusy('send')
    const ok = await sendCampaign({ title: title.trim(), body: body.trim(), target, target_email: target === 'user' ? emails.trim() : '', translations })
    setBusy(null)
    if (ok) {
      setTitle('')
      setBody('')
      setEmails('')
      setTranslations({})
      setTranslatedFrom(null)
      setCleared(false)
    }
  }

  const canSend = !!title.trim() && !!body.trim() && busy === null && (target === 'user' ? !!emails.trim() : (count ?? 0) > 0)

  return (
    <div className="grid items-start gap-4 xl:grid-cols-5">
      <div className="space-y-4 xl:col-span-2">
        <Card>
          <CardHeader title={t('push.compose')} description={t('pushApp.composeDesc')} />
          <div className="space-y-3 p-4">
            {appPicker}
            <Field label={t('push.titleField')} htmlFor="app-push-title">
              <Input id="app-push-title" maxLength={100} placeholder={t('pushApp.titlePlaceholder')} value={title} onChange={(e) => setTitle(e.target.value)} />
            </Field>
            <Field label={t('push.bodyField')} htmlFor="app-push-body" hint={`${body.length}/500`}>
              <textarea
                id="app-push-body"
                maxLength={500}
                rows={3}
                value={body}
                onChange={(e) => setBody(e.target.value)}
                className="w-full rounded-md border border-border-strong bg-surface-2 px-3 py-2 text-[13px] text-fg focus:outline-none focus:ring-2 focus:ring-accent/30"
              />
            </Field>

            <div className="space-y-1.5">
              <Button
                size="sm"
                icon={<Languages className="h-3.5 w-3.5" aria-hidden />}
                loading={busy === 'translate'}
                disabled={!title.trim() || !body.trim() || busy !== null}
                onClick={() => void translate()}
              >
                {busy === 'translate' ? t('pushApp.translating') : t('pushApp.translate')}
              </Button>
              <p className="text-2xs text-subtle">{cleared ? t('pushApp.translationsCleared') : t('pushApp.translateNote')}</p>
            </div>

            {hasTranslations && (
              <div className="rounded-md border border-border p-3">
                <div className="mb-1 flex items-center justify-between gap-2">
                  <h4 className="text-xs font-medium text-fg">{t('pushApp.translations', { n: Object.keys(translations).length })}</h4>
                  <button
                    type="button"
                    className="text-2xs text-subtle hover:text-fg"
                    onClick={() => {
                      setTranslations({})
                      setTranslatedFrom(null)
                    }}
                  >
                    {t('pushApp.removeTranslations')}
                  </button>
                </div>
                <p className="mb-2 text-2xs text-subtle">{t('pushApp.reviewTranslations')}</p>
                <div className="scrollbar-thin max-h-96 space-y-3 overflow-y-auto pe-1">
                  {(data?.languages?.length ? data.languages : Object.keys(translations))
                    .filter((code) => translations[code])
                    .map((code) => (
                      <div key={code} dir={code === 'ar' ? 'rtl' : undefined} className="space-y-1">
                        <div className="text-2xs font-medium uppercase text-subtle">{LANG_NAMES[code] ?? code}</div>
                        <Input
                          aria-label={`${code} title`}
                          value={translations[code].title}
                          onChange={(e) => setTranslations((x) => ({ ...x, [code]: { ...x[code], title: e.target.value } }))}
                        />
                        <textarea
                          aria-label={`${code} body`}
                          rows={2}
                          value={translations[code].body}
                          onChange={(e) => setTranslations((x) => ({ ...x, [code]: { ...x[code], body: e.target.value } }))}
                          className="w-full rounded-md border border-border-strong bg-surface-2 px-3 py-1.5 text-xs text-fg focus:outline-none"
                        />
                      </div>
                    ))}
                </div>
              </div>
            )}

            <div>
              <div className="mb-1.5 text-xs font-medium text-muted">{t('push.audience')}</div>
              <div className="grid grid-cols-2 gap-1.5">
                {TARGETS.map(({ key, icon: Icon }) => {
                  const n = key === 'user' ? null : data?.targets?.[key]
                  const on = key === target
                  return (
                    <button
                      key={key}
                      type="button"
                      aria-pressed={on}
                      onClick={() => setTarget(key)}
                      className={`flex items-center gap-2 rounded-md border px-2.5 py-2 text-start text-xs ${
                        on ? 'border-accent bg-accent/10 text-fg' : 'border-border text-muted hover:bg-surface-2'
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden />
                      <span className="min-w-0 flex-1 truncate">{t(`pushApp.target.${key}`)}</span>
                      {n !== null && n !== undefined && <span className="tabular text-subtle">{formatNumber(n)}</span>}
                    </button>
                  )
                })}
              </div>
              <p className="mt-1.5 text-2xs text-subtle">{t(`pushApp.targetDesc.${target}`)}</p>
            </div>

            {target === 'user' && (
              <Field label={t('pushApp.emails')} htmlFor="app-push-emails" hint={t('pushApp.emailsHint')}>
                <Input id="app-push-emails" dir="ltr" placeholder={t('pushApp.emailsPlaceholder')} value={emails} onChange={(e) => setEmails(e.target.value)} />
              </Field>
            )}

            {sent !== null && (
              <p className="rounded-md border border-pos/30 bg-pos/5 p-2.5 text-xs text-pos">{t('pushApp.goingOut', { n: formatNumber(sent) })}</p>
            )}

            <div className="space-y-1.5">
              <Button
                variant="primary"
                className="w-full justify-center"
                loading={busy === 'send'}
                disabled={!canSend}
                icon={<Send className="h-3.5 w-3.5" aria-hidden />}
                onClick={() => void send()}
              >
                {target !== 'user' && count === 0 ? t('pushApp.nobody') : count !== null ? t('pushApp.sendTo', { n: formatNumber(count) }) : t('push.send')}
              </Button>
              <p className="text-center text-2xs text-subtle">{t('pushApp.notifOffNote')}</p>
            </div>
          </div>
        </Card>

        {!!data?.automatic?.length && (
          <Card>
            <CardHeader title={t('pushApp.automatic')} description={t('pushApp.automaticDesc')} />
            <ul className="divide-y divide-border">
              {data.automatic.map((a) => (
                <li key={a.kind} className="flex gap-3 px-4 py-3 text-[13px]">
                  <Zap className="mt-0.5 h-3.5 w-3.5 shrink-0 text-accent" aria-hidden />
                  <span>
                    <span className="block font-medium text-fg">{label(a.title)}</span>
                    <span className="block text-xs text-subtle">{label(a.description)}</span>
                  </span>
                </li>
              ))}
            </ul>
          </Card>
        )}
      </div>

      <Card className="xl:col-span-3">
        <CardHeader title={t('push.history')} description={data?.items ? t('pushApp.historyCount', { n: data.items.length }) : undefined} />
        {error && !data ? (
          <ErrorState error={error} onRetry={reload} />
        ) : data?.error ? (
          <p className="p-4 text-xs text-neg">{data.error}</p>
        ) : loading && !data ? (
          <div className="space-y-2 p-4">
            <Skeleton className="h-14" />
            <Skeleton className="h-14" />
          </div>
        ) : !data?.items?.length ? (
          <EmptyState icon={<BellRing className="h-4 w-4" />} title={t('push.emptyTitle')} description={t('push.emptyBody')} />
        ) : (
          <ul className="divide-y divide-border">
            {data.items.map((c) => {
              const automatic = c.kind !== 'manual'
              const a = auto[c.kind]
              const Icon = ICON[c.target] ?? Users
              const langs = Object.keys(c.translations ?? {}).length
              return (
                <li key={c.id} className="px-4 py-3 text-[13px]">
                  <div className="flex flex-wrap items-start gap-2">
                    <div className="min-w-0 flex-1">
                      <div className="font-medium text-fg">{automatic && a ? label(a.title) : c.title}</div>
                      <div className="mt-0.5 line-clamp-2 text-xs text-muted">{automatic && a ? label(a.description) : c.body}</div>
                    </div>
                    <div className="shrink-0 text-end text-2xs text-subtle">
                      <div>{c.sent_at}</div>
                      {c.sent_by && <div>{c.sent_by}</div>}
                    </div>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    <Badge>
                      <Icon className="me-1 inline h-3 w-3" aria-hidden />
                      {c.target === 'user' ? c.target_email : t(`pushApp.target.${c.target as AppCampaignTarget}`)}
                    </Badge>
                    {langs > 0 && <Badge tone="info">{t('pushApp.inLanguages', { n: langs })}</Badge>}
                    {automatic && (
                      <Badge tone="accent">
                        <Zap className="me-1 inline h-3 w-3" aria-hidden />
                        {t('pushApp.automaticBadge')}
                      </Badge>
                    )}
                    <span className="text-2xs text-subtle">
                      {c.delivered === null
                        ? t('pushApp.goingOutRow', { n: formatNumber(c.recipients) })
                        : t('pushApp.reached', { n: formatNumber(c.recipients), devices: formatNumber(c.delivered) })}
                    </span>
                    <span className="ms-auto flex gap-1">
                      {!automatic && (
                        <Button size="sm" icon={<RotateCw className="h-3 w-3" aria-hidden />} onClick={() => setResend(c)}>
                          {t('pushApp.resend')}
                        </Button>
                      )}
                      <Button size="sm" icon={<Trash2 className="h-3 w-3" aria-hidden />} onClick={() => setRemove(c)}>
                        {t('common.delete')}
                      </Button>
                    </span>
                  </div>
                </li>
              )
            })}
          </ul>
        )}
      </Card>

      <ConfirmDialog
        open={resend !== null}
        onClose={() => setResend(null)}
        danger={false}
        title={t('pushApp.resendTitle', { title: resend?.title ?? '' })}
        description={t('pushApp.resendBody')}
        confirmLabel={t('pushApp.resend')}
        onConfirm={async () => {
          if (!resend) return
          await sendCampaign({
            title: resend.title,
            body: resend.body,
            target: resend.target as AppCampaignTarget,
            target_email: resend.target_email,
            translations: resend.translations ?? {},
          })
          setResend(null)
        }}
      />
      <ConfirmDialog
        open={remove !== null}
        onClose={() => setRemove(null)}
        title={t('pushApp.deleteTitle')}
        description={t('pushApp.deleteBody')}
        confirmLabel={t('common.delete')}
        onConfirm={async () => {
          if (!remove) return
          await api.deleteAppCampaign(appId, remove.id)
          setRemove(null)
          reload()
        }}
      />
    </div>
  )
}
