import { getApps, initializeApp } from 'firebase/app'
import { getAuth, GoogleAuthProvider, onIdTokenChanged, sendPasswordResetEmail, createUserWithEmailAndPassword, signInWithEmailAndPassword, signInWithPopup, signOut } from 'firebase/auth'
import { AppError, isOffline } from '../api/errors'
import { createTokenProvider } from './token'

export function createFirebaseSession(env: Record<string, unknown>) {
  // ASSUMPTION(A-016, COVERAGE E01). Google sign-in is the enabled Phase 4 provider.
  const required = (key: string) => {
    const value = env[key]
    if (typeof value !== 'string' || !value.trim()) throw new Error(`Missing Firebase configuration: ${key}`)
    return value
  }
  const app = getApps().find(item => item.name === 'bebshax-web') ?? initializeApp({
    apiKey: required('VITE_FIREBASE_API_KEY'),
    authDomain: required('VITE_FIREBASE_AUTH_DOMAIN'),
    projectId: required('VITE_FIREBASE_PROJECT_ID'),
    appId: required('VITE_FIREBASE_APP_ID'),
  }, 'bebshax-web')
  const auth = getAuth(app)
  const identityAction = async (action: () => Promise<unknown>) => {
    if (isOffline()) throw AppError.client('OFFLINE')
    try { await action() }
    catch (error) {
      const code = error && typeof error === 'object' && 'code' in error ? error.code : null
      // The reason travels with the error so the sign-in page can say what to fix.
      const reason = typeof code === 'string' ? [{ field: 'auth', issue: code }] : []
      throw AppError.client(isOffline() ? 'OFFLINE' : code === 'auth/network-request-failed' ? 'NETWORK' : 'AUTH_FAILED', null, reason)
    }
  }
  return {
    getToken: createTokenProvider(() => auth.currentUser),
    observe(listener: (uid: string | null) => void) {
      return onIdTokenChanged(auth, user => listener(user?.uid ?? null))
    },
    signIn: () => identityAction(() => signInWithPopup(auth, new GoogleAuthProvider())),
    signUpWithEmail: (email: string, password: string) =>
      identityAction(() => createUserWithEmailAndPassword(auth, email.trim(), password)),
    // Email/password test accounts for judges (created by the project owner in Firebase Authentication).
    signInWithEmail: (email: string, password: string) =>
      identityAction(() => signInWithEmailAndPassword(auth, email.trim(), password)),
    resetPassword: (email: string) => identityAction(() => sendPasswordResetEmail(auth, email.trim())),
    // Firebase can clear the local session while the browser is offline.
    signOut: async () => {
      try { await signOut(auth) }
      catch { throw AppError.client('AUTH_FAILED') }
    },
  }
}
