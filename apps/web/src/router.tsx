import type { ReactNode } from 'react'
import { createBrowserRouter, createRoutesFromElements, Route } from 'react-router-dom'
import { IntegrationStatus } from './components/integration'
import { AppShell } from './components/shell'
import {
  AboutPage, LandingPage, MarketingRoute, NotFound, Protected, ProtectedStudy,
  RouteFrame, RouteSkeletonFallback, SignInPage, SignUpPage,
} from './routes'

/**
 * The router is built here, and the route the address names is resolved
 * before it is built.
 *
 * The router's lazy routes are promises, and the router resolves them when it
 * is initialized. A route that still has its lazy function set when the
 * router renders is drawn as the router's fallback: the shell, with a
 * skeleton where the route's content goes. The route's own content then
 * arrives in a second commit, once the promise has settled, and the router
 * publishes that state inside a transition, which the browser renders at the
 * lowest priority.
 *
 * The result on a throttled processor was a first paint of the shell and a
 * second commit two hundred milliseconds later that carried the screen's
 * largest contentful paint.
 *
 * So the route's module is asked for before the router is built, and the
 * route is given its component directly. The router has nothing to resolve,
 * and the first commit of the application carries the route's own content.
 */

type RouteComponent = () => ReactNode

/** The route's own module, and the path it is mounted at. */
type ResolvedRoute = { path: string; component: RouteComponent }

async function resolveRoute(pathname: string): Promise<ResolvedRoute[]> {
  if (pathname.startsWith('/runs/')) {
    const { RunRoute } = await import('./pages/run-layout')
    const layout = () => <div className="run-root"><Protected><RunRoute /></Protected></div>
    if (pathname.endsWith('/brief')) {
      const { RunBrief } = await import('./pages/run-brief')
      return [{ path: '/runs/:runId', component: layout }, { path: 'brief', component: () => <RunBrief /> }]
    }
    if (pathname.endsWith('/evidence')) {
      const { RunEvidence } = await import('./pages/run-evidence')
      return [{ path: '/runs/:runId', component: layout }, { path: 'evidence', component: () => <RunEvidence /> }]
    }
    if (pathname.includes('/personas/')) {
      const { RunPersona } = await import('./pages/run-persona')
      return [{ path: '/runs/:runId', component: layout }, { path: 'personas/:personaId', component: () => <RunPersona /> }]
    }
    const { RunOverview } = await import('./pages/run-overview')
    return [{ path: '/runs/:runId', component: layout }, { path: '', component: () => <RunOverview /> }]
  }
  if (pathname === '/studies') {
    const { StudiesPage } = await import('./pages/studies')
    return [{ path: '/studies', component: () => <ProtectedStudy><StudiesPage /></ProtectedStudy> }]
  }
  if (pathname === '/decisions') {
    const { DecisionsPage } = await import('./pages/decisions')
    return [{ path: '/decisions', component: () => <ProtectedStudy><DecisionsPage /></ProtectedStudy> }]
  }
  return []
}

/**
 * The run routes, for an address that is reached by navigating rather than by
 * loading a document.
 *
 * The routes are resolved for the address the application started on, so the
 * first paint carries the screen's own content. A reader who reaches a run
 * from the landing page arrives by navigation, and the address names a route
 * that the first resolution did not cover. Without these, that address falls
 * through to the catch-all and the reader is told the page does not exist.
 *
 * A route that was resolved for the address the application started on keeps
 * its component, so the first paint carries the screen. A route that was not
 * resolved is loaded on demand, so it travels in its own chunk rather than in
 * the entry.
 */
function preparedRoute(component: RouteComponent | undefined, load: () => Promise<{ Component: RouteComponent }>) {
  return component ? { Component: component } : { lazy: load }
}

const loadStudies = async () => {
  const { StudiesPage } = await import('./pages/studies')
  return { Component: () => <ProtectedStudy><StudiesPage /></ProtectedStudy> }
}
const loadDecisions = async () => {
  const { DecisionsPage } = await import('./pages/decisions')
  return { Component: () => <ProtectedStudy><DecisionsPage /></ProtectedStudy> }
}
const loadRunLayout = async () => {
  const { RunRoute } = await import('./pages/run-layout')
  const layout = () => <div className="run-root"><Protected><RunRoute /></Protected></div>
  return { Component: layout }
}
const loadRunOverview = async () => {
  const { RunOverview } = await import('./pages/run-overview')
  return { Component: () => <RunOverview /> }
}
const loadRunBrief = async () => {
  const { RunBrief } = await import('./pages/run-brief')
  return { Component: () => <RunBrief /> }
}
const loadRunEvidence = async () => {
  const { RunEvidence } = await import('./pages/run-evidence')
  return { Component: () => <RunEvidence /> }
}
const loadRunPersona = async () => {
  const { RunPersona } = await import('./pages/run-persona')
  return { Component: () => <RunPersona /> }
}

let router: ReturnType<typeof createBrowserRouter> | undefined

/**
 * Builds the router for the address the browser is on.
 *
 * The route the address names is resolved first and given its component, so
 * the router has no lazy route left to resolve when it renders. Every other
 * route keeps its lazy function, so a later navigation still downloads only
 * the screen it needs.
 */
export async function startRouter(pathname: string) {
  if (router) return router
  const resolved = await resolveRoute(pathname)
  const routeElement = (path: string) => resolved.find(item => item.path === path)?.component
  const runRoute = routeElement('/runs/:runId')
  const briefRoute = routeElement('brief')
  const evidenceRoute = routeElement('evidence')
  const personaRoute = routeElement('personas/:personaId')
  const overviewRoute = routeElement('')
  const studiesRoute = routeElement('/studies')
  const decisionsRoute = routeElement('/decisions')
  router = createBrowserRouter(createRoutesFromElements(
    <Route element={<RouteFrame />} hydrateFallbackElement={<><IntegrationStatus /><AppShell><RouteSkeletonFallback /></AppShell></>}>
      <Route path="/" element={<MarketingRoute><LandingPage /></MarketingRoute>} />
      <Route path="/about" element={<MarketingRoute><AboutPage /></MarketingRoute>} />
      <Route path="/signin" element={<MarketingRoute><SignInPage /></MarketingRoute>} />
      <Route path="/signup" element={<MarketingRoute><SignUpPage /></MarketingRoute>} />
      {import.meta.env.DEV && <Route path="/_gallery" lazy={async () => {
        const { ComponentGallery } = await import('./pages/component-gallery')
        return { Component: () => <Protected><ComponentGallery /></Protected> }
      }} />}
      <Route path="/studies" {...preparedRoute(studiesRoute, loadStudies)} />
      <Route path="/decisions" {...preparedRoute(decisionsRoute, loadDecisions)} />
      <Route path="/studies/new" lazy={async () => {
        const { StudyFormPage } = await import('./pages/study-form')
        return { Component: () => <ProtectedStudy><StudyFormPage /></ProtectedStudy> }
      }} />
      <Route path="/studies/:id/edit" lazy={async () => {
        const { StudyFormPage } = await import('./pages/study-form')
        return { Component: () => <ProtectedStudy><StudyFormPage edit /></ProtectedStudy> }
      }} />
      <Route path="/studies/:id/plan/:runId" lazy={async () => {
        const { StudyPlanPage } = await import('./pages/study-plan')
        return { Component: () => <ProtectedStudy><StudyPlanPage /></ProtectedStudy> }
      }} />
      {/*
        The run routes are always registered. The route the application started
        on is given its component directly, so the first paint carries it; the
        others keep their lazy function, so they travel in their own chunk.
      */}
      <Route
        path="/runs/:runId"
        {...preparedRoute(runRoute, loadRunLayout)}
      >
        <Route index {...preparedRoute(overviewRoute, loadRunOverview)} />
        <Route path="brief" {...preparedRoute(briefRoute, loadRunBrief)} />
        <Route path="evidence" {...preparedRoute(evidenceRoute, loadRunEvidence)} />
        <Route path="personas/:personaId" {...preparedRoute(personaRoute, loadRunPersona)} />
      </Route>
      <Route path="*" element={<NotFound />} />
    </Route>,
  ))
  return router
}
