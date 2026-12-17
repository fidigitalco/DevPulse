import { PlanTab } from '@/components/audience/PlanTab'
import { PageHeader } from '@/components/layout/PageHeader'
import { ErrorState, Skeleton } from '@/components/ui/States'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'

export default function BillingPage() {
  const { settings, settingsError, reloadSettings } = useWorkspace()
  const { t } = useT()
  const pro = settings?.plan.effective_plan === 'pro'
  return (
    <>
      <PageHeader title={t('nav.billing')} description={settings && t(pro ? 'plan.titlePro' : 'bill.desc')} />
      <div className="mx-auto max-w-4xl">
        {settings ? (
          <PlanTab settings={settings} />
        ) : settingsError ? (
          <ErrorState error={settingsError} onRetry={reloadSettings} />
        ) : (
          <Skeleton className="h-96 rounded-lg" />
        )}
      </div>
    </>
  )
}
