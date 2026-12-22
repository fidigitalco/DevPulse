import { Check, Lock, Sparkles } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { PageHeader } from '@/components/layout/PageHeader'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'
import { MODULE_TEXT, PRO_FEATURES, useHasFeature } from '@/lib/audience'
import type { ProFeature } from '@/lib/types'

/** Leads to the payment page, where the prices are shown before Stripe Checkout starts. */
export function UpgradeButton() {
  const { t } = useT()
  return (
    <Link to="/billing">
      <Button variant="primary" icon={<Sparkles className="h-3.5 w-3.5" aria-hidden />}>
        {t('pro.upgrade')}
      </Button>
    </Link>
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
  return <LockedCard title={t('pro.lockedTitle', { module: t(MODULE_TEXT[feature].name) })} description={t(MODULE_TEXT[feature].desc)} />
}

/** A whole page that is part of Pro: without it, only the title and the upgrade card are rendered. */
export function ProPage({ feature, children }: { feature: ProFeature; children: ReactNode }) {
  const has = useHasFeature(feature)
  const { t } = useT()
  if (has) return <>{children}</>
  return (
    <>
      <PageHeader title={t(MODULE_TEXT[feature].name)} />
      <ProGate feature={feature}>{children}</ProGate>
    </>
  )
}

/** What Pro includes, with the way to the payment page. */
export function LockedCard({ title, description }: { title: string; description: string }) {
  const { t } = useT()
  return (
    <Card className="mx-auto max-w-2xl p-8 text-center">
      <div className="mx-auto mb-4 flex h-10 w-10 items-center justify-center rounded-full border border-accent/30 bg-accent/10 text-accent">
        <Lock className="h-4 w-4" aria-hidden />
      </div>
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="mx-auto mt-1.5 max-w-md text-[13px] leading-relaxed text-subtle">{description}</p>
      <ul className="mx-auto mt-5 grid max-w-md gap-1.5 text-start text-[13px] sm:grid-cols-2">
        {PRO_FEATURES.map((f) => (
          <li key={f} className="flex items-center gap-2 text-muted">
            <Check className="h-3.5 w-3.5 text-accent" aria-hidden />
            {t(MODULE_TEXT[f].name)}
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
