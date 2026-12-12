import type { Operation } from './contract/operations'
import type { AppError } from './errors'

export type RequestTrace = {
  id: number
  operation: Operation
  startedAt: number
  elapsed?: number
  state: 'pending' | 'complete' | 'failed' | 'cancelled' | 'stream'
  status?: number
  requestId?: string
  code?: AppError['code']
  issues?: { field: string; issue: string }[]
}

const limit = 30
let sequence = 0
let entries: RequestTrace[] = []
const listeners = new Set<() => void>()

function publish(next: RequestTrace[]) {
  entries = next
  for (const listener of listeners) listener()
}

export const diagnostics = {
  subscribe(listener: () => void) {
    listeners.add(listener)
    return () => { listeners.delete(listener) }
  },
  snapshot: () => entries,
  clear() { publish([]) },
}

// ASSUMPTION(A-019, Phase 4 diagnostics). Record minimal metadata in development only.
export function traceRequest(operation: Operation) {
  if (!import.meta.env.DEV) return (_update: Partial<RequestTrace>) => {}
  const id = ++sequence
  const startedAt = Date.now()
  const row: RequestTrace = { id, operation, startedAt, state: 'pending' }
  publish([row, ...entries].slice(0, limit))
  return (update: Partial<RequestTrace>) => publish(entries.map(row => row.id === id
    ? { ...row, ...update, elapsed: Date.now() - startedAt } : row))
}

export function traceError(error: AppError): Partial<RequestTrace> {
  return {
    state: 'failed', status: error.status || undefined, requestId: error.requestId ?? undefined,
    code: error.code, issues: error.code === 'CONTRACT_VIOLATION' || error.code === 'VALIDATION_FAILED'
      ? error.details.map(({ field, issue }) => ({ field, issue })) : undefined,
  }
}
