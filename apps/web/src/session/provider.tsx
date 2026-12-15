import { useState, useSyncExternalStore, type ReactNode } from 'react'
import { ApiProvider } from '../api/provider'
import { useGetMe } from '../api/hooks'
import { apiError, asAppError } from '../api/errors'
import type { Workspace } from '../api/contract'
import { RoleContext } from '../contexts'
import { SessionContext, type Session } from './context'
import { canWriteWorkspace, roleFromSession } from './permissions'
import type { AppRuntime } from './runtime'

function Account({ runtime, identity, children }: { runtime: AppRuntime; identity: ReturnType<AppRuntime['identity']>; children: ReactNode }) {
  const query = useGetMe({ enabled: identity.credential === 'signed-in' })
  const [workspaceId, setWorkspace] = useState<Workspace['id']>()
  const verified = query.data && query.data.user.firebase_uid === identity.uid ? query.data : undefined
  const mismatch = query.data && !verified ? apiError('UNAUTHENTICATED', 'Session identity mismatch.') : undefined
  const error = mismatch ?? (query.error ? asAppError(query.error) : undefined)
  const me = error ? undefined : verified
  const workspace = me?.workspaces.find(item => item.id === workspaceId)
    ?? me?.workspaces.find(item => canWriteWorkspace(me, item.id)) ?? me?.workspaces[0]
  const session: Session = {
    mode: runtime.mode,
    status: identity.credential === 'signed-out' ? 'signed-out' : error ? 'error' : me ? 'ready' : 'loading',
    me, workspace, error,
    canWrite: (id = workspace?.id) => canWriteWorkspace(me, id),
    selectWorkspace: (id) => { if (me?.workspaces.some(item => item.id === id)) setWorkspace(id) },
    signIn: runtime.signIn, signInWithEmail: runtime.signInWithEmail, signUpWithEmail: runtime.signUpWithEmail, resetPassword: runtime.resetPassword, signOut: runtime.signOut, retry: () => { void query.refetch() },
  }
  return <SessionContext.Provider value={session}>
    <RoleContext.Provider value={{ role: roleFromSession(me), setRole: runtime.setRole }}>{children}</RoleContext.Provider>
  </SessionContext.Provider>
}

export function SessionProvider({ runtime, children }: { runtime: AppRuntime; children: ReactNode }) {
  const identity = useSyncExternalStore(runtime.subscribe, runtime.identity)
  return <ApiProvider api={runtime.api} queryClient={runtime.queryClient} scope={identity.scope}>
    <Account key={identity.scope} runtime={runtime} identity={identity}>{children}</Account>
  </ApiProvider>
}
