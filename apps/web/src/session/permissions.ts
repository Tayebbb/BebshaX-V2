import type { Me, Workspace } from '../api/contract'
import type { Role } from '../contexts'

// ASSUMPTION(A-016, COVERAGE E01). GET /me carries workspaces, without a Judge token claim.
export function canWriteWorkspace(me: Me | undefined, workspaceId: Workspace['id'] | undefined): boolean {
  return Boolean(me?.workspaces.some(workspace =>
    workspace.id === workspaceId && workspace.kind === 'PERSONAL' && workspace.owner_user_id === me.user.id))
}

export function roleFromSession(me?: Me): Role {
  if (!me) return 'visitor'
  return me.workspaces.some(workspace => canWriteWorkspace(me, workspace.id)) ? 'founder' : 'judge'
}
