import type { MockOptions } from './mock-adapter.ts'
import type { TokenProvider } from './http-adapter.ts'
import type { WorkspaceAccess } from './write-policy.ts'

/**
 * Starts the download of the API adapter as early as the browser allows.
 *
 * The adapter is a separate chunk because the landing page never calls the
 * API. On the app screens that chunk is on the critical path: the route
 * cannot ask for anything until the adapter has arrived, and the adapter
 * cannot start downloading until the entry chunk has been parsed and run.
 *
 * On a throttled processor the entry chunk took about four hundred
 * milliseconds to parse and evaluate. That time was spent with the adapter
 * still not requested, and the adapter then took another half second to
 * arrive. The route was therefore waiting about a second for a chunk that
 * could have been travelling in parallel with the entry chunk.
 *
 * The entry point imports this module for its side effect, so the import of
 * the adapter starts when the entry chunk's first statement runs. The promise
 * is kept and shared, so the runtime's own prefetch reuses the same download
 * rather than starting a second one.
 */
type Adapters = {
  createMockAdapter: (options?: MockOptions) => unknown
  createHttpAdapter: (options: {
    baseUrl: string; getToken: TokenProvider; getSessionSignal?: () => AbortSignal
    workspaceAccess?: WorkspaceAccess
  }) => unknown
}

let pending: Promise<Adapters> | undefined

/**
 * The adapter module, downloaded once and shared.
 */
export function loadAdapters(): Promise<Adapters> {
  pending ??= import('./adapters.ts') as Promise<Adapters>
  return pending
}

/**
 * The adapter for the configured mode.
 *
 * Only the adapter that matches the mode is built. The other one is
 * downloaded with it but never run, so it costs nothing at run time.
 */
export async function loadAdapter(mode: 'mock' | 'live') {
  const adapters = await loadAdapters()
  if (mode === 'mock') return { createMockAdapter: adapters.createMockAdapter, createHttpAdapter: undefined }
  return { createMockAdapter: undefined, createHttpAdapter: adapters.createHttpAdapter }
}
