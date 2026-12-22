import { useAuth } from '@/context/AuthContext'
import { useWorkspace } from '@/context/WorkspaceContext'

/** Whether the signed-in user owns the current workspace (owner-only settings and actions). */
export function useIsOwner(): boolean {
  const { state } = useAuth()
  const { settings } = useWorkspace()
  const id = settings?.workspace.id
  if (state.status !== 'signed-in' || id === undefined) return false
  return state.session.workspaces.find((w) => w.id === id)?.role === 'owner'
}
