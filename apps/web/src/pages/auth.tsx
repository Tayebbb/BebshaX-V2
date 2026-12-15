import { useEffect, useState, type FormEvent, type ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router-dom'
import { asAppError } from '../api/errors'
import { Button } from '../components/ui'
import { MarketingShell } from '../components/shell'
import { useI18n } from '../hooks'
import type { MessageKey } from '../i18n'
import { useSession } from '../session/context'
import { nextPath } from '../session/next-path'

const MIN_PASSWORD = 6
const field = 'mt-1 min-h-11 w-full rounded-6 border border-border bg-surface px-3 text-16 text-ink'
const textLink = 'font-semibold text-ink underline underline-offset-4'

const reasons: Record<string, MessageKey> = {
  'auth/invalid-credential': 'auth.error.credentials',
  'auth/invalid-login-credentials': 'auth.error.credentials',
  'auth/wrong-password': 'auth.error.credentials',
  'auth/user-not-found': 'auth.error.credentials',
  'auth/email-already-in-use': 'auth.error.exists',
  'auth/weak-password': 'auth.error.weak',
  'auth/password-does-not-meet-requirements': 'auth.error.weak',
  'auth/invalid-email': 'auth.error.email',
  'auth/too-many-requests': 'auth.error.tooMany',
  'auth/popup-blocked': 'auth.error.popup',
  'auth/user-disabled': 'auth.error.disabled',
}
const dismissed = new Set(['auth/popup-closed-by-user', 'auth/cancelled-popup-request'])

/** The message for a failed attempt, or nothing when the person closed the Google window themselves. */
function messageFor(error: unknown): MessageKey | undefined {
  const failure = asAppError(error)
  const reason = failure.details.find(item => item.field === 'auth')?.issue ?? ''
  if (dismissed.has(reason)) return undefined
  if (failure.code === 'OFFLINE' || failure.code === 'NETWORK') return `error.${failure.code}`
  return reasons[reason] ?? 'error.AUTH_FAILED'
}

function AuthPage({ creating }: { creating: boolean }) {
  const { t } = useI18n()
  const session = useSession()
  const { search } = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [problem, setProblem] = useState<MessageKey>()
  const [notice, setNotice] = useState<MessageKey>()

  useEffect(() => {
    document.title = `${t(creating ? 'auth.signUpTitle' : 'auth.signInTitle')} — BebshaX`
    return () => { document.title = t('app.documentTitle') }
  }, [creating, t])

  // The workspace screens explain a session that could not be loaded, so an error goes there too.
  if (session.status === 'ready' || session.status === 'error') return <Navigate to={nextPath(search)} replace />

  async function attempt(action: () => Promise<void>, done?: MessageKey) {
    setPending(true)
    setProblem(undefined)
    setNotice(undefined)
    try { await action(); setNotice(done) }
    catch (error) { setProblem(messageFor(error)) }
    finally { setPending(false) }
  }
  const withEmail = creating ? session.signUpWithEmail : session.signInWithEmail
  function submit(event: FormEvent) {
    event.preventDefault()
    if (withEmail) void attempt(() => withEmail(email, password))
  }
  function reset() {
    if (!email.trim()) { setNotice(undefined); setProblem('auth.resetNeedsEmail'); return }
    if (session.resetPassword) void attempt(() => session.resetPassword!(email), 'auth.resetSent')
  }

  let content: ReactNode
  if (session.status === 'loading') content = <p role="status" className="mt-6 text-14 text-ink-2">{t('auth.loading')}</p>
  else content = <>
    <Button variant="secondary" className="mt-6 w-full" disabled={pending} onClick={() => void attempt(session.signIn)}>
      {t('auth.google')}
    </Button>
    {withEmail && <>
      <div className="my-5 flex items-center gap-3 text-12 text-ink-2">
        <span className="h-px flex-1 bg-border" /><span>{t('auth.or')}</span><span className="h-px flex-1 bg-border" />
      </div>
      <form onSubmit={submit} className="space-y-4">
        <label className="block text-14 font-semibold">{t('auth.email')}
          <input type="email" name="email" required autoComplete="email" value={email} onChange={event => setEmail(event.target.value)} className={field} />
        </label>
        <label className="block text-14 font-semibold">{t('auth.password')}
          <input type="password" name="password" required minLength={creating ? MIN_PASSWORD : undefined}
            autoComplete={creating ? 'new-password' : 'current-password'} placeholder={creating ? t('auth.passwordHint') : undefined}
            value={password} onChange={event => setPassword(event.target.value)} className={field} />
        </label>
        {!creating && session.resetPassword && <button type="button" className={`min-h-11 text-14 ${textLink}`} disabled={pending} onClick={reset}>
          {t('auth.forgot')}
        </button>}
        <Button type="submit" variant="primary" className="w-full" disabled={pending}>
          {t(creating ? 'action.signUpEmail' : 'auth.submitSignIn')}
        </Button>
      </form>
    </>}
    {problem && <p role="alert" className="mt-4 text-14 text-alarm">{t(problem)}</p>}
    {notice && <p role="status" className="mt-4 text-14 text-ink">{t(notice)}</p>}
  </>

  return <MarketingShell>
    <section className="mx-auto w-full max-w-md px-4 py-12 md:py-20">
      <div className="rounded-[14px] border border-border bg-surface p-6 sm:p-8">
        <h1 className="text-28 font-semibold text-ink">{t(creating ? 'auth.signUpTitle' : 'auth.signInTitle')}</h1>
        <p className="mt-2 text-14 text-ink-2">{t(creating ? 'auth.signUpHelp' : 'auth.signInHelp')}</p>
        {content}
      </div>
      <p className="mt-5 text-center text-14 text-ink-2">
        {t(creating ? 'auth.haveAccount' : 'auth.noAccount')}{' '}
        <Link className={textLink} to={{ pathname: creating ? '/signin' : '/signup', search }}>{t(creating ? 'nav.signIn' : 'nav.signUp')}</Link>
      </p>
    </section>
  </MarketingShell>
}

export const SignInPage = () => <AuthPage key="signin" creating={false} />
export const SignUpPage = () => <AuthPage key="signup" creating />
