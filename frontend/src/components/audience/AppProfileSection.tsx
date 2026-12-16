import { Lock, Monitor, ShieldAlert, Smartphone } from 'lucide-react'
import type { ReactNode } from 'react'
import { PlatformIcon } from '@/components/audience/labels'
import { Badge } from '@/components/ui/Badge'
import { Skeleton } from '@/components/ui/States'
import { useT } from '@/i18n/I18nProvider'
import { countryName, flag, platformLabel } from '@/lib/audience'
import { formatBytes, formatNumber } from '@/lib/format'
import type { AppLabel, AppProfileResponse } from '@/lib/types'

/** A label the app sent: plain text, or one text per language (UI language, else English). */
function useAppLabel() {
  const { lang } = useT()
  const base = lang.code.split('-')[0]
  return (label: AppLabel | undefined) => {
    if (!label) return ''
    if (typeof label === 'string') return label
    return label[lang.code] ?? label[base] ?? label.en ?? Object.values(label)[0] ?? ''
  }
}

/**
 * The account as the app's own admin panel sees it, read live from the app's admin connector:
 * counts, extra fields, sessions per platform, devices, storage, a private breakdown and
 * security events. Shown only when the app answers; nothing here is stored in DevPulse.
 */
export function AppProfileSection({ data, loading }: { data: AppProfileResponse | undefined; loading: boolean }) {
  const { t, lang } = useT()
  const label = useAppLabel()
  if (loading && !data) return <Skeleton className="h-24" />
  if (!data?.available) return null
  if (data.error) {
    return <p className="rounded-md border border-warn/30 bg-warn/5 p-2.5 text-xs text-warn">{t('users.appProfileError', { error: data.error })}</p>
  }
  const p = data.profile
  if (!p) return null
  const unknown = t('users.unknown')

  return (
    <section className="space-y-4">
      <h3 className="text-xs font-medium uppercase tracking-wider text-subtle">{t('users.fromTheApp')}</h3>

      {!!p.stats?.length && (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          {p.stats.map((s) => (
            <div key={s.key} className="rounded-md border border-border bg-surface-2/50 p-2.5">
              <div className="text-lg font-semibold tabular text-fg">{formatNumber(s.value)}</div>
              <div className="text-2xs text-subtle">{label(s.label)}</div>
            </div>
          ))}
        </div>
      )}

      {!!p.fields?.length && (
        <dl className="grid gap-x-6 gap-y-1.5 text-[13px] sm:grid-cols-2">
          {p.fields
            .filter((f) => f.value)
            .map((f, i) => (
              <div key={i} className="flex justify-between gap-3">
                <dt className="text-subtle">{label(f.label)}</dt>
                <dd className="min-w-0 truncate text-end text-fg">
                  {f.kind === 'country' && /^[A-Za-z]{2}$/.test(f.value) ? (
                    `${flag(f.value)} ${countryName(f.value, lang.code)}`
                  ) : f.kind === 'code' ? (
                    <code dir="ltr" className="text-xs">
                      {f.value}
                    </code>
                  ) : (
                    f.value
                  )}
                </dd>
              </div>
            ))}
        </dl>
      )}

      {!!p.sessions?.length && (
        <Block title={t('users.sessionsTitle')} hint={t('users.sessionsHint')}>
          <ul className="space-y-1.5 text-[13px]">
            {p.sessions.map((s, i) => (
              <li key={i} className="flex items-center gap-2">
                {s.platform === 'web' ? (
                  <Monitor className="h-3.5 w-3.5 text-subtle" aria-hidden />
                ) : (
                  <Smartphone className="h-3.5 w-3.5 text-subtle" aria-hidden />
                )}
                <span className="text-fg">{platformLabel(s.platform, unknown)}</span>
                {s.active ? (
                  <Badge tone="pos" dot>
                    {t('users.activeNow')}
                  </Badge>
                ) : (
                  <span className="text-xs text-subtle">{s.last_seen ? t('users.lastActiveAt', { at: s.last_seen }) : t('users.notUsedYet')}</span>
                )}
                {s.count > 1 && <span className="ms-auto text-2xs text-subtle">{t('users.sessionsN', { n: formatNumber(s.count) })}</span>}
              </li>
            ))}
          </ul>
        </Block>
      )}

      {!!p.devices?.length && (
        <Block title={t('users.devicesTitle', { n: p.devices.length })}>
          <ul className="space-y-1.5 text-[13px]">
            {p.devices.map((d, i) => (
              <li
                key={i}
                className="flex items-center gap-2"
                title={d.first_seen ? t('users.deviceHint', { first: d.first_seen, n: formatNumber(d.count) }) : undefined}
              >
                <PlatformIcon platform={d.platform} />
                <span className="text-fg">{platformLabel(d.platform, unknown)}</span>
                <span className={d.active ? 'text-xs text-pos' : 'text-xs text-subtle'}>{d.active ? t('users.deviceActive') : t('users.deviceInactive')}</span>
                <span className="ms-auto text-2xs text-subtle">{t('users.updatedAt', { at: d.last_seen })}</span>
              </li>
            ))}
          </ul>
        </Block>
      )}

      {p.storage && (p.storage.total_bytes > 0 || p.storage.files > 0) && (
        <Block title={t('users.storageTitle')}>
          <p className="text-[13px] text-fg">
            {formatBytes(p.storage.total_bytes)} <span className="text-xs text-subtle">· {t('users.filesN', { n: formatNumber(p.storage.files) })}</span>
          </p>
          {!!p.storage.parts.length && (
            <p className="mt-0.5 text-xs text-subtle">{p.storage.parts.map((x) => `${label(x.label)} ${formatBytes(x.bytes)}`).join(' · ')}</p>
          )}
        </Block>
      )}

      {p.breakdown && p.breakdown.items.length > 0 && (
        <Block title={label(p.breakdown.title)}>
          {p.breakdown.note && (
            <p className="mb-2 flex items-start gap-1.5 text-2xs text-subtle">
              <Lock className="mt-px h-3 w-3 shrink-0" aria-hidden />
              {label(p.breakdown.note)}
            </p>
          )}
          <div className="flex flex-wrap gap-1.5">
            {p.breakdown.items.map((x) => (
              <Badge key={x.label}>
                {x.label} · {formatNumber(x.value)}
              </Badge>
            ))}
          </div>
        </Block>
      )}

      {!!p.security?.length && (
        <div className="rounded-md border border-neg/30 bg-neg/5 p-3">
          <h4 className="mb-1.5 flex items-center gap-1.5 text-[13px] font-medium text-neg">
            <ShieldAlert className="h-3.5 w-3.5" aria-hidden />
            {t('users.securityTitle', { n: p.security.length })}
          </h4>
          <ul className="space-y-1 text-xs text-muted">
            {p.security.map((e, i) => (
              <li key={i}>
                {e.at} · {e.message}
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

function Block({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <div>
      <h4 className="mb-1.5 text-xs font-medium text-muted" title={hint}>
        {title}
      </h4>
      {children}
    </div>
  )
}
