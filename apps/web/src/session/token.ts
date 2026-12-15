import { AppError, abortable, isOffline } from '../api/errors'
import type { TokenProvider } from '../api/http-adapter'

export type TokenUser = { uid: string; getIdToken(forceRefresh?: boolean): Promise<string> }

// ASSUMPTION(A-016, docs/ARCHITECTURE External services). One forced refresh for a rejected
// token, shared across requests for the same Firebase user. Firebase handles normal expiry.
export function createTokenProvider(current: () => TokenUser | null): TokenProvider {
  let refresh: { user: TokenUser; rejected: string; promise: Promise<string> } | undefined
  const owners = new Map<string, TokenUser>()
  return async (signal, rejectedToken) => {
    const user = current()
    if (!user) return null
    if (rejectedToken && owners.get(rejectedToken) !== user) return null
    try {
      const read = user.getIdToken()
      const token = signal ? await abortable(read, signal) : await read
      let value = token
      if (token === rejectedToken) {
        if (!refresh || refresh.user !== user || refresh.rejected !== token) {
          const entry = { user, rejected: token, promise: user.getIdToken(true) }
          refresh = entry
          void entry.promise.catch(() => { if (refresh === entry) refresh = undefined })
        }
        value = signal ? await abortable(refresh.promise, signal) : await refresh.promise
      }
      if (current() !== user) return null
      if (owners.size >= 16) owners.delete(owners.keys().next().value!)
      owners.set(value, user)
      return value
    } catch (error) {
      signal?.throwIfAborted()
      if (current() !== user) return null
      const code = error && typeof error === 'object' && 'code' in error ? error.code : null
      if (code === 'auth/user-token-expired' || code === 'auth/user-disabled') return null
      throw AppError.client(isOffline() ? 'OFFLINE' : code === 'auth/network-request-failed' ? 'NETWORK' : 'AUTH_FAILED')
    }
  }
}
