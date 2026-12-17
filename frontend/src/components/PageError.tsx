import { useRouteError } from 'react-router-dom'
import { ErrorState } from '@/components/ui/States'

/** Shown in place of a page that failed to load or crashed; the menu around it keeps working. */
export function PageError() {
  const error = useRouteError()
  return (
    <div className="flex min-h-[60vh] items-center justify-center">
      <ErrorState error={error instanceof Error ? error : new Error(String(error))} onRetry={() => window.location.reload()} />
    </div>
  )
}
