import { operations, type ClientRunEvent, type ApiRequest, type ApiResponse, type Operation, type OperationDefinition } from './contract/index.ts'
import { decodeRequest, decodeResponse, delay, apiError, asAppError } from './errors.ts'
import { traceError, traceRequest } from './diagnostics.ts'
import { bindApi, type OperationCall } from './interfaces.ts'
import { mockStore, type MockOptions } from './mock/store.ts'
import { studyMocks, sourceMocks } from './mock/studies.ts'
import { runMocks } from './mock/runs.ts'
import { aboutMocks, briefMocks, claimMocks, personaMocks } from './mock/reads.ts'
import { mockFault } from './mock/faults.ts'

export type { MockOptions }

export function createMockAdapter(options: MockOptions = {}) {
  const store = mockStore(options)
  const attempts = new Map<string, number[]>()
  const handlers = {
    ...runMocks(store), ...studyMocks(store), ...sourceMocks(store), ...claimMocks(store),
    ...briefMocks(store), ...personaMocks(store), ...aboutMocks(store),
    getMe: async () => store.me(),
    getHealth: async () => ({ status: 'ok' as const }),
    getReadiness: async () => ({ status: 'ok' as const, db: true, persona_pack: true, migration_head: true }),
  } satisfies { [K in Operation]: OperationCall<K> }

  const api = bindApi(<K extends Operation>(operation: K) => async (request: ApiRequest<K>, requestSignal?: AbortSignal) => {
    const spec: OperationDefinition = operations[operation]
    const sessionSignal = spec.public ? undefined : options.getSessionSignal?.()
    const signal = requestSignal && sessionSignal ? AbortSignal.any([requestSignal, sessionSignal]) : requestSignal ?? sessionSignal
    const track = traceRequest(operation)
    try {
      if (options.getFaultSearch) mockFault(operation, options.getFaultSearch())
      const role = options.getRole?.()
      // ASSUMPTION(A-014, docs/DATA_AND_API Mock and replay). Delay is configurable for unit tests.
      await delay(options.latencyMs ?? (spec.method === 'GET' ? 160 : 260), signal)
      if (!spec.public && role !== options.getRole?.()) throw apiError('UNAUTHENTICATED', 'The mock session changed.')
      if (!spec.public) {
        const user = store.me().user.id
        const now = Date.now()
        const minute = (attempts.get(user) ?? []).filter(time => now - time < 60_000)
        if (minute.length >= 120) throw apiError('RATE_LIMITED', 'API request limit reached.', [], Math.ceil((minute[0] + 60_000 - now) / 1000))
        attempts.set(user, [...minute, now])
      }

      const parts = request as { path?: unknown; query?: unknown; body?: unknown; headers?: unknown }
      const decoded = {
        ...(spec.path && { path: decodeRequest(spec.path, parts.path) }),
        ...(spec.query && { query: decodeRequest(spec.query, parts.query ?? {}) }),
        ...(spec.body && { body: decodeRequest(spec.body, parts.body) }),
        ...(spec.headers && { headers: decodeRequest(spec.headers, parts.headers ?? {}) }),
      }
      const handler = handlers[operation] as OperationCall<K>
      const response = await handler(decoded as ApiRequest<K>, signal)
      if (spec.method !== 'GET') store.persist()
      if (operation === 'streamRunEvents') {
        const stream = response as AsyncIterable<ClientRunEvent>
        track({ state: 'stream', status: 200 })
        async function* tracedStream() {
          let completed = false
          let failure = false
          try { yield* stream; completed = !signal?.aborted }
          catch (error) {
            failure = true
            const normalized = asAppError(error)
            track(traceError(normalized))
            throw normalized
          } finally {
            if (!failure) track({ state: completed ? 'complete' : 'cancelled' })
          }
        }
        return tracedStream() as ApiResponse<K>
      }
      track({ state: 'complete', status: spec.status ?? 200 })
      return decodeResponse(spec.response, structuredClone(response), operation, null, spec.status ?? 200) as ApiResponse<K>
    } catch (error) {
      if (signal?.aborted) { track({ state: 'cancelled' }); throw signal.reason }
      const normalized = asAppError(error)
      track(traceError(normalized))
      throw normalized
    }
  })
  return Object.assign(api, { dispose: store.dispose })
}
