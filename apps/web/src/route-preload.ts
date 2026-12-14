/**
 * Starts the download of the chunks the current route needs.
 *
 * The router asks for a route's chunks when it is created, and the router is
 * created while the application renders. On a slow connection that put the
 * route's chunks at the end of the queue: the entry chunk had to be parsed
 * and run before the router existed, and the router had to exist before the
 * route could ask for anything.
 *
 * The address is known before the application starts, so the route's chunks
 * can be asked for at once. The imports below run when this module is
 * evaluated, which is as early as the module graph allows, and they run in
 * parallel with the entry chunk's own download rather than after it.
 *
 * The router asks for the same chunks when it is created. The module cache
 * means the second request finds the first one already in flight, so nothing
 * is downloaded twice.
 */
type Path = string

/** The chunks the app screens need, and the ones the public pages do not. */
function chunksFor(path: Path): Promise<unknown>[] {
  const pending: Promise<unknown>[] = []
  const runLayout = () => import('./pages/run-layout.tsx')
  const brief = () => import('./pages/run-brief.tsx')
  const overview = () => import('./pages/run-overview.tsx')
  const evidence = () => import('./pages/run-evidence.tsx')
  const studies = () => import('./pages/studies.tsx')
  const decisions = () => import('./pages/decisions.tsx')
  const skeleton = () => import('./pages/route-skeleton.tsx')

  if (path.startsWith('/runs/')) {
    pending.push(runLayout(), skeleton())
    if (path.endsWith('/brief')) pending.push(brief())
    else if (path.endsWith('/evidence')) pending.push(evidence())
    else pending.push(overview())
    return pending
  }
  if (path === '/studies') pending.push(studies(), skeleton())
  else if (path === '/decisions') pending.push(decisions(), skeleton())
  return pending
}

/**
 * Asks for the chunks the current address needs.
 *
 * A failure here is not fatal. The router asks for the same chunks when it
 * is created, and a chunk that failed here will be asked for again.
 */
export function preloadRouteChunks(pathname: string): void {
  for (const pending of chunksFor(pathname)) {
    void pending.catch(() => undefined)
  }
}

/**
 * Whether the route talks to the API.
 *
 * The landing page and the About page do not. The API adapter is a separate
 * chunk, and asking for it on a page that never calls the API spends the
 * first seconds of a slow connection on bytes the page will not use. Those
 * bytes are taken from the photograph that is the landing page's largest
 * contentful paint.
 */
export function routeNeedsApi(pathname: string): boolean {
  return pathname.startsWith('/studies') || pathname.startsWith('/decisions') || pathname.startsWith('/runs/')
}
