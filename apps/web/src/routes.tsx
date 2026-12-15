import type { ReactNode } from 'react'
import { Suspense, lazy } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { AppShell } from './components/shell'
import { ApiInspector, IntegrationStatus, RequestFailure, RequireSession } from './components/integration'
import { apiError } from './api/errors'
import { useSession } from './session/context'
import { signInPath } from './session/next-path'

/**
 * The pieces of the route tree that more than one screen needs.
 *
 * They live here rather than in the router's own module because a module that
 * exports a function and a component at the same time stops the developer
 * server from reloading it in place, and a change to the shell should be seen
 * as soon as it is saved.
 */

/**
 * The skeleton is loaded on demand, because it is the fallback for a route
 * that is still being fetched.
 */
const RouteSkeleton = lazy(() =>
  import('./pages/route-skeleton').then(m => ({ default: m.RouteSkeleton })),
)

/**
 * The marketing pages are loaded on demand as well.
 *
 * The app screens do not need the landing page's photographs, its typeface
 * or its long-form copy, and the bundle that carries the whole application
 * was larger for them. The document that serves each marketing route names
 * this module in its preload list, so it travels in parallel with the entry
 * chunk rather than after it.
 */
export const LandingPage = lazy(() =>
  import('./pages-marketing').then(m => ({ default: m.LandingPage })),
)
export const AboutPage = lazy(() =>
  import('./pages-marketing').then(m => ({ default: m.AboutPage })),
)

export const SignInPage = lazy(() => import('./pages/auth').then(m => ({ default: m.SignInPage })))
export const SignUpPage = lazy(() => import('./pages/auth').then(m => ({ default: m.SignUpPage })))

/**
 * A marketing page, shown while its module is on the wire.
 *
 * The fallback is the page's own background, so the page does not flash a
 * different colour while the module arrives.
 */
export function MarketingRoute({ children }: { children: ReactNode }) {
  return <Suspense fallback={<div className="min-h-svh bg-bg" />}>{children}</Suspense>
}

/**
 * The skeleton itself is loaded on demand, so it needs a boundary of its own
 * while that chunk is on the wire.
 */
export function RouteSkeletonFallback() {
  return <Suspense fallback={<div className="min-h-svh bg-bg" />}><RouteSkeleton /></Suspense>
}

export function Protected({ children }: { children: ReactNode }) {
  const session = useSession()
  const { pathname, search, hash } = useLocation()
  // Sign-in has its own page, and it returns the reader to the address they asked for.
  if (session.status === 'signed-out') return <Navigate to={signInPath(pathname + search + hash)} replace />
  return <AppShell><RequireSession loading={<RouteSkeletonFallback />}>{children}</RequireSession></AppShell>
}

export function ProtectedStudy({ children }: { children: ReactNode }) {
  return <div className="study-root"><Protected>{children}</Protected></div>
}

export function NotFound() {
  return <AppShell><RequestFailure error={apiError('NOT_FOUND', 'Page unavailable.')} /></AppShell>
}

/**
 * The frame every route is drawn in.
 *
 * The integration status sits above the outlet, so a reader sees that the
 * application is talking to the API, and the inspector is only mounted when
 * the developer asks for it.
 */
export function RouteFrame() {
  const inspect = import.meta.env.DEV && new URLSearchParams(location.search).get('apiInspector') === '1'
  return <><IntegrationStatus /><Outlet />{inspect && <ApiInspector />}</>
}
