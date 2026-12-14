import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import App from './App.tsx'
import { startRouter } from './router.tsx'
import { createRuntime, type AppRuntime } from './session/runtime'
import { loadAdapters } from './api/adapter-preload.ts'
import { preloadRouteChunks, routeNeedsApi } from './route-preload.ts'
import { declareOptionalFaces } from './optional-fonts.ts'

/**
 * The chunks the current route needs are asked for before the application
 * starts.
 *
 * The router asks for a route's chunks when it is created, and the router is
 * created while the application renders. On a slow connection that put the
 * route's chunks behind the entry chunk: the entry chunk had to be parsed
 * and run before the router existed, and the router had to exist before the
 * route could ask for anything. The route's own content could not appear
 * until its chunk arrived, so that whole sequence was on the critical path.
 *
 * The address is known before the application starts, so the chunks are asked
 * for at once. They travel in parallel with the entry chunk rather than
 * after it. The router asks for the same chunks when it is created, and the
 * module cache means nothing is downloaded twice.
 *
 * The API adapter is asked for in the same way, but only on the routes that
 * talk to the API. The landing page and the About page do not, and the
 * adapter is a large chunk. Spending the first seconds of a slow connection
 * on it takes those seconds from the photograph that is the landing page's
 * largest contentful paint.
 */
preloadRouteChunks(window.location.pathname)

// The adapter is asked for before the application renders.
//
// The adapter's own chunk travels in parallel with the entry chunk, but the
// module is not evaluated until the browser gets to it, and the browser
// evaluates it in the order the tasks were queued. React's first render is
// a long task on a throttled processor, so the adapter was evaluated after
// the render: the route had already painted its shell, and the first
// request for the run record could not be made until the adapter was ready.
// Awaiting the adapter here puts its evaluation ahead of the render, and the
// request for the data leaves as soon as the runtime exists.
const adaptersReady = routeNeedsApi(window.location.pathname) ? loadAdapters() : Promise.resolve()
performance.mark('main-enter')

async function start() {
  let runtime: AppRuntime | undefined
  try {
    await adaptersReady
    performance.mark('main-adapters-ready')
    runtime = await createRuntime()
    performance.mark('main-runtime-ready')
    // The route's first requests are issued before the application renders.
    //
    // React's first render is a long task on a throttled processor, and the
    // request for the session could not start until the render had given
    // the main thread back. The screen that shows the data was therefore
    // drawn empty, and the data arrived after it.
    //
    // The answers are not waited for. Waiting for them made the first paint
    // later than the data, because the screen stayed empty for as long as
    // the request took, and the route's largest contentful paint is the text
    // the request brings.
    await runtime.warmed
    performance.mark('main-warmed')
  }
  catch (error) { console.error('Application configuration could not be loaded', error) }

  // The router is built here, and the route the address names is resolved
  // before it is built.
  //
  // A route that still has its lazy function when the router renders is drawn
  // as the router's fallback: the shell, with a skeleton where the route's
  // content goes. The route's own content then arrives in a second commit,
  // published inside a transition, which the browser renders at the lowest
  // priority. The screen's largest contentful paint is in that second
  // commit, so it waited for a low-priority render that nothing needed.
  const appRouter = await startRouter(window.location.pathname)
  performance.mark('main-router-ready')

  createRoot(document.getElementById('root')!).render(
    <StrictMode><App runtime={runtime} router={appRouter} /></StrictMode>,
  )
  performance.mark('main-render-called')

  // The two faces that the first paint does not need are declared after the
  // screen has been painted.
  //
  // A font declaration is also a request for the file. Both faces are
  // `optional`, so the browser keeps the fallback when the face is not ready
  // in time and never swaps it in afterwards. Asking for them while the
  // screen was being painted spent part of a slow connection on bytes that
  // were then skipped, because the files arrived after the paint.
  //
  // The declaration is made after the first frame, so the request does not
  // share the connection with the content the reader is waiting for, and the
  // faces are still in place on a fast connection.
  requestAnimationFrame(() => requestAnimationFrame(() => declareOptionalFaces()))
}

void start()
