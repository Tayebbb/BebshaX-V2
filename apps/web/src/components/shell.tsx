import { Menu, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation, useParams } from 'react-router-dom'
import { useI18n } from '../hooks'
import { useSession } from '../session/context'
import { Button, LanguageToggle, ThemeToggle } from './ui'
import { AccountControl } from './integration'
import { AppNavLinks, AppNavNewDecision, AppTabBar, SampleBriefLink } from './app-nav'

function Brand({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n()
  return (
    <Link to="/" className="flex min-h-11 items-center gap-2 min-[400px]:gap-3">
      <span aria-hidden="true" className="grid h-8 w-8 place-items-center rounded-lg border border-ink font-brand-mark text-18 font-bold text-ink">{t('brand.mark')}</span>
      <span className={compact ? 'sr-only leading-none min-[360px]:not-sr-only' : 'leading-none'}>
        <span className="block font-ui text-16 font-bold text-ink">{t('brand.name')}</span>
        <span className="hidden text-12 text-ink-2 sm:block">{t('brand.tagline')}</span>
      </span>
    </Link>
  )
}

export function MarketingShell({ children }: { children: ReactNode }) {
  const { t } = useI18n()
  const { pathname } = useLocation()
  const [open, setOpen] = useState(false)
  const { status } = useSession()
  const visitor = status === 'signed-out'

  // SIMPLICITY RULE 1: at most four anchors, plus the language toggle, Log in
  // and one pill CTA.
  const anchors = [
    { label: t('nav.howItWorks'), to: '/#landing-method' },
    { label: t('nav.trust'), to: '/#landing-trust-title' },
    { label: t('nav.useCases'), to: '/#landing-use-cases-title' },
    { label: t('nav.faq'), to: '/#landing-faq-title' },
  ]

  return (
    <div className="min-h-svh bg-bg text-ink">
      <a className="sr-only z-50 rounded-6 bg-ink px-4 py-3 text-14 font-semibold text-bg focus:not-sr-only focus:fixed focus:left-4 focus:top-4" href="#marketing-content">
        {t('nav.skipToContent')}
      </a>
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-1200 items-center justify-between px-4 py-3 md:px-6">
          <Brand />
          <nav className="hidden items-center gap-1 lg:flex" aria-label={t('nav.product')}>
            {anchors.map(anchor => (
              <Link key={anchor.to} to={anchor.to} className="ledger min-h-11 rounded-6 px-3 py-3 text-14 text-ink hover:bg-surface-2">
                {anchor.label}
              </Link>
            ))}
          </nav>
          <div className="flex items-center gap-1 lg:hidden">
            <ThemeToggle />
            <LanguageToggle />
            <Button variant="ghost" className="w-11 px-0" aria-label={t(open ? 'nav.closeMenu' : 'nav.menu')} aria-expanded={open} aria-controls="marketing-menu" onClick={() => setOpen(!open)}>
              {open ? <X size={20} strokeWidth={1.5} /> : <Menu size={20} strokeWidth={1.5} />}
            </Button>
          </div>
          <div className="hidden items-center gap-1 lg:flex">
            <ThemeToggle />
            <LanguageToggle />
            {visitor
              ? <>
                <Link to="/signin" className="ledger min-h-11 rounded-6 px-3 py-3 text-14 font-semibold text-ink hover:bg-surface-2">{t('nav.signIn')}</Link>
                <Link to="/signup" className="ledger min-h-11 rounded-6 px-3 py-3 text-14 font-semibold text-ink hover:bg-surface-2">{t('nav.signUp')}</Link>
              </>
              : <AccountControl />}
            <SampleBriefLink className="study-primary inline-flex min-h-11 items-center rounded-full px-4 text-14 font-semibold">
              {t('nav.trySample')}
            </SampleBriefLink>
          </div>
        </div>
        {open && (
          <nav id="marketing-menu" hidden={!open} className="border-t border-border px-4 py-2 lg:hidden" aria-label={t('nav.product')}>
            {anchors.map(anchor => (
              <Link key={anchor.to} to={anchor.to} onClick={() => setOpen(false)} className="block min-h-11 py-3 text-14">{anchor.label}</Link>
            ))}
            <Link to="/about" onClick={() => setOpen(false)} className="block min-h-11 py-3 text-14">{t('nav.method')}</Link>
            <div className="flex flex-wrap items-center gap-3 py-2">
              {visitor
                ? <>
                  <Link to="/signin" onClick={() => setOpen(false)} className="inline-flex min-h-11 items-center text-14 font-semibold">{t('nav.signIn')}</Link>
                  <Link to="/signup" onClick={() => setOpen(false)} className="inline-flex min-h-11 items-center text-14 font-semibold">{t('nav.signUp')}</Link>
                </>
                : <AccountControl />}
              <SampleBriefLink className="study-primary inline-flex min-h-11 items-center rounded-full px-4 text-14 font-semibold" onClick={() => setOpen(false)}>
                {t('nav.trySample')}
              </SampleBriefLink>
            </div>
          </nav>
        )}
      </header>
      <main id="marketing-content" tabIndex={-1} key={pathname} className="marketing-page">{children}</main>
      <footer className="border-t border-border bg-surface">
        <div className="mx-auto flex max-w-1200 flex-col gap-3 px-4 py-6 text-12 text-ink-2 sm:flex-row sm:items-center sm:justify-between md:px-6">
          <p>{t('marketing.footer')}</p>
          <nav className="flex flex-wrap gap-x-5 gap-y-2" aria-label={t('marketing.footerNav')}>
            <Link className="underline underline-offset-4 decoration-border hover:decoration-ink" to="/about">{t('nav.method')}</Link>
            <SampleBriefLink className="underline underline-offset-4 decoration-border hover:decoration-ink">{t('nav.trySample')}</SampleBriefLink>
          </nav>
        </div>
      </footer>
    </div>
  )
}

export function AppShell({ children }: { children: ReactNode }) {
  const { t } = useI18n()
  const location = useLocation()
  const { runId } = useParams()
  const [open, setOpen] = useState(false)
  const studyRoute = location.pathname.startsWith('/studies')
  const decisionsRoute = location.pathname.startsWith('/decisions')
  const pageLabel = decisionsRoute ? t('app.decisions') : studyRoute ? t('app.today') : t('app.runs')

  return (
    <div className="min-h-svh bg-bg text-ink">
      <a className="sr-only z-50 rounded-lg bg-surface px-4 py-3 text-14 font-semibold text-ink focus:not-sr-only focus:fixed focus:left-4 focus:top-4" href="#app-content">
        {t('nav.skipToContent')}
      </a>
      <header className="sticky top-0 z-40 border-b border-border bg-surface">
        <div className="flex h-16 items-center justify-between px-2 min-[400px]:px-4 md:px-6">
          <div className="flex items-center gap-1 min-[400px]:gap-3">
            <Button variant="ghost" className="w-11 px-0 md:hidden" aria-label={t(open ? 'nav.closeMenu' : 'nav.menu')}
              aria-expanded={open} aria-controls="workspace-navigation" onClick={() => setOpen(!open)}>
              {open ? <X size={20} strokeWidth={1.5} /> : <Menu size={20} strokeWidth={1.5} />}
            </Button>
            <Brand compact />
          </div>
          <div className="flex items-center min-[400px]:gap-1">
            <ThemeToggle />
            <LanguageToggle />
            <AccountControl leaveSignInToGuard />
            <span className="hidden md:inline-flex"><AppNavNewDecision /></span>
          </div>
        </div>
      </header>
      <div className="mx-auto flex min-h-[calc(100svh-4rem)] max-w-1200 flex-col md:flex-row">
        <aside id="workspace-navigation" className={`${open ? 'flex' : 'hidden'} border-b border-border bg-surface px-4 py-2 md:sticky md:top-16 md:flex md:h-[calc(100svh-4rem)] md:w-44 md:shrink-0 md:flex-col md:border-b-0 md:border-r md:px-3 md:py-4 xl:w-52`}>
          <nav className="flex flex-1 flex-col gap-1" aria-label={t('app.primaryNav')}>
            <AppNavLinks onNavigate={() => setOpen(false)} />
            {runId && (
              <div className="mt-3 border-t border-border pt-3">
                <p className="px-3 pb-1 text-12 font-semibold text-ink-2">{t('app.analysis')}</p>
                <NavLink to={`/runs/${runId}`} end onClick={() => setOpen(false)}
                  className={({ isActive }) => `block min-h-11 rounded-6 px-3 py-3 text-14 ledger ${isActive ? 'bg-surface-2 font-semibold' : 'text-ink-2 hover:bg-surface-2'}`}>
                  {t('app.runs')}
                </NavLink>
                {studyRoute && (
                  <NavLink to={`/runs/${runId}/evidence`} onClick={() => setOpen(false)}
                    className={({ isActive }) => `block min-h-11 rounded-6 px-3 py-3 text-14 ledger ${isActive ? 'bg-surface-2 font-semibold' : 'text-ink-2 hover:bg-surface-2'}`}>
                    {t('app.evidence')}
                  </NavLink>
                )}
              </div>
            )}
          </nav>
          <div className="mt-3 hidden md:block">
            <AppNavNewDecision className="w-full justify-center" />
          </div>
        </aside>
        {/* app-main is a flex column so a short decision screen still pushes its
            NextStepBar down to the bottom of the viewport. The bar stays sticky
            on tall screens, so the one next action is always reachable. */}
        <main id="app-content" tabIndex={-1} className="app-main flex min-w-0 flex-1 flex-col px-4 py-6 pb-24 md:px-6 md:py-8 md:pb-8 xl:px-8">
          <nav className="mb-6 flex items-center gap-2 text-12 text-ink-2" aria-label={t('breadcrumbs.workspace')}>
            <Link to="/studies" className="hover:text-ink">{t('breadcrumbs.workspace')}</Link>
            <span aria-hidden="true">/</span>
            <span className="text-ink">{pageLabel}</span>
          </nav>
          <div className="app-main-body flex flex-1 flex-col">
            {children}
          </div>
        </main>
      </div>
      <AppTabBar />
    </div>
  )
}
