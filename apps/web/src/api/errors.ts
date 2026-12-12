import type { z } from 'zod'
import type { ErrorCode, ErrorDetail, ErrorEnvelope } from './contract/common.ts'

export const errorStatus: Record<ErrorCode, number> = {
  UNAUTHENTICATED: 401, NOT_FOUND: 404, READ_ONLY_WORKSPACE: 403, VERSION_CONFLICT: 409, INVALID_STATE: 409,
  ACTIVE_RUN_EXISTS: 409, PAYLOAD_TOO_LARGE: 413, VALIDATION_FAILED: 422, POLICY_REFUSED: 422,
  SOURCE_FETCH_BLOCKED: 422, RATE_LIMITED: 429, INTERNAL: 500, UNAVAILABLE: 503,
}

export class ApiError extends Error {
  readonly status: number
  readonly envelope: ErrorEnvelope

  constructor(status: number, envelope: ErrorEnvelope) {
    super(envelope.error.message)
    this.name = 'ApiError'
    this.status = status
    this.envelope = envelope
  }

  get code() { return this.envelope.error.code }
  get retryAfterSeconds() { return this.envelope.error.retry_after_s }
}

export function apiError(code: ErrorCode, message: string, details: ErrorDetail[] = [], retryAfterSeconds: number | null = null) {
  return new ApiError(errorStatus[code], {
    error: { code, message, details, request_id: globalThis.crypto.randomUUID(), retry_after_s: retryAfterSeconds },
  })
}

export function decodeRequest<T extends z.ZodType>(schema: T, value: unknown): z.output<T> {
  const decoded = schema.safeParse(value)
  if (decoded.success) return decoded.data
  throw apiError('VALIDATION_FAILED', 'Request validation failed.', decoded.error.issues.map(issue => ({
    field: issue.path.join('.') || 'request', issue: issue.code, message: issue.message,
  })))
}

export const shouldRetry = (failureCount: number, error: unknown) =>
  failureCount < 3 && error instanceof ApiError && (error.status === 429 || error.status >= 500)

export const retryDelay = (attempt: number, error: unknown) =>
  Math.max(Math.min(1000 * 2 ** attempt, 8000), (error instanceof ApiError ? error.retryAfterSeconds ?? 0 : 0) * 1000)

export function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) { reject(signal.reason); return }
    const timer = setTimeout(() => {
      signal?.removeEventListener('abort', abort)
      resolve()
    }, ms)
    function abort() {
      clearTimeout(timer)
      reject(signal?.reason)
    }
    signal?.addEventListener('abort', abort, { once: true })
  })
}
