import { QueryClient } from '@tanstack/react-query'
import { createApiClient } from '../api/client'
import { parseApiConfig } from '../api/config'
import { diagnostics } from '../api/diagnostics'
import type { Me, Run } from '../api/contract'
import { apiKey, RECENT_DECISION_LIMIT } from '../api/hooks'
import type { Role } from '../contexts'

const roleKey = 'bebshax-role'
type Identity = { scope: string; credential: 'loading' | 'signed-out' | 'signed-in'; uid: string | null }

/**
 * The run identifier in a brief route.
 *
 * The brief is the largest contentful paint on the brief route, and the
 * route's own chunks are the last thing to arrive on a slow connection. The
 * request for the brief does not need the route: it needs the identifier,
 * which is in the address. Reading it here lets the request travel while the
 * route's chunks are still on the wire, instead of starting after them.
 *
 * The identifier is a prefix, an underscore and the rest of the name, so the
 * underscore has to be part of the pattern. A pattern that stopped at the
 * underscore matched no identifier at all, and the prefetch never ran: the
 * brief was then asked for only after the run record had arrived, which put
 * two requests in a row on the critical path.
 */
export function runIdFromPath(pathname: string): Run['id'] | undefined {
  const match = /^\/runs\/([A-Za-z0-9]+_[A-Za-z0-9]+)(?:\/|$)/.exec(pathname)
  return match ? (match[1] as Run['id']) : undefined
}

export async function createRuntime() {
  const config = parseApiConfig(import.meta.env)
  // Render's free tier sleeps when idle; wake it while the visitor reads the page so sign-in is not slow.
  if (config.mode === 'live' && typeof fetch === 'function') void fetch(`${config.baseUrl}/healthz`, { mode: 'no-cors' }).catch(() => undefined)
  const firebase = config.mode === 'live' ? (await import('./firebase')).createFirebaseSession(import.meta.env) : undefined
  const readRole = (): Role => {
    if (config.mode !== 'mock') return 'visitor'
    const search = new URLSearchParams(location.search).get('role')
    if (search === 'visitor' || search === 'founder' || search === 'judge') {
      localStorage.setItem(roleKey, search)
      return search
    }
    const stored = localStorage.getItem(roleKey)
    return stored === 'founder' || stored === 'judge' ? stored : 'visitor'
  }
  let mockRole = readRole()
  let revision = 0
  let sessionRequest = new AbortController()
  let identity: Identity = { scope: 'initial', credential: 'loading', uid: null }
  const queryClient = new QueryClient({ defaultOptions: {
    queries: { networkMode: 'always' },
    mutations: { networkMode: 'always' },
  } })
  const listeners = new Set<() => void>()
  const change = (credential: Identity['credential'], uid: string | null) => {
    if (identity.credential === credential && identity.uid === uid) return
    sessionRequest.abort()
    sessionRequest = new AbortController()
    queryClient.clear()
    diagnostics.clear()
    identity = { credential, uid, scope: `${config.mode}/${++revision}` }
    for (const listener of listeners) listener()
  }
  const syncMockRole = () => change(mockRole === 'visitor' ? 'signed-out' : 'signed-in', mockRole === 'visitor' ? null : `mock-${mockRole}`)
  const setRole = (role: Role) => {
    if (config.mode !== 'mock') return
    mockRole = role
    localStorage.setItem(roleKey, role)
    const url = new URL(location.href)
    if (url.searchParams.has('role')) {
      url.searchParams.delete('role')
      history.replaceState(history.state, '', url)
    }
    syncMockRole()
  }
  const client = createApiClient({
    getToken: firebase?.getToken,
    getSessionSignal: () => sessionRequest.signal,
    workspaceAccess: () => {
      const me = queryClient.getQueryData<Me>(apiKey(identity.scope, 'auth', 'me'))
      return { scope: identity.scope, me: me?.user.firebase_uid === identity.uid ? me : undefined }
    },
    mock: {
      getRole: () => mockRole,
      getFaultSearch: import.meta.env.DEV ? () => location.search : undefined,
      storage: config.mode === 'mock' ? sessionStorage : undefined,
    },
  })
  if (firebase) firebase.observe(uid => change(uid ? 'signed-in' : 'signed-out', uid))
  else syncMockRole()

  // The adapter is a separate chunk. Without this the first API call on a
  // route waits for that chunk to download, which puts the chunk at the very
  // end of the route's critical path: it cannot start until the route chunk
  // has run, and the route's own content cannot render until the adapter
  // has arrived. Starting the download here puts it in the same window as the
  // route chunks instead.
  //
  // The public pages do not call the API at all. Asking for the adapter
  // there spends the first seconds of a slow connection on bytes the page
  // never uses, and those bytes are taken from the photograph that is the
  // landing page's largest contentful paint.
  const publicPage = !location.pathname.startsWith('/studies') &&
    !location.pathname.startsWith('/decisions') && !location.pathname.startsWith('/runs/')

  /**
   * The requests the route is going to make.
   *
   * They are started here, before the application renders, and the adapter
   * is awaited first so that the first request leaves without waiting for
   * the adapter chunk to be evaluated.
   *
   * The requests are made through the API directly and the answers are put
   * into the cache by hand. The query client schedules its own work, and on a
   * throttled processor the schedule was not reached until after the first
   * render had taken the main thread: the request for the session left at
   * the two hundred and fifteenth second and the route's own data at the
   * two hundred and thirtieth, both of them behind the screen that shows
   * them. Asking the API here and filling the cache leaves the request on
   * the wire before the render, and the component finds the answer waiting
   * for it.
   */
  const warmUp = async () => {
    if (publicPage || identity.credential !== 'signed-in') return
    const scope = identity.scope
    performance.mark('warm-start')
    await client.prefetch()
    performance.mark('warm-prefetch-done')

    /**
     * Asks for one record and puts the answer into the cache.
     *
     * The key is the one the component uses, so the component finds the
     * answer rather than asking again. The answer is stamped as fresh, and
     * the component's own fresh window is longer than the time between this
     * and the render, so the component does not ask for it a second time.
     */
    const warm = async <T,>(key: readonly unknown[], ask: (signal?: AbortSignal) => Promise<T>, mark?: string) => {
      const answer = await ask()
      if (identity.scope === scope) queryClient.setQueryData(key, answer)
      if (mark) performance.mark(mark)
      return answer
    }

    // The session is asked for on every route, and it takes no parameters,
    // so the request can start here rather than when the session provider
    // mounts. The app screens wait for the session before they can ask for
    // anything else, so this request was the first of two in a row on their
    // critical path.
    const session = warm(
      apiKey(scope, 'auth', 'me'),
      signal => client.api.auth.getMe({}, signal),
      'warm-session-done',
    )

    // The brief is asked for as soon as the address is known, so the request
    // travels while the route's chunks are still on the wire. The component
    // that shows the brief asks for the same record under the same key, and
    // the two have to agree on the fresh window or the component would ask
    // for it a second time.
    //
    // The run record is asked for at the same time, and for the same reason.
    // The brief route shows the record's status and its journey above the
    // brief, so the record is on the critical path too. Asking for the two
    // together puts them in the same window; asking for the record first and
    // the brief after it puts two requests in a row on the critical path.
    const briefRunId = runIdFromPath(location.pathname)
    const brief = briefRunId
      ? warm(
        apiKey(scope, 'runs', briefRunId, 'brief'),
        signal => client.api.briefs.getBrief({ path: { id: briefRunId } }, signal),
        'warm-brief-done',
      )
      : undefined
    const snapshot = briefRunId
      ? warm(
        apiKey(scope, 'runs', briefRunId, 'snapshot'),
        signal => client.api.runs.getRun({ path: { id: briefRunId } }, signal),
        'warm-snapshot-done',
      )
      : undefined

    // The brief's own claims are asked for at the same time as the brief.
    //
    // The brief lists the claims it is made of, and the component asks for
    // each of them once it has the brief. The component's questions were
    // not reached until after the first render had taken the main thread,
    // so the claims arrived after the screen that shows them, and the
    // paragraph that is the largest contentful paint was waiting on them.
    //
    // The claim identifiers are in the brief's answer, so the requests for
    // them leave in the same window as the request for the brief itself.
    //
    // The claims do not hold up the first paint. The paragraph at the top of
    // the brief is the largest contentful paint on this route, and it is in
    // the card that the brief's own answer fills in. The claims are in the
    // sections below it, and the component that shows them asks for them
    // itself. Waiting for the claims before the application drew meant the
    // paragraph waited for a second round trip that it did not depend on:
    // the brief's answer had to arrive first, and the claims could only be
    // asked for after it, so the first paint was held back by two round
    // trips instead of one.
    //
    // The requests are still made here, in the same window, so the claims
    // are usually in the cache by the time the component asks for them and
    // the component does not have to ask again.
    //
    // This chain is not awaited, so a failure in it is not the application's
    // failure. The component that shows the claims asks for them itself and
    // reports the failure the way it reports any other.
    const claims = brief
      ? (async () => {
        const answer = await brief
        if (identity.scope !== scope) return
        const ids = [...new Set([
          ...answer.sections.flatMap(section => section.claim_ids),
          ...answer.contradictions.flatMap(item => [item.claim_a_id, item.claim_b_id]),
          ...answer.validation_plan.map(item => item.claim_id),
        ])]
        await Promise.all(ids.map(id => warm(
          apiKey(scope, 'claims', id),
          signal => client.api.evidence.getClaim({ path: { id } }, signal),
        )))
        return answer
      })()
      : undefined
    claims?.catch(() => undefined)

    // The Today screen's own list of decisions is asked for here too.
    //
    // The screen could not ask for it any earlier, because the workspace it
    // reads from comes with the session. But it could ask for it as soon as
    // the session had arrived, and it did not: the screen was drawn, and the
    // request left only after the first render had taken the main thread. The
    // list was therefore drawn as a skeleton and then filled in, and the
    // question that is the largest contentful paint waited for the second
    // render.
    //
    // The list is an infinite query, so its answer is stored as a page list
    // rather than as a single record.
    const studies = location.pathname === '/studies'
      ? (async () => {
        const me = await session
        if (identity.scope !== scope) return
        const workspace = me.workspaces.find(item => item.kind === 'PERSONAL') ?? me.workspaces[0]
        if (!workspace) return
        const query = { sort: 'updated_at' as const, limit: RECENT_DECISION_LIMIT }
        const answer = await client.api.studies.listStudies({ path: { ws: workspace.id }, query }, undefined)
        if (identity.scope !== scope) return
        queryClient.setQueryData(
          apiKey(scope, 'workspaces', workspace.id, 'studies', 'pages', query),
          { pages: [answer], pageParams: [undefined] },
        )
      })()
      : undefined
    // The answers are awaited, because the requests are made here and the
    // application waits for this before it draws. The screen that shows the
    // data is then drawn with the data in it, rather than empty and then
    // filled in. The wait is one round trip, not a chain of them.
    //
    // The claims are not in this wait. They are asked for in the same window,
    // but they can only be asked for after the brief's answer has arrived, so
    // including them put a second round trip in front of the first paint. The
    // component that shows them asks for them itself, and finds them in the
    // cache when they have arrived. The paragraph at the top of the brief,
    // which is the largest contentful paint on this route, does not depend on
    // them.
    await Promise.allSettled([session, brief, snapshot, studies])
    performance.mark('warm-critical-done')
  }

  const warmed = warmUp()

  return {
    ...client, queryClient,
    /**
     * The route's first requests, once they have left.
     *
     * The application waits for this before it renders, so the request for
     * the session and the request for the route's data are already on the
     * wire when the first screen is drawn. Without it the render and the
     * request took turns on the main thread, and the data arrived after the
     * screen that shows it had already been drawn empty.
     */
    warmed,
    subscribe(listener: () => void) {
      listeners.add(listener)
      return () => { listeners.delete(listener) }
    },
    identity: () => identity, setRole,
    signIn: firebase?.signIn ?? (async () => setRole('founder')),
    signInWithEmail: firebase?.signInWithEmail,
    signUpWithEmail: firebase?.signUpWithEmail,
    resetPassword: firebase?.resetPassword,
    signOut: firebase?.signOut ?? (async () => setRole('visitor')),
  }
}
export type AppRuntime = Awaited<ReturnType<typeof createRuntime>>
