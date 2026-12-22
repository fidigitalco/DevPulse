import { Check, CreditCard, ExternalLink, Sparkles } from 'lucide-react'
import { useEffect, useState } from 'react'
import { ConfirmDialog } from '@/components/ConfirmDialog'
import { useSearchParams } from 'react-router-dom'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card, CardHeader } from '@/components/ui/Card'
import { Segmented } from '@/components/ui/Segmented'
import { Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useApi } from '@/hooks/useApi'
import { useIsOwner } from '@/hooks/useIsOwner'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { MODULE_TEXT, PRO_FEATURES } from '@/lib/audience'
import { formatDate, formatMoney } from '@/lib/format'
import type { BillingInterval, BillingInvoice, BillingSubscription, SettingsPayload } from '@/lib/types'

const day = (iso: string | null | undefined) => (iso ? formatDate(iso.slice(0, 10), true) : '')

const INVOICE_TONE: Record<string, 'pos' | 'warn' | 'neg' | 'neutral'> = {
  paid: 'pos',
  open: 'warn',
  uncollectible: 'neg',
  void: 'neutral',
}

export function PlanTab({ settings }: { settings: SettingsPayload }) {
  const { reloadSettings } = useWorkspace()
  const toast = useToast()
  const { t } = useT()
  const [params, setParams] = useSearchParams()
  const [busy, setBusy] = useState(false)
  const plan = settings.plan
  const pro = plan.effective_plan === 'pro'
  const billed = plan.has_subscription && plan.billing_configured && !plan.managed_by_server
  const details = useApi(() => (billed ? api.billingSubscription() : Promise.resolve(undefined)), [billed, plan.plan_until])
  const [sub, setSub] = useState<BillingSubscription | null>(null)
  const [confirmCancel, setConfirmCancel] = useState(false)
  useEffect(() => setSub(details.data?.subscription ?? null), [details.data])
  const renewal = day(sub?.current_period_end) || day(plan.plan_until)
  const isOwner = useIsOwner()
  const [interval, setInterval] = useState<BillingInterval>('month')
  const [paying, setPaying] = useState(false)
  const { data: prices, loading: pricesLoading } = useApi(() => api.planPrices(), [])
  const monthly = prices?.find((p) => p.interval === 'month')
  const yearly = prices?.find((p) => p.interval === 'year')
  const price = interval === 'year' ? yearly : monthly
  const saving = monthly && yearly ? Math.round((1 - yearly.amount / (monthly.amount * 12)) * 100) : 0
  const currency = monthly?.currency ?? 'USD'

  const pay = async () => {
    setPaying(true)
    try {
      window.location.href = (await api.checkout(interval)).url
    } catch (e) {
      toast((e as Error).message, 'error')
      setPaying(false)
    }
  }

  // Back from Stripe Checkout: the webhook may land a moment later, so reload once more.
  useEffect(() => {
    const result = params.get('billing')
    if (!result) return
    const rest = new URLSearchParams(params)
    rest.delete('billing')
    setParams(rest, { replace: true })
    if (result === 'success') {
      toast(t('plan.thanks'))
      void reloadSettings()
      // Not cleared on cleanup: removing the parameter above re-runs this effect.
      setTimeout(() => void reloadSettings(), 4000)
    } else if (result === 'cancelled') {
      toast(t('bill.cancelled'))
    }
  }, [params, reloadSettings, setParams, t, toast])

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader
          title={pro ? t('plan.titlePro') : t('plan.current')}
          actions={<Badge tone={pro ? 'accent' : 'neutral'}>{pro ? 'Pro' : 'Free'}</Badge>}
        />
        <div className="space-y-3 p-4 text-[13px]">
          {sub ? (
            <div className="space-y-1">
              {sub.amount_minor != null && sub.currency && (
                <p className="text-base font-semibold tabular text-fg">
                  {t(sub.interval === 'year' ? 'plan.perYear' : 'plan.perMonth', {
                    amount: formatMoney(sub.amount_minor, sub.currency, { precise: true }),
                  })}
                </p>
              )}
              <p className={sub.status === 'past_due' || sub.cancel_at_period_end ? 'text-warn' : 'text-muted'}>
                {sub.status === 'past_due'
                  ? t('plan.pastDue')
                  : sub.cancel_at_period_end
                    ? t('plan.endsOn', { date: day(sub.cancel_at) || renewal })
                    : sub.status === 'trialing' && sub.trial_end
                      ? t('plan.trialUntil', { date: day(sub.trial_end) })
                      : renewal
                        ? t('plan.renewsOn', { date: renewal })
                        : t('plan.proActive')}
              </p>
            </div>
          ) : (
            <p className="text-muted">
              {plan.managed_by_server
                ? t('plan.managedByServer')
                : pro
                  ? plan.plan_until
                    ? t('plan.proUntil', { date: day(plan.plan_until) })
                    : t('plan.proActive')
                  : t('plan.freeDesc', { apps: plan.free_app_limit, days: plan.free_history_days })}
            </p>
          )}
          {pro && !plan.has_subscription && !plan.managed_by_server && (
            <p className="text-xs text-subtle">{t('plan.grantedNoBilling')}</p>
          )}
          {details.error && <p className="text-xs text-neg">{details.error.message}</p>}
          {!plan.managed_by_server && isOwner && (
            <div className="flex flex-wrap gap-2">
              {billed && (
                <Button
                  loading={busy}
                  icon={<CreditCard className="h-3.5 w-3.5" aria-hidden />}
                  onClick={async () => {
                    setBusy(true)
                    try {
                      window.location.href = (await api.billingPortal()).url
                    } catch (e) {
                      toast((e as Error).message, 'error')
                      setBusy(false)
                    }
                  }}
                >
                  {t('plan.manage')}
                </Button>
              )}
              {billed && sub && sub.status !== 'canceled' && !sub.cancel_at_period_end && (
                <Button variant="ghost" onClick={() => setConfirmCancel(true)}>
                  {t('plan.cancel')}
                </Button>
              )}
              {billed && sub?.cancel_at_period_end && (
                <Button
                  variant="primary"
                  onClick={async () => {
                    try {
                      setSub((await api.billingResume()).subscription)
                      toast(t('plan.resumed'))
                      void reloadSettings()
                    } catch (e) {
                      toast((e as Error).message, 'error')
                    }
                  }}
                >
                  {t('plan.resume')}
                </Button>
              )}
            </div>
          )}
        </div>
      </Card>
      {billed && <PaymentHistory invoices={details.data?.invoices} loading={!details.data && !details.error} />}
      <ConfirmDialog
        open={confirmCancel}
        onClose={() => setConfirmCancel(false)}
        title={t('plan.cancelTitle')}
        description={t('plan.cancelBody', { date: renewal })}
        confirmLabel={t('plan.cancel')}
        onConfirm={async () => {
          const r = await api.billingCancel()
          setSub(r.subscription)
          setConfirmCancel(false)
          toast(t('plan.cancelled', { date: day(r.subscription.cancel_at) || day(r.subscription.current_period_end) || renewal }))
          void reloadSettings()
        }}
      />
      {monthly && yearly && (
        <div className="flex items-center justify-center gap-2 pt-2">
          <Segmented
            size="md"
            label={t('nav.billing')}
            value={interval}
            onChange={setInterval}
            options={[
              { value: 'month', label: t('bill.monthly') },
              { value: 'year', label: t('bill.yearly') },
            ]}
          />
          {saving > 0 && <Badge tone="pos">{t('bill.save', { pct: saving })}</Badge>}
        </div>
      )}
      <div className="grid gap-4 sm:grid-cols-2">
        <Card className={!pro ? 'ring-1 ring-accent/30' : undefined}>
          <CardHeader title="Free" description={t('plan.f.tagline')} />
          <p className="px-4 pt-3 text-3xl font-semibold tabular tracking-tight">{formatMoney(0, currency)}</p>
          <ul className="space-y-1.5 p-4 text-[13px] text-muted">
            {[
              t('plan.f.analytics', { apps: plan.free_app_limit }),
              t('plan.f.history', { days: plan.free_history_days }),
              t('plan.f.integrations'),
              t('plan.f.sdk'),
            ].map((k) => (
              <li key={k} className="flex items-center gap-2">
                <Check className="h-3.5 w-3.5 shrink-0 text-accent" aria-hidden />
                {k}
              </li>
            ))}
          </ul>
        </Card>
        <Card className={pro ? 'ring-1 ring-accent/30' : undefined}>
          <CardHeader
            title={
              <span className="inline-flex items-center gap-1.5">
                <Sparkles className="h-3.5 w-3.5 text-accent" aria-hidden />
                Pro
              </span>
            }
            description={t('plan.proTagline')}
          />
          {pricesLoading ? (
            <Skeleton className="mx-4 mt-3 h-9 w-32" />
          ) : (
            price && (
              <p className="px-4 pt-3">
                <span className="text-3xl font-semibold tabular tracking-tight">{formatMoney(price.amount, price.currency)}</span>{' '}
                <span className="text-[13px] text-subtle">{t(interval === 'year' ? 'bill.perYear' : 'bill.perMonth')}</span>
              </p>
            )
          )}
          <ul className="space-y-1.5 p-4 text-[13px] text-muted">
            <li className="flex items-center gap-2">
              <Check className="h-3.5 w-3.5 text-accent" aria-hidden />
              {t('plan.everythingFree')}
            </li>
            <li className="flex items-center gap-2">
              <Check className="h-3.5 w-3.5 text-accent" aria-hidden />
              {t('filter.allApps')}
            </li>
            <li className="flex items-center gap-2">
              <Check className="h-3.5 w-3.5 text-accent" aria-hidden />
              {t('plan.p.history')}
            </li>
            {PRO_FEATURES.map((f) => (
              <li key={f} className="flex items-center gap-2">
                <Check className="h-3.5 w-3.5 text-accent" aria-hidden />
                {t(MODULE_TEXT[f].name)}
              </li>
            ))}
          </ul>
          {!pro && !plan.managed_by_server && (
            <div className="space-y-2 px-4 pb-4">
              <Button
                variant="primary"
                className="w-full"
                loading={paying}
                disabled={!plan.billing_configured || !isOwner}
                icon={<CreditCard className="h-3.5 w-3.5" aria-hidden />}
                onClick={() => void pay()}
              >
                {t('pro.upgrade')}
              </Button>
              <p className="text-center text-2xs text-subtle">
                {!plan.billing_configured ? t('bill.notReady') : !isOwner ? t('bill.ownerOnly') : t('bill.secure')}
              </p>
            </div>
          )}
        </Card>
      </div>
    </div>
  )
}

function PaymentHistory({ invoices, loading }: { invoices: BillingInvoice[] | undefined; loading: boolean }) {
  const { t, tx } = useT()
  return (
    <Card>
      <CardHeader title={t('plan.history')} />
      {loading ? (
        <p className="p-4 text-xs text-subtle">…</p>
      ) : !invoices?.length ? (
        <p className="p-4 text-xs text-subtle">{t('plan.noPayments')}</p>
      ) : (
        <div className="scrollbar-thin overflow-x-auto">
          <table className="w-full text-xs">
            <thead>
              <tr className="border-b border-border text-subtle">
                <th scope="col" className="px-4 py-2 text-start font-medium">{t('plan.colDate')}</th>
                <th scope="col" className="px-4 py-2 text-end font-medium">{t('plan.colAmount')}</th>
                <th scope="col" className="px-4 py-2 text-start font-medium">{t('plan.colStatus')}</th>
                <th scope="col" className="px-4 py-2 text-end font-medium">
                  <span className="sr-only">{t('plan.invoice')}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              {invoices.map((inv) => (
                <tr key={inv.id} className="border-b border-border last:border-0">
                  <td className="px-4 py-2 text-muted">{day(inv.created) || '—'}</td>
                  <td className="px-4 py-2 text-end tabular text-fg">
                    {inv.amount_minor != null ? formatMoney(inv.amount_minor, inv.currency, { precise: true }) : '—'}
                  </td>
                  <td className="px-4 py-2">
                    <Badge tone={INVOICE_TONE[inv.status] ?? 'neutral'}>{tx(`plan.st.${inv.status}`, inv.status)}</Badge>
                  </td>
                  <td className="px-4 py-2 text-end">
                    {(inv.url || inv.pdf) && (
                      <a
                        href={inv.url || inv.pdf || undefined}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 text-accent hover:underline"
                      >
                        {t('plan.invoice')}
                        <ExternalLink className="h-3 w-3" aria-hidden />
                      </a>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}
