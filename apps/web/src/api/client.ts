import { parseApiConfig } from './config.ts'
import type { Api, OperationCall } from './interfaces.ts'
import type { ApiRequest, ApiResponse, Operation } from './contract/index.ts'
import type { MockOptions } from './mock-adapter.ts'
import type { TokenProvider } from './http-adapter.ts'
import type { WorkspaceAccess } from './write-policy.ts'
import { loadAdapter } from './adapter-preload.ts'

export type ApiClientOptions = {
  getToken?: TokenProvider
  mock?: MockOptions
  getSessionSignal?: () => AbortSignal
  workspaceAccess?: WorkspaceAccess
}

/**
 * The client is built synchronously, but the adapter behind it is not.
 *
 * The mock adapter is built from Zod schemas, so importing it eagerly put the
 * whole schema layer into the main bundle. The landing page never calls the
 * API: a visitor session is signed out, so no request is ever made and the
 * adapter is never needed. Loading it on the first request keeps that layer
 * out of the landing page's critical path.
 *
 * The adapter is created lazily rather than at build time, so the first
 * request waits for the chunk. That wait is paid only by pages that actually
 * talk to the API, and the chunk loads in parallel with the request the
 * caller was going to make anyway.
 *
 * The chunk is requested by `adapter-preload.ts`, which the entry point
 * imports for its side effect. That import starts as the first statement of
 * the entry chunk runs, so the adapter travels while the rest of the entry
 * chunk is still being parsed. The promise here waits for the same
 * download rather than starting a second one.
 */
function lazyApi(load: () => Promise<Api>): Api {
  // Each group and method below mirrors `bindApi`, so the deferred adapter
  // exposes exactly the same surface as the eager one.
  const call = <K extends Operation>(group: keyof Api, method: string): OperationCall<K> =>
    (async (request: ApiRequest<K>, signal?: AbortSignal) => {
      const ready = await load()
      const target = (ready[group] as unknown as Record<string, OperationCall<K>>)[method]
      return target(request, signal)
    }) as OperationCall<K>

  return {
    auth: { getMe: call('auth', 'getMe') },
    studies: {
      listStudies: call('studies', 'listStudies'), createStudy: call('studies', 'createStudy'),
      getStudy: call('studies', 'getStudy'), patchStudy: call('studies', 'patchStudy'),
      deleteStudy: call('studies', 'deleteStudy'),
    },
    evidence: {
      createSource: call('evidence', 'createSource'), listSources: call('evidence', 'listSources'),
      deleteSource: call('evidence', 'deleteSource'), getSourceChunk: call('evidence', 'getSourceChunk'),
      listClaims: call('evidence', 'listClaims'), getClaim: call('evidence', 'getClaim'),
    },
    plans: { approveRun: call('plans', 'approveRun') },
    runs: {
      createRun: call('runs', 'createRun'), listRuns: call('runs', 'listRuns'),
      getRun: call('runs', 'getRun'), cancelRun: call('runs', 'cancelRun'),
      replayRun: call('runs', 'replayRun'), streamRunEvents: call('runs', 'streamRunEvents'),
    },
    personas: {
      listPanel: call('personas', 'listPanel'), getPanelStats: call('personas', 'getPanelStats'),
      listPanelResponses: call('personas', 'listPanelResponses'),
      createInterview: call('personas', 'createInterview'),
      createInterviewTurn: call('personas', 'createInterviewTurn'),
    },
    briefs: { getBrief: call('briefs', 'getBrief'), getBriefMarkdown: call('briefs', 'getBriefMarkdown') },
    about: { getAbout: call('about', 'getAbout') },
    operations: { getHealth: call('operations', 'getHealth'), getReadiness: call('operations', 'getReadiness') },
  }
}

export function createApiClient(options: ApiClientOptions = {}): {
  mode: 'mock' | 'live'
  api: Api
  prefetch: () => Promise<void>
  dispose: () => void
} {
  const config = parseApiConfig(import.meta.env)
  if (config.mode === 'mock') {
    let adapter: Api | undefined
    let disposed = false
    const load = async () => {
      const { createMockAdapter } = await loadAdapter('mock')
      if (disposed) throw new Error('The API client was disposed before the mock adapter loaded.')
      adapter ??= createMockAdapter!({ ...options.mock, getSessionSignal: options.getSessionSignal }) as Api
      return adapter
    }
    return {
      mode: config.mode,
      api: lazyApi(load),
      prefetch: async () => { await load() },
      dispose: () => { disposed = true; adapter = undefined },
    }
  }
  if (!options.getToken) throw new Error('A Firebase token provider is required in live API mode.')
  const { getToken, getSessionSignal, workspaceAccess } = options
  let adapter: Api | undefined
  let disposed = false
  const load = async () => {
    const { createHttpAdapter } = await loadAdapter('live')
    if (disposed) throw new Error('The API client was disposed before the HTTP adapter loaded.')
    adapter ??= createHttpAdapter!({ baseUrl: config.baseUrl, getToken, getSessionSignal, workspaceAccess }) as Api
    return adapter
  }
  return {
    mode: config.mode,
    api: lazyApi(load),
    prefetch: async () => { await load() },
    dispose: () => { disposed = true; adapter = undefined },
  }
}

export type { ApiResponse }
