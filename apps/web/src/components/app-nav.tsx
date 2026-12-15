import { Compass, Home, ListChecks, Plus } from 'lucide-react'
import type { MouseEvent, ReactNode } from 'react'
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom'
import { useI18n } from '../hooks'
import { useSession } from '../session/context'
import { Button } from './ui'

// The seeded prototype decision, shared with the marketing pages so both
// surfaces open the same brief.
const SAMPLE_BRIEF_PATH = '/runs/run_DemoEN/brief'

// That brief is mock data. The live service has no such Run, so live visitors
// open their own decisions, where a new account's sample Studies are listed.
const LIVE_SAMPLE_PATH = '/decisions'

/**
 * SIMPLICITY RULE 2: the app navigation is exactly three destinations — Today,
 * Decisions and How it works — plus a "New decision" action. The mobile bar
 * repeats the same three with a raised centre "New" button, so no destination
 * exists on one surface and not the other.
 */

const destinations = [
  { key: 'today', to: '/studies', icon: Home, labelKey: 'app.today' },
  { key: 'decisions', to: '/decisions', icon: ListChecks, labelKey: 'app.decisions' },
  { key: 'method', to: '/about', icon: Compass, labelKey: 'app.howItWorks' },
] as const

function useIsActive() {
  const { pathname } = useLocation()
  return (to: string) => {
    if (to === '/studies') return pathname === '/studies' || pathname.startsWith('/studies/')
    if (to === '/decisions') return pathname.startsWith('/decisions')
    return pathname.startsWith('/about')
  }
}

export function AppNavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const { t } = useI18n()
  return <>
    {destinations.map(item => (
      <NavLink
        key={item.key}
        to={item.to}
        onClick={onNavigate}
        className={({ isActive }) =>
          `app-nav-link ledger min-h-11 rounded-6 px-3 py-3 text-14 ${isActive ? 'is-active bg-surface-2 font-semibold text-ink' : 'text-ink-2 hover:bg-surface-2 hover:text-ink'}`}
      >
        {t(item.labelKey)}
      </NavLink>
    ))}
  </>
}

export function AppNavNewDecision({ className }: { className?: string }) {
  const { t } = useI18n()
  return <Link to="/studies/new" className={`study-primary app-nav-new inline-flex min-h-11 items-center gap-2 rounded-full px-4 text-14 font-semibold ${className ?? ''}`}>
    <Plus size={16} strokeWidth={2} aria-hidden="true" />
    {t('action.newStudy')}
  </Link>
}

/**
 * The mobile bottom tab bar. It carries the same three destinations as the
 * desktop rail, plus a raised centre "New decision" button. Safe-area padding
 * keeps it clear of the iOS home indicator.
 */
export function AppTabBar() {
  const { t } = useI18n()
  const isActive = useIsActive()
  const [today, decisions, method] = destinations
  return <nav className="app-tab-bar" aria-label={t('app.primaryNav')}>
    <div className="app-tab-bar-inner">
      <TabLink item={today} active={isActive(today.to)} label={t(today.labelKey)} />
      <TabLink item={decisions} active={isActive(decisions.to)} label={t(decisions.labelKey)} />
      <span className="app-tab-bar-new">
        <AppNavNewDecision className="app-tab-bar-new-button" />
        <span className="sr-only">{t('action.newStudy')}</span>
      </span>
      <TabLink item={method} active={isActive(method.to)} label={t(method.labelKey)} />
      <span className="app-tab-bar-spacer" aria-hidden="true" />
    </div>
  </nav>
}

function TabLink({
  item,
  active,
  label,
}: {
  item: { key: string; to: string; icon: typeof Home }
  active: boolean
  label: string
}) {
  const Icon = item.icon
  return <Link to={item.to} className={`app-tab ${active ? 'is-active' : ''}`} aria-current={active ? 'page' : undefined}>
    <Icon size={20} strokeWidth={1.75} aria-hidden="true" />
    <span className="app-tab-label">{label}</span>
  </Link>
}

/**
 * The "Try a sample decision" action. It opens the seeded prototype decision
 * directly on its brief, so the sample is one click from the landing page and
 * two clicks from anywhere else in the app.
 *
 * A visitor who is not signed in is signed in first. The sample lives in the
 * read-only Demo workspace, so signing in never grants the visitor a way to
 * change anything — it only makes the published brief readable.
 */
export function SampleDecisionLink({ children, className }: { children?: ReactNode; className?: string }) {
  const { t } = useI18n()
  return <SampleBriefLink className={className}>{children ?? t('nav.trySample')}</SampleBriefLink>
}

/**
 * SampleBriefLink is the marketing-page form of the sample action. It keeps
 * the link's own styling and only adds the sign-in step a visitor needs.
 */
export function SampleBriefLink({ children, className, onClick }: {
  children: ReactNode
  className?: string
  onClick?: () => void
}) {
  const session = useSession()
  const navigate = useNavigate()
  const path = session.mode === 'mock' ? SAMPLE_BRIEF_PATH : LIVE_SAMPLE_PATH
  const open = async (event: MouseEvent<HTMLAnchorElement>) => {
    onClick?.()
    // Live visitors follow the link, and the workspace sends them to the sign-in page first.
    if (session.mode === 'mock' && session.status === 'signed-out') {
      // The link cannot navigate before the session exists, so the sign-in
      // happens first and the navigation follows it.
      event.preventDefault()
      await session.signIn()
      navigate(path)
    }
  }
  return <Link to={path} className={className} onClick={open}>{children}</Link>
}

export function AppNewDecisionButton({ onClick }: { onClick?: () => void }) {
  const { t } = useI18n()
  return <Button variant="primary" className="gap-2" onClick={onClick}>
    <Plus size={16} strokeWidth={2} aria-hidden="true" />
    {t('action.newStudy')}
  </Button>
}
