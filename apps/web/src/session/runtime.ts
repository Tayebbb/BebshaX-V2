import { QueryClient } from '@tanstack/react-query'
import { createApiClient } from '../api/client'
import { parseApiConfig } from '../api/config'
import { diagnostics } from '../api/diagnostics'
import type { Me } from '../api/contract'
import { apiKey } from '../api/hooks'
import type { Role } from '../contexts'

const roleKey = 'bebshax-role'
type Identity = { scope: string; credential: 'loading' | 'signed-out' | 'signed-in'; uid: string | null }

export async function createRuntime() {
  const config = parseApiConfig(import.meta.env)
  const firebase = config.mode === 'live' ? (await import('./firebase')).createFirebaseSession(import.meta.env) : undefined
  const readRole = (): Role => {
    if (config.mode !== 'mock') return 'visitor'
    const search = new URLSearchParams(location.search).get('role')
    if (search === 'visitor' || search === 'founder' || search === 'judge') {
      localStorage.setItem(roleKey, search)
      return search
    }
    const stored = localStorage.getItem(roleKey)
    return stored === 'founder' || stored === 'judge' ? stored : 'visitor'
  }
  let mockRole = readRole()
  let revision = 0
  let sessionRequest = new AbortController()
  let identity: Identity = { scope: 'initial', credential: 'loading', uid: null }
  const queryClient = new QueryClient({ defaultOptions: {
    queries: { networkMode: 'always' },
    mutations: { networkMode: 'always' },
  } })
  const listeners = new Set<() => void>()
  const change = (credential: Identity['credential'], uid: string | null) => {
    if (identity.credential === credential && identity.uid === uid) return
    sessionRequest.abort()
    sessionRequest = new AbortController()
    queryClient.clear()
    diagnostics.clear()
    identity = { credential, uid, scope: `${config.mode}/${++revision}` }
    for (const listener of listeners) listener()
  }
  const syncMockRole = () => change(mockRole === 'visitor' ? 'signed-out' : 'signed-in', mockRole === 'visitor' ? null : `mock-${mockRole}`)
  const setRole = (role: Role) => {
    if (config.mode !== 'mock') return
    mockRole = role
    localStorage.setItem(roleKey, role)
    const url = new URL(location.href)
    if (url.searchParams.has('role')) {
      url.searchParams.delete('role')
      history.replaceState(history.state, '', url)
    }
    syncMockRole()
  }
  const client = createApiClient({
    getToken: firebase?.getToken,
    getSessionSignal: () => sessionRequest.signal,
    workspaceAccess: () => {
      const me = queryClient.getQueryData<Me>(apiKey(identity.scope, 'auth', 'me'))
      return { scope: identity.scope, me: me?.user.firebase_uid === identity.uid ? me : undefined }
    },
    mock: {
      getRole: () => mockRole,
      getFaultSearch: import.meta.env.DEV ? () => location.search : undefined,
      storage: config.mode === 'mock' ? sessionStorage : undefined,
    },
  })
  if (firebase) firebase.observe(uid => change(uid ? 'signed-in' : 'signed-out', uid))
  else syncMockRole()

  return {
    ...client, queryClient,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => { listeners.delete(listener) }
    },
    identity: () => identity, setRole,
    signIn: firebase?.signIn ?? (async () => setRole('founder')),
    signOut: firebase?.signOut ?? (async () => setRole('visitor')),
  }
}
export type AppRuntime = Awaited<ReturnType<typeof createRuntime>>
