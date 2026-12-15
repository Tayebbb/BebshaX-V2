import { experimental_streamedQuery, useInfiniteQuery, useMutation, useQueries, useQuery, useQueryClient, type QueryKey, type UseQueryOptions } from '@tanstack/react-query'
import type { ApiRequest, Claim, ClaimType, ClientRunEvent, Run, Study, Workspace, StudyListQuery } from './contract/index.ts'
import type { Api } from './interfaces.ts'
import { AppError, retryDelay, shouldRetry } from './errors.ts'
import { useApiContext } from './context.ts'

export type ApiQueryOptions = { enabled?: boolean; refetchInterval?: number | false; staleTime?: number }
export const apiKey = (scope: string, ...key: QueryKey) => ['bebshax', scope, ...key] as const

function useRead<Req, Res>(
  select: (api: Api) => (request: Req, signal?: AbortSignal) => Promise<Res>,
  request: Req,
  key: QueryKey,
  options?: Pick<UseQueryOptions<Res>, 'enabled' | 'refetchInterval' | 'staleTime'>,
) {
  const { api, scope } = useApiContext()
  return useQuery({
    queryKey: apiKey(scope, ...key), queryFn: ({ signal }) => select(api)(request, signal),
    retry: shouldRetry, retryDelay, refetchOnReconnect: true, ...options,
  })
}

function useWrite<Req, Res>(
  select: (api: Api) => (request: Req) => Promise<Res>,
  invalidate: (data: Res, request: Req) => QueryKey[],
  idempotent = false,
  conflictKey?: (request: Req) => QueryKey,
) {
  const { api, scope } = useApiContext()
  const client = useQueryClient()
  return useMutation({
    mutationFn: (request: Req) => select(api)(request),
    retry: idempotent ? shouldRetry : false, retryDelay,
    onSuccess: async (data, request) => {
      await Promise.all(invalidate(data, request).map(key => client.invalidateQueries({ queryKey: apiKey(scope, ...key) })))
    },
    onError: async (error, request) => {
      if (error instanceof AppError && error.code === 'VERSION_CONFLICT' && conflictKey) {
        await client.invalidateQueries({ queryKey: apiKey(scope, ...conflictKey(request)) })
      }
    },
  })
}

const runChanged = (run: Run) => [
  ['runs', run.id, 'snapshot'], ['studies', run.study_id, 'runs'], ['workspaces', run.workspace_id, 'studies'],
]

/**
 * How long a fetched session stays fresh.
 *
 * The session is asked for in the runtime, before the application has
 * mounted, and the session provider asks for the same record under the same
 * key. Without a fresh window the provider treats the result as stale and
 * asks for it again, which put a second request on the critical path of every
 * app screen.
 */
export const sessionStaleTime = 30_000

export function useGetMe(options?: ApiQueryOptions) {
  return useRead(api => api.auth.getMe, {}, ['auth', 'me'], { staleTime: sessionStaleTime, ...options })
}

export function useListStudies(r: ApiRequest<'listStudies'>, options?: ApiQueryOptions) {
  return useRead(api => api.studies.listStudies, r, ['workspaces', r.path.ws, 'studies', r.query ?? {}], options)
}

export function useStudyPages(ws: Workspace['id'], query: Omit<StudyListQuery, 'cursor'>) {
  const { api, scope } = useApiContext()
  return useInfiniteQuery({
    queryKey: apiKey(scope, 'workspaces', ws, 'studies', 'pages', query),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => api.studies.listStudies({ path: { ws }, query: { ...query, cursor: pageParam } }, signal),
    getNextPageParam: page => page.next_cursor ?? undefined,
    // The list is asked for before the screen is drawn, and the answer sits in
    // the cache when the screen mounts. Without a stale time the query treated
    // the answer as stale the moment it arrived and asked again, so the screen
    // was drawn a second time with the same list.
    staleTime: STUDIES_STALE_TIME,
    retry: shouldRetry,
    retryDelay,
  })
}

/**
 * How many decisions the Today screen shows before the reader asks for more.
 *
 * The runtime asks for this list before the screen is drawn, so the two places
 * that need it read it from here rather than each keeping its own copy.
 */
export const RECENT_DECISION_LIMIT = 3

/**
 * How long the list of decisions stays fresh.
 *
 * The answer is asked for before the screen is drawn, so it has to survive the
 * trip from the request to the first render.
 */
export const STUDIES_STALE_TIME = 15_000

export function useGetStudy(r: ApiRequest<'getStudy'>, options?: ApiQueryOptions) {
  return useRead(api => api.studies.getStudy, r, ['studies', r.path.id], options)
}

export function useListSources(r: ApiRequest<'listSources'>, options?: ApiQueryOptions & { pollPending?: boolean }) {
  const { pollPending, ...readOptions } = options ?? {}
  return useRead(api => api.evidence.listSources, r, ['studies', r.path.id, 'sources', r.query ?? {}], {
    ...readOptions,
    refetchInterval: pollPending ? query => query.state.data?.items.some(source => source.status === 'PENDING') ? 2000 : false
      : readOptions.refetchInterval,
  })
}

export function useSourcePages(id: Study['id']) {
  const { api, scope } = useApiContext()
  return useInfiniteQuery({
    queryKey: apiKey(scope, 'studies', id, 'sources', 'pages'),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => api.evidence.listSources({ path: { id }, query: { limit: 30, cursor: pageParam } }, signal),
    getNextPageParam: page => page.next_cursor ?? undefined,
    retry: shouldRetry,
    retryDelay,
    refetchInterval: query => query.state.data?.pages.some(page => page.items.some(source => source.status === 'PENDING')) ? 2000 : false,
  })
}

export function useGetSourceChunk(r: ApiRequest<'getSourceChunk'>, options?: ApiQueryOptions) {
  return useRead(api => api.evidence.getSourceChunk, r, ['sources', r.path.id, 'chunks', r.path.chunk_id], options)
}

export function useListRuns(r: ApiRequest<'listRuns'>, options?: ApiQueryOptions) {
  return useRead(api => api.runs.listRuns, r, ['studies', r.path.id, 'runs', r.query ?? {}], options)
}

/**
 * How long a fetched brief stays fresh.
 *
 * The brief is asked for before the route has loaded, in the runtime, and the
 * component that shows it asks for the same record under the same key.
 * Without a fresh window the component treats the prefetched result as stale
 * the moment it mounts and asks for it a second time, which put a second
 * round trip on the critical path of the largest contentful paint on the
 * route. The two calls have to agree on the window, or the prefetch is
 * wasted.
 */
export const briefStaleTime = 15_000

/**
 * How long a fetched run record stays fresh.
 *
 * The run record is asked for in the runtime, before the route has loaded,
 * in the same way as the brief. The component that shows it asks for the same
 * record under the same key, so the two have to agree on the window. Without
 * one the component treated the prefetched record as stale the moment it
 * mounted and asked for it again, and the second request was on the critical
 * path of the brief.
 */
export const runStaleTime = 15_000

export function useGetRun(r: ApiRequest<'getRun'>, options?: ApiQueryOptions) {
  return useRead(api => api.runs.getRun, r, ['runs', r.path.id, 'snapshot'], { staleTime: runStaleTime, ...options })
}

export function useGetBrief(r: ApiRequest<'getBrief'>, options?: ApiQueryOptions) {
  return useRead(api => api.briefs.getBrief, r, ['runs', r.path.id, 'brief'], { staleTime: briefStaleTime, ...options })
}

export function useGetBriefMarkdown(r: ApiRequest<'getBriefMarkdown'>, options?: ApiQueryOptions) {
  return useRead(api => api.briefs.getBriefMarkdown, r, ['runs', r.path.id, 'brief', 'markdown'], options)
}

export function useListClaims(r: ApiRequest<'listClaims'>, options?: ApiQueryOptions) {
  return useRead(api => api.evidence.listClaims, r, ['runs', r.path.id, 'claims', r.query ?? {}], options)
}

export function useClaimPages(id: Run['id'], type?: ClaimType) {
  const { api, scope } = useApiContext()
  return useInfiniteQuery({
    queryKey: apiKey(scope, 'runs', id, 'claims', 'pages', type ?? null),
    initialPageParam: undefined as string | undefined,
    queryFn: ({ pageParam, signal }) => api.evidence.listClaims({ path: { id }, query: { type, limit: 20, cursor: pageParam } }, signal),
    getNextPageParam: page => page.next_cursor ?? undefined,
    retry: shouldRetry,
    retryDelay,
  })
}

export function useGetClaim(r: ApiRequest<'getClaim'>, options?: ApiQueryOptions) {
  return useRead(api => api.evidence.getClaim, r, ['claims', r.path.id], options)
}

export function useClaimDetails(ids: Claim['id'][]) {
  const { api, scope } = useApiContext()
  return useQueries({
    queries: ids.map(id => ({
      queryKey: apiKey(scope, 'claims', id),
      queryFn: ({ signal }) => api.evidence.getClaim({ path: { id } }, signal),
      staleTime: 15_000,
      retry: shouldRetry,
      retryDelay,
    })),
  })
}

export function useListPanel(r: ApiRequest<'listPanel'>, options?: ApiQueryOptions) {
  return useRead(api => api.personas.listPanel, r, ['runs', r.path.id, 'panel', 'members', r.query ?? {}], options)
}

export function useGetPanelStats(r: ApiRequest<'getPanelStats'>, options?: ApiQueryOptions) {
  return useRead(api => api.personas.getPanelStats, r, ['runs', r.path.id, 'panel', 'stats'], options)
}

export function useListPanelResponses(r: ApiRequest<'listPanelResponses'>, options?: ApiQueryOptions) {
  return useRead(api => api.personas.listPanelResponses, r, ['runs', r.path.id, 'panel', 'responses', r.query ?? {}], options)
}

export function useGetAbout(r: ApiRequest<'getAbout'>, options?: ApiQueryOptions) {
  return useRead(api => api.about.getAbout, r, ['about', r.query?.lang ?? 'en'], options)
}

export function useGetHealth(options?: ApiQueryOptions) {
  return useRead(api => api.operations.getHealth, {}, ['ops', 'health'], options)
}

export function useGetReadiness(options?: ApiQueryOptions) {
  return useRead(api => api.operations.getReadiness, {}, ['ops', 'readiness'], options)
}

export function useCreateStudy() {
  return useWrite(api => api.studies.createStudy, (_out, r) => [['workspaces', r.path.ws, 'studies']])
}

export function usePatchStudy() {
  return useWrite(api => api.studies.patchStudy,
    (out) => [['workspaces', out.workspace_id, 'studies'], ['studies', out.id]], false, request => ['studies', request.path.id])
}

export function useDeleteStudy() {
  return useWrite(api => api.studies.deleteStudy,
    (_out, r) => [['workspaces'], ['studies', r.path.id], ['runs'], ['claims'], ['sources']], false, request => ['studies', request.path.id])
}

export function useCreateSource() {
  return useWrite(api => api.evidence.createSource, (out) => [['studies', out.study_id, 'sources']])
}

export function useDeleteSource() {
  return useWrite(api => api.evidence.deleteSource, (_out, r) => [['studies'], ['sources', r.path.id], ['claims']])
}

export function useCreateRun() {
  return useWrite(api => api.runs.createRun, runChanged, true)
}

export function useApproveRun() {
  return useWrite(api => api.plans.approveRun, runChanged, true, request => ['runs', request.path.id, 'snapshot'])
}

export function useCancelRun() {
  return useWrite(api => api.runs.cancelRun, runChanged, true)
}

export function useReplayRun() {
  return useWrite(api => api.runs.replayRun, runChanged, true)
}

export function useCreateInterview() {
  return useWrite(api => api.personas.createInterview, () => [])
}

export function useCreateInterviewTurn() {
  return useWrite(api => api.personas.createInterviewTurn, () => [])
}

// ASSUMPTION(A-012, COVERAGE E17). Capture the initial snapshot cursor once for each mounted playback session.
export function useStreamRunEvents(request: ApiRequest<'streamRunEvents'>, options?: Pick<ApiQueryOptions, 'enabled'>) {
  const { api, scope } = useApiContext()
  const client = useQueryClient()
  const id = request.path.id
  const queryKey = apiKey(scope, 'runs', id, 'events', request.query ?? {}, request.headers ?? {})
  return useQuery({
    queryKey, enabled: options?.enabled, staleTime: Infinity, refetchOnWindowFocus: false, retry: false,
    queryFn: experimental_streamedQuery({
      refetchMode: 'append',
      streamFn: async function* ({ signal }) {
        const previous = client.getQueryData<ClientRunEvent[]>(queryKey)?.at(-1)
        const events = await api.runs.streamRunEvents(previous ? {
          ...request, headers: { 'Last-Event-ID': previous.id },
        } : request, signal)
        for await (const frame of events) {
          // The run-event reader is built from Zod schemas, so it is loaded
          // here rather than with the module. It is only needed by the run
          // pages, and importing it eagerly put the schema library on the
          // landing page's critical path.
          const { knownRunEvent } = await import('./contract/event-reader.ts')
          const event = knownRunEvent(frame)
          if (!event) { yield frame; continue }
          if (event.type === 'run.status_changed' || event.type === 'plan.ready' || event.type === 'model.degraded') {
            void client.invalidateQueries({ queryKey: apiKey(scope, 'runs', id, 'snapshot') })
            if (event.type === 'run.status_changed') {
              void client.invalidateQueries({ queryKey: apiKey(scope, 'workspaces') })
              void client.invalidateQueries({ queryKey: apiKey(scope, 'studies'), predicate: query => query.queryKey[4] === 'runs' })
            }
          }
          if (event.type === 'brief.published') {
            void client.invalidateQueries({ queryKey: apiKey(scope, 'runs', id, 'brief') })
            void client.invalidateQueries({ queryKey: apiKey(scope, 'runs', id, 'claims') })
          }
          if (event.type === 'stats.ready' || event.type === 'robustness.ready') {
            void client.invalidateQueries({ queryKey: apiKey(scope, 'runs', id, 'panel') })
          }
          if (event.type === 'run.completed' || event.type === 'run.cancelled' || event.type === 'run.failed') {
            void client.invalidateQueries({ queryKey: apiKey(scope, 'runs', id, 'snapshot') })
          }
          yield frame
        }
      },
    }),
  })
}
