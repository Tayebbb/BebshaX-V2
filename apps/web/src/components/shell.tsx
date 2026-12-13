import { Menu, X } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { Link, NavLink, useLocation, useParams } from 'react-router-dom'
import { useI18n } from '../hooks'
import { Button, LanguageToggle, ThemeToggle } from './ui'
import { AccountControl } from './integration'

function Brand({ compact = false }: { compact?: boolean }) {
  const { t } = useI18n()
  return (
    <Link to="/" className="flex min-h-11 items-center gap-2 min-[400px]:gap-3" aria-label={t('brand.name')}>
      <span aria-hidden="true" className="grid h-8 w-8 place-items-center rounded-lg border border-ink font-bn-ui text-18 font-bold text-ink">{t('brand.mark')}</span>
      <span className={compact ? 'hidden leading-none min-[360px]:block' : 'leading-none'}>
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

  return (
    <div className="min-h-svh bg-bg text-ink">
      <a className="sr-only z-50 rounded-6 bg-ink px-4 py-3 text-14 font-semibold text-bg focus:not-sr-only focus:fixed focus:left-4 focus:top-4" href="#marketing-content">
        {t('nav.skipToContent')}
      </a>
      <header className="border-b border-border bg-surface">
        <div className="mx-auto flex max-w-1200 items-center justify-between px-4 py-3 md:px-6">
          <Brand />
          <nav className="hidden items-center gap-1 lg:flex" aria-label={t('nav.product')}>
            <NavLink to="/" className="ledger min-h-11 rounded-6 px-3 py-3 text-14 text-ink hover:bg-surface-2">{t('nav.product')}</NavLink>
            <NavLink to="/about" className="ledger min-h-11 rounded-6 px-3 py-3 text-14 text-ink hover:bg-surface-2">{t('nav.method')}</NavLink>
            <Link to="/studies" className="ml-2 inline-flex min-h-11 items-center rounded-full border border-border px-4 text-14 font-semibold hover:border-ink">{t('action.openWorkspace')}</Link>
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
            <AccountControl />
          </div>
        </div>
        {open && (
          <nav id="marketing-menu" hidden={!open} className="border-t border-border px-4 py-2 lg:hidden" aria-label={t('nav.product')}>
            <NavLink to="/" onClick={() => setOpen(false)} className="block min-h-11 py-3 text-14">{t('nav.product')}</NavLink>
            <NavLink to="/about" onClick={() => setOpen(false)} className="block min-h-11 py-3 text-14">{t('nav.method')}</NavLink>
            <Link to="/studies" onClick={() => setOpen(false)} className="flex min-h-11 items-center text-14 font-semibold">{t('action.openWorkspace')}</Link>
            <AccountControl />
          </nav>
        )}
      </header>
      <main id="marketing-content" tabIndex={-1} key={pathname} className="marketing-page">{children}</main>
      <footer className="border-t border-border bg-surface">
        <div className="mx-auto flex max-w-1200 flex-col gap-3 px-4 py-6 text-12 text-ink-2 sm:flex-row sm:items-center sm:justify-between md:px-6">
          <p>{t('marketing.footer')}</p>
          <nav className="flex flex-wrap gap-x-5 gap-y-2" aria-label={t('marketing.footerNav')}>
            <Link className="underline underline-offset-4 decoration-border hover:decoration-ink" to="/about">{t('nav.method')}</Link>
            <Link className="underline underline-offset-4 decoration-border hover:decoration-ink" to="/studies">{t('action.openWorkspace')}</Link>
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
  const pageLabel = studyRoute ? t('app.studies') : t('app.runs')

  const navItems = [
    { label: t('app.studies'), to: '/studies', key: 'studies' },
    ...(runId ? [
      { label: t('app.runs'), to: `/runs/${runId}`, key: 'runs' },
      ...(studyRoute ? [{ label: t('app.evidence'), to: `/runs/${runId}/evidence`, key: 'evidence' }] : []),
    ] : []),
  ]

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
          </div>
        </div>
      </header>
      <div className="mx-auto flex max-w-1200">
        <aside id="workspace-navigation" className={`${open ? 'flex' : 'hidden'} fixed inset-x-0 bottom-0 top-16 z-30 border-r border-border bg-surface px-4 py-4 md:sticky md:top-16 md:flex md:h-[calc(100svh-4rem)] md:w-44 md:shrink-0 md:flex-col md:px-3 xl:w-52`}>
          <nav className="flex flex-1 flex-col gap-1" aria-label={t('app.studies')}>
            {navItems.map((item) => (
              <NavLink
                key={item.key}
                to={item.to}
                onClick={() => setOpen(false)}
                className={({ isActive }) =>
                  `min-h-11 rounded-6 px-3 py-3 text-14 ledger ${isActive ? 'border border-border bg-surface-2 font-semibold' : 'text-ink-2 hover:bg-surface-2'}`
                }
              >
                {item.label}
              </NavLink>
            ))}
          </nav>
        </aside>
        <main id="app-content" tabIndex={-1} className="min-w-0 flex-1 px-4 py-6 md:px-6 md:py-8 xl:px-8">
          <nav className="mb-6 flex items-center gap-2 text-12 text-ink-2" aria-label={t('breadcrumbs.workspace')}>
            <Link to="/studies" className="hover:text-ink">{t('breadcrumbs.workspace')}</Link>
            <span aria-hidden="true">/</span>
            <span className="text-ink">{pageLabel}</span>
          </nav>
          {children}
        </main>
      </div>
    </div>
  )
}
