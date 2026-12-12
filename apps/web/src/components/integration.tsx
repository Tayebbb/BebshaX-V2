import { useState, useSyncExternalStore, type ReactNode } from 'react'
import { useI18n, useRole } from '../hooks'
import { useSession } from '../session/context'
import { asAppError } from '../api/errors'
import { diagnostics } from '../api/diagnostics'
import { Button, Chip, RoleSwitcher } from './ui'
import { useOnline } from '../session/network'

export function RequestFailure({ error, retry, retryLabel }: { error: unknown; retry?: () => void; retryLabel?: 'action.retry' | 'action.reconnect' }) {
  const { t } = useI18n()
  const normalized = asAppError(error)
  return <div role="alert" className="space-y-2 rounded-6 border border-alarm/30 bg-surface px-4 py-3">
    <p className="text-14 font-semibold text-alarm">{t(`error.${normalized.code}`)}</p>
    {normalized.requestId && <p className="break-all text-12 text-ink-2">{t('error.requestId')} <bdi className="font-mono">{normalized.requestId}</bdi></p>}
    {retry && <Button variant="secondary" onClick={retry}>{t(retryLabel ?? 'action.retry')}</Button>}
  </div>
}

export function AccountControl({ leaveSignInToGuard = false }: { leaveSignInToGuard?: boolean }) {
  const { t } = useI18n()
  const { role } = useRole()
  const session = useSession()
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<unknown>()
  if (session.mode === 'mock') return <RoleSwitcher />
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

export function RequireSession({ children }: { children: ReactNode }) {
  const { t } = useI18n()
  const session = useSession()
  if (session.status === 'ready' && session.workspace) return children
  return <section className="space-y-3 rounded-6 border border-border bg-surface p-5">
    {session.status === 'loading' && <p role="status">{t('auth.loading')}</p>}
    {session.status === 'signed-out' && <p>{t('auth.required')}</p>}
    {session.status === 'ready' && <p>{t('auth.none')}</p>}
    {session.error && <RequestFailure error={session.error} retry={session.retry} />}
    {(session.status === 'signed-out' || session.error?.code === 'UNAUTHENTICATED') && <AccountControl />}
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
      {mode === 'mock' && <Chip tone="synthetic">{t('prototype.label')}</Chip>}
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
