import { useState, useSyncExternalStore, type FormEvent, type ReactNode } from 'react'
import { useI18n, useRole } from '../hooks'
import { useSession } from '../session/context'
import { diagnostics } from '../api/diagnostics'
import { ErrorState } from './core/feedback'
import { PrototypeDataLabel } from './core/prototype-label'
import { Button, Chip } from './ui'
import { useOnline } from '../session/network'
import { RoleSwitcher } from './role-switcher'

export function RequestFailure({ error, retry, retryLabel }: { error: unknown; retry?: () => void; retryLabel?: 'action.retry' | 'action.reconnect' }) {
  return <ErrorState error={error} retry={retry} retryLabel={retryLabel} />
}

export function AccountControl({ leaveSignInToGuard = false }: { leaveSignInToGuard?: boolean }) {
  const { t } = useI18n()
  const { role } = useRole()
  const session = useSession()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>()
  if (session.mode === 'mock') {
    return <RoleSwitcher />
  }
  if (session.status === 'loading') return <span role="status" className="text-12 text-ink-2">{t('auth.loading')}</span>
  const signedOut = session.status === 'signed-out'
  const reauth = session.error?.code === 'UNAUTHENTICATED'
  const signIn = signedOut || reauth
  if (leaveSignInToGuard && signIn) return null
  async function submit() {
    setPending(true)
    setError(undefined)
    try { await (signIn ? session.signIn() : session.signOut()) }
    catch (reason) { setError(reason) }
    finally { setPending(false) }
  }
  return <div className="relative flex items-center gap-2">
    {session.status === 'ready' && <span className="hidden text-12 text-ink-2 lg:inline">{t(`role.${role}`)}</span>}
    <Button variant="secondary" onClick={() => void submit()} disabled={pending}>
      {t(signIn ? 'action.signInGoogle' : 'action.signOut')}
    </Button>
    {error != null && <div className="absolute right-0 top-full z-50 mt-2 w-64"><RequestFailure error={error} /></div>}
  </div>
}

function EmailSignIn({ signIn, signUp }: { signIn: (email: string, password: string) => Promise<void>; signUp?: (email: string, password: string) => Promise<void> }) {
  const [creating, setCreating] = useState(false)
  const { t } = useI18n()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>()
  async function submit(event: FormEvent) {
    event.preventDefault()
    setPending(true)
    setError(undefined)
    try { await (creating && signUp ? signUp : signIn)(email, password) }
    catch (reason) { setError(reason) }
    finally { setPending(false) }
  }
  const field = 'min-h-11 w-full rounded-6 border border-border bg-surface px-3 text-14'
  return <form onSubmit={event => void submit(event)} className="max-w-sm space-y-2">
    <p className="text-12 text-ink-2">{t('auth.or')}</p>
    <label className="block text-12">{t('auth.email')}
      <input type="email" required autoComplete="username" value={email} onChange={e => setEmail(e.target.value)} className={field} />
    </label>
    <label className="block text-12">{t('auth.password')}
      <input type="password" required minLength={creating ? 6 : undefined} autoComplete={creating ? 'new-password' : 'current-password'} placeholder={creating ? t('auth.passwordHint') : undefined} value={password} onChange={e => setPassword(e.target.value)} className={field} />
    </label>
    <Button type="submit" variant="secondary" disabled={pending}>{t(creating ? 'action.signUpEmail' : 'action.signInEmail')}</Button>
    {signUp && <button type="button" className="block text-12 font-semibold underline" onClick={() => { setCreating(!creating); setError(undefined) }}>{t(creating ? 'auth.toSignIn' : 'auth.toSignUp')}</button>}
    {error != null && <RequestFailure error={error} />}
  </form>
}

export function RequireSession({ children, loading }: { children: ReactNode; loading?: ReactNode }) {
  const { t } = useI18n()
  const session = useSession()
  if (session.status === 'ready' && session.workspace) return children
  if (session.status === 'loading' && loading) return loading
  return <section className="space-y-3 rounded-6 border border-border bg-surface p-5">
    {session.status === 'loading' && <p role="status">{t('auth.loading')}</p>}
    {session.status === 'signed-out' && <p>{t('auth.required')}</p>}
    {session.status === 'ready' && <p>{t('auth.none')}</p>}
    {session.error && <RequestFailure error={session.error} retry={session.retry} />}
    {(session.status === 'signed-out' || session.error?.code === 'UNAUTHENTICATED') && <AccountControl />}
    {(session.status === 'signed-out' || session.error?.code === 'UNAUTHENTICATED') && session.signInWithEmail && <EmailSignIn signIn={session.signInWithEmail} signUp={session.signUpWithEmail} />}
  </section>
}

export function RequireWorkspaceWrite({ workspaceId, children, fallback }: {
  workspaceId?: NonNullable<ReturnType<typeof useSession>['workspace']>['id']
  children: ReactNode
  fallback?: ReactNode
}) {
  const { t } = useI18n()
  const session = useSession()
  return session.canWrite(workspaceId) ? children : (fallback ?? <Chip tone="alarm">{t('auth.readOnly')}</Chip>)
}

export function IntegrationStatus() {
  const { mode } = useSession()
  const { t } = useI18n()
  const online = useOnline()
  if (mode === 'live' && online) return null
  return <aside className="border-b border-border bg-surface-2 px-4 py-2 text-12 text-ink">
    <div className="mx-auto flex max-w-1200 flex-wrap items-center gap-2">
      {mode === 'mock' && <PrototypeDataLabel />}
      {!online && mode === 'live' && <p role="status">{t('auth.offline')}</p>}
    </div>
  </aside>
}

export function ApiInspector() {
  const { t, language } = useI18n()
  const { mode } = useSession()
  const rows = useSyncExternalStore(diagnostics.subscribe, diagnostics.snapshot)
  const number = new Intl.NumberFormat(language)
  return <details open className="fixed bottom-3 right-3 z-50 max-h-[60svh] w-80 max-w-[calc(100vw-1.5rem)] overflow-auto rounded-6 border border-border bg-surface text-ink">
    <summary className="min-h-11 cursor-pointer px-4 py-3 text-14 font-semibold">{t('inspector.title')}</summary>
    <div className="border-t border-border p-3 text-12">
      <p>{t('inspector.mode')} · {t(`inspector.${mode}`)}</p>
      {!rows.length && <p className="mt-2 text-ink-2">{t('inspector.empty')}</p>}
      <ul className="mt-2 divide-y divide-border">
        {rows.map(row => <li key={row.id} className="space-y-1 py-2">
          <p className="font-mono">{row.operation}</p>
          <p>{t(`inspector.${row.state}`)} {row.status && number.format(row.status)} {row.elapsed != null && `· ${number.format(row.elapsed)} ms`}</p>
          {row.code && <p className="font-mono text-alarm">{row.code}</p>}
          {row.requestId && <p className="break-all">{t('error.requestId')} <bdi className="font-mono">{row.requestId}</bdi></p>}
          {row.issues?.map((issue, index) => <p key={index} className="break-all font-mono">{issue.field} · {issue.issue}</p>)}
        </li>)}
      </ul>
    </div>
  </details>
}
