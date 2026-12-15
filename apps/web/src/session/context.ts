import { createContext, useContext } from 'react'
import type { Me, Workspace } from '../api/contract'
import type { AppError } from '../api/errors'

export type Session = {
  mode: 'mock' | 'live'
  status: 'loading' | 'signed-out' | 'ready' | 'error'
  me?: Me
  workspace?: Workspace
  error?: AppError
  canWrite: (workspaceId?: Workspace['id']) => boolean
  selectWorkspace: (workspaceId: Workspace['id']) => void
  signIn: () => Promise<void>
  signInWithEmail?: (email: string, password: string) => Promise<void>
  signUpWithEmail?: (email: string, password: string) => Promise<void>
  resetPassword?: (email: string) => Promise<void>
  signOut: () => Promise<void>
  retry: () => void
}

export const SessionContext = createContext<Session | null>(null)
export const useSession = () => {
  const session = useContext(SessionContext)
  if (!session) throw new Error('useSession requires SessionProvider.')
  return session
}
