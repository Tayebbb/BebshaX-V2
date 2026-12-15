import type { z } from 'zod'
import type { ErrorCode, ErrorDetail, ErrorEnvelope } from './contract/common.ts'

export const errorStatus: Record<ErrorCode, number> = {
  UNAUTHENTICATED: 401, NOT_FOUND: 404, READ_ONLY_WORKSPACE: 403, VERSION_CONFLICT: 409, INVALID_STATE: 409,
  ACTIVE_RUN_EXISTS: 409, PAYLOAD_TOO_LARGE: 413, VALIDATION_FAILED: 422, POLICY_REFUSED: 422,
  SOURCE_FETCH_BLOCKED: 422, RATE_LIMITED: 429, INTERNAL: 500, UNAVAILABLE: 503,
}

export type ClientErrorCode = 'TIMEOUT' | 'OFFLINE' | 'NETWORK' | 'CONTRACT_VIOLATION' | 'AUTH_FAILED'
export type AppErrorCode = ErrorCode | ClientErrorCode

export class AppError extends Error {
  readonly status: number
  readonly envelope: ErrorEnvelope

  private readonly clientCode: ClientErrorCode | undefined

  constructor(status: number, envelope: ErrorEnvelope, clientCode?: ClientErrorCode) {
    super(envelope.error.message)
    this.name = 'AppError'
    this.status = status
    this.envelope = envelope
    this.clientCode = clientCode
  }

  get code(): AppErrorCode { return this.clientCode ?? this.envelope.error.code }
  get requestId() { return this.envelope.error.request_id || null }
  get details() { return this.envelope.error.details }
  get retryAfterSeconds() { return this.envelope.error.retry_after_s }

  static client(code: ClientErrorCode, requestId: string | null = null, details: ErrorDetail[] = [], status = 0) {
    return new AppError(status, {
      error: { code: 'INTERNAL', message: code, details, request_id: requestId ?? '', retry_after_s: null },
    }, code)
  }
}

export { AppError as ApiError }

export function apiError(code: ErrorCode, message: string, details: ErrorDetail[] = [], retryAfterSeconds: number | null = null) {
  return new AppError(errorStatus[code], {
    error: { code, message, details, request_id: globalThis.crypto.randomUUID(), retry_after_s: retryAfterSeconds },
  })
}

export function contractViolation(operation: string, requestId: string | null, issues: ErrorDetail[], status = 0) {
  // Schema paths and issue codes support diagnosis without exposing the rejected payload.
  console.error('API contract violation', { operation, requestId, issues: issues.map(({ field, issue }) => ({ field, issue })) })
  return AppError.client('CONTRACT_VIOLATION', requestId, issues, status)
}

export function decodeResponse<T extends z.ZodType>(schema: T, data: unknown, operation: string, requestId: string | null, status?: number): z.output<T> {
  const decoded = schema.safeParse(data)
  if (decoded.success) return decoded.data
  throw contractViolation(operation, requestId, decoded.error.issues.map(issue => ({
    field: issue.path.join('.') || 'response', issue: issue.code,
  })), status)
}

export const isOffline = () => typeof navigator !== 'undefined' && navigator.onLine === false

export function asAppError(error: unknown): AppError {
  if (error instanceof AppError) return error
  if (error instanceof Error && error.name === 'TimeoutError') return AppError.client('TIMEOUT')
  if (isOffline()) return AppError.client('OFFLINE')
  return apiError('INTERNAL', 'Operation failed.')
}

export const canRetry = (error: unknown) => error instanceof AppError && error.code !== 'CONTRACT_VIOLATION' &&
  (['TIMEOUT', 'NETWORK', 'OFFLINE'].includes(error.code) || error.status === 429 || error.status >= 500)

export function decodeRequest<T extends z.ZodType>(schema: T, value: unknown): z.output<T> {
  const decoded = schema.safeParse(value)
  if (decoded.success) return decoded.data
  throw apiError('VALIDATION_FAILED', 'Request validation failed.', decoded.error.issues.map(issue => ({
    field: issue.path.join('.') || 'request', issue: issue.code, message: issue.message,
  })))
}

export const shouldRetry = (failureCount: number, error: unknown) =>
  failureCount < 3 && !isOffline() && canRetry(error)

export const retryDelay = (attempt: number, error: unknown) =>
  Math.max(Math.min(1000 * 2 ** attempt, 8000), (error instanceof AppError ? error.retryAfterSeconds ?? 0 : 0) * 1000)

export function delay(ms: number, signal?: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    if (signal?.aborted) { reject(signal.reason); return }
    // A short wait is a yield, not a measurement.
    //
    // A timer of ten milliseconds is not ten milliseconds on a busy page. The
    // browser rounds the deadline up to the next tick, and on a throttled
    // processor with the main thread still working through the entry chunk a
    // timer of that length fired eighty-nine milliseconds later. The mock's
    // read delay stood in for a server round trip, and a round trip of that
    // length was being paid four times over on the brief's critical path.
    //
    // A message channel yields to the event loop, so the browser can paint a
    // loading state, and it is not rounded to a timer deadline. Waits long
    // enough for the duration to be the point keep the timer.
    if (ms < 25) {
      const channel = new MessageChannel()
      channel.port1.onmessage = () => { channel.port1.close(); resolve() }
      channel.port2.postMessage(null)
      return
    }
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

export async function abortable<T>(work: Promise<T>, signal: AbortSignal): Promise<T> {
  let abort!: () => void
  const stopped = new Promise<never>((_, reject) => {
    abort = () => reject(signal.reason)
    if (signal.aborted) abort()
    else signal.addEventListener('abort', abort, { once: true })
  })
  try { return await Promise.race([work, stopped]) }
  finally { signal.removeEventListener('abort', abort) }
}
