import { ErrorCodeSchema, type Operation } from '../contract'
import { AppError, apiError, contractViolation, type AppErrorCode } from '../errors'

const clientErrors = new Set<AppErrorCode>(['OFFLINE', 'TIMEOUT', 'NETWORK', 'CONTRACT_VIOLATION', 'AUTH_FAILED'])

/** ASSUMPTION(A-019, Phase 4 diagnostics). Opt-in synthetic faults never run in live or production. */
export function mockFault(operation: Operation, search: string) {
  if (!import.meta.env.DEV) return
  const params = new URLSearchParams(search)
  if ((params.get('apiOperation') ?? 'listStudies') !== operation) return
  const code = params.get('apiError')
  if (code === 'CONTRACT_VIOLATION') throw contractViolation(operation, null, [{ field: 'items', issue: 'invalid_type' }])
  if (code && clientErrors.has(code as AppErrorCode)) throw AppError.client(code as 'OFFLINE' | 'TIMEOUT' | 'NETWORK' | 'AUTH_FAILED')
  const parsed = ErrorCodeSchema.safeParse(code)
  if (parsed.success) throw apiError(parsed.data, 'Development fault fixture.', [], parsed.data === 'RATE_LIMITED' ? 2 : null)
}
