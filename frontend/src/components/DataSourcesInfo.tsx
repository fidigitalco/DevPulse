import { ArrowRight, Code2, Plug } from 'lucide-react'
import type { ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { Button } from '@/components/ui/Button'
import { useWorkspace } from '@/context/WorkspaceContext'
import { useT } from '@/i18n/I18nProvider'

/**
 * What connecting integrations fills in by itself, and what needs the SDK inside the app, so a new
 * workspace knows why Users, Premium or Sources stay empty after connecting the stores.
 */
export function DataSourcesInfo() {
  const { t } = useT()
  const navigate = useNavigate()
  const { apps } = useWorkspace()
  const own = (apps ?? []).filter((a) => !a.is_demo)
  // With a single app, go straight to its SDK settings.
  const sdkTarget = own.length === 1 ? `/applications/${own[0].id}#sdk` : '/applications'
  return (
    <section aria-labelledby="data-sources-title" className="mb-4 rounded-lg border border-border bg-surface p-4">
      <h2 id="data-sources-title" className="mb-3 text-[13px] font-semibold text-fg">
        {t('info.title')}
      </h2>
      <div className="grid gap-3 md:grid-cols-2">
        <Column icon={<Plug className="h-4 w-4 text-accent" aria-hidden />} title={t('info.intTitle')}>
          <p>{t('info.intBody')}</p>
          <p className="text-subtle">{t('info.intTiming')}</p>
        </Column>
        <Column icon={<Code2 className="h-4 w-4 text-info" aria-hidden />} title={t('info.sdkTitle')}>
          <p>{t('info.sdkBody')}</p>
          <p className="text-subtle">{t('info.sdkHint')}</p>
          <Button size="sm" className="mt-1" icon={<ArrowRight className="h-3.5 w-3.5" aria-hidden />} onClick={() => navigate(sdkTarget)}>
            {t('info.sdkCta')}
          </Button>
        </Column>
      </div>
    </section>
  )
}

function Column({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <div className="space-y-1.5 rounded-md border border-border bg-surface-2/40 p-3 text-xs leading-relaxed text-muted">
      <h3 className="flex items-center gap-2 text-[13px] font-medium text-fg">
        {icon}
        {title}
      </h3>
      {children}
    </div>
  )
}
