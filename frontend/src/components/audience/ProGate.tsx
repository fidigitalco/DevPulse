import { Check, Lock, Sparkles } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { useToast } from '@/context/ToastContext'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'
import { api } from '@/lib/api'
import { PRO_FEATURES, useHasFeature } from '@/lib/audience'
import type { ProFeature } from '@/lib/types'

/** Starts Stripe Checkout when billing is configured, otherwise points to the plan settings. */
export function UpgradeButton({ size = 'md' }: { size?: 'sm' | 'md' }) {
  const { settings } = useWorkspace()
  const toast = useToast()
  const { t } = useT()
  const [busy, setBusy] = useState(false)
  if (!settings?.plan?.billing_configured) {
    return (
      <Link to="/settings?tab=plan">
        <Button size={size} variant="primary" icon={<Sparkles className="h-3.5 w-3.5" aria-hidden />}>
          {t('pro.seePlans')}
        </Button>
      </Link>
    )
  }
  return (
    <Button
      size={size}
      variant="primary"
      loading={busy}
      icon={<Sparkles className="h-3.5 w-3.5" aria-hidden />}
      onClick={async () => {
        setBusy(true)
        try {
          window.location.href = (await api.checkout()).url
        } catch (e) {
          toast((e as Error).message, 'error')
          setBusy(false)
        }
      }}
    >
      {t('pro.upgrade')}
    </Button>
  )
}

/** Renders the page only when the workspace's plan includes the feature. */
export function ProGate({ feature, children }: { feature: ProFeature; children: ReactNode }) {
  const has = useHasFeature(feature)
  const { settingsError, reloadSettings } = useWorkspace()
  const { t } = useT()
  // Without the plan we cannot tell; a failed settings request must not leave a skeleton forever.
  if (has === undefined && settingsError) return <Card><ErrorState error={settingsError} onRetry={() => void reloadSettings()} /></Card>
  if (has === undefined) return <Skeleton className="h-72 rounded-lg" />
  if (has) return <>{children}</>
  return (
    <Card className="mx-auto max-w-2xl p-8 text-center">
      <div className="mx-auto mb-4 flex h-10 w-10 items-center justify-center rounded-full border border-accent/30 bg-accent/10 text-accent">
        <Lock className="h-4 w-4" aria-hidden />
      </div>
      <h2 className="text-base font-semibold">{t('pro.lockedTitle', { module: t(`pro.module.${feature}`) })}</h2>
      <p className="mx-auto mt-1.5 max-w-md text-[13px] leading-relaxed text-subtle">{t(`pro.desc.${feature}`)}</p>
      <ul className="mx-auto mt-5 grid max-w-md gap-1.5 text-start text-[13px] sm:grid-cols-2">
        {PRO_FEATURES.map((f) => (
          <li key={f} className="flex items-center gap-2 text-muted">
            <Check className="h-3.5 w-3.5 text-accent" aria-hidden />
            {t(`pro.module.${f}`)}
          </li>
        ))}
      </ul>
      <div className="mt-6 flex justify-center">
        <UpgradeButton />
      </div>
      <p className="mt-3 text-2xs text-subtle">{t('pro.dataKept')}</p>
    </Card>
  )
}
