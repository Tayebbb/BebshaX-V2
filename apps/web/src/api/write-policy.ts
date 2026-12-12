import type { Me, Workspace } from './contract'
import { apiError } from './errors'

export type WorkspaceAccess = () => { scope: string; me?: Me }

// ASSUMPTION(A-016, docs/ARCHITECTURE Access and control). Use workspace bindings learned
// from decoded responses. The server authorizes resources whose workspace is still unknown.
export function createWritePolicy(access?: WorkspaceAccess) {
  const known = new Map<string, string>()
  let scope: string | undefined
  function current() {
    const session = access?.()
    if (scope !== session?.scope) {
      known.clear()
      scope = session?.scope
    }
    return session
  }
  function remember(record: unknown) {
    if (!record || typeof record !== 'object') return
    if ('items' in record && Array.isArray(record.items)) {
      record.items.forEach(remember)
      return
    }
    if (!('id' in record) || typeof record.id !== 'string' ||
      !('workspace_id' in record) || typeof record.workspace_id !== 'string') return
    if (known.size >= 512) known.delete(known.keys().next().value!)
    known.set(record.id, record.workspace_id)
  }
  return {
    scope: () => current()?.scope,
    observe(record: unknown, startedIn: string | undefined) {
      const session = current()
      if (session && session.scope === startedIn) remember(record)
    },
    requireWritable(path: { ws?: unknown; id?: unknown; iid?: unknown }) {
      const me = current()?.me
      const resource = path.id ?? path.iid
      const workspaceId = typeof path.ws === 'string' ? path.ws
        : typeof resource === 'string' ? known.get(resource) : undefined
      if (!me || !workspaceId) return
      const workspace: Workspace | undefined = me.workspaces.find(item => item.id === workspaceId)
      if (workspace?.kind === 'DEMO') throw apiError('READ_ONLY_WORKSPACE', 'The Demo workspace is read-only.')
      if (workspace?.kind !== 'PERSONAL' || workspace.owner_user_id !== me.user.id) {
        throw apiError('NOT_FOUND', 'The requested resource was not found.')
      }
    },
  }
}
