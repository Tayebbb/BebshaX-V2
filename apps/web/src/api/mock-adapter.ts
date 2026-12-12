import { operations, type ApiRequest, type ApiResponse, type Operation, type OperationDefinition } from './contract/index.ts'
import { decodeRequest, delay, apiError } from './errors.ts'
import { bindApi, type OperationCall } from './interfaces.ts'
import { mockStore, type MockOptions } from './mock/store.ts'
import { studyMocks, sourceMocks } from './mock/studies.ts'
import { runMocks } from './mock/runs.ts'
import { aboutMocks, briefMocks, claimMocks, personaMocks } from './mock/reads.ts'

export type { MockOptions }

export function createMockAdapter(options: MockOptions = {}) {
  const store = mockStore(options)
  const attempts = new Map<string, number[]>()
  const handlers = {
    ...studyMocks(store), ...sourceMocks(store), ...runMocks(store), ...claimMocks(store),
    ...briefMocks(store), ...personaMocks(store), ...aboutMocks(store),
    getMe: async () => store.me(),
    getHealth: async () => ({ status: 'ok' as const }),
    getReadiness: async () => ({ status: 'ok' as const, db: true, persona_pack: true, migration_head: true }),
  } satisfies { [K in Operation]: OperationCall<K> }

  const api = bindApi(<K extends Operation>(operation: K) => async (request: ApiRequest<K>, signal?: AbortSignal) => {
    const spec: OperationDefinition = operations[operation]
    // ASSUMPTION(A-014, docs/DATA_AND_API Mock and replay). Delay is configurable for unit tests.
    await delay(options.latencyMs ?? (spec.method === 'GET' ? 160 : 260), signal)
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
    if (operation === 'streamRunEvents') return response
    return spec.response.parse(structuredClone(response)) as ApiResponse<K>
  })
  return Object.assign(api, { dispose: store.dispose })
}
