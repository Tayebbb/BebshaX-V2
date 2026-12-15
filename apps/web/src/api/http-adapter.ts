import {
  ClientRunEventSchema, ErrorEnvelopeSchema, SourceCreateSchema, operations, runEventSchemas, type RunEventType,
  type ApiRequest, type ApiResponse, type ClientRunEvent, type Operation, type OperationDefinition,
} from './contract/index.ts'
import { AppError, abortable, apiError, asAppError, contractViolation, decodeRequest, decodeResponse, delay, isOffline, retryDelay, shouldRetry } from './errors.ts'
import { traceError, traceRequest } from './diagnostics.ts'
import { createWritePolicy, type WorkspaceAccess } from './write-policy.ts'
import type { z } from 'zod'
import { bindApi } from './interfaces.ts'
import { fromWire, toWire, tokenUid, withLatestRuns } from './wire.ts'

export type TokenProvider = (signal?: AbortSignal, rejectedToken?: string) => string | null | Promise<string | null>
type HttpOptions = {
  baseUrl: string; getToken: TokenProvider; fetch?: typeof fetch; timeoutMs?: number; idleMs?: number
  getSessionSignal?: () => AbortSignal
  workspaceAccess?: WorkspaceAccess
}
type Parts = { path?: unknown; query?: unknown; body?: unknown; headers?: unknown }

function retryAfter(response: Response) {
  const header = response.headers.get('Retry-After')
  if (!header) return null
  const seconds = /^\d+$/.test(header) ? Number(header) : (Date.parse(header) - Date.now()) / 1000
  return Number.isFinite(seconds) ? Math.max(0, seconds) : null
}

const responseId = (response: Response) => response.headers.get('X-Request-ID')

function readJson(text: string, operation: Operation, requestId: string | null, status?: number): unknown {
  try { return JSON.parse(text) }
  catch { throw contractViolation(operation, requestId, [{ field: 'response', issue: 'invalid_json' }], status) }
}

async function responseError(response: Response, operation: Operation, signal: AbortSignal) {
  const id = responseId(response)
  const data = readJson(await abortable(response.text(), signal), operation, id, response.status)
  const error = decodeResponse(ErrorEnvelopeSchema, data, operation, id, response.status)
  const seconds = retryAfter(response)
  if (seconds !== null) error.error.retry_after_s = seconds
  return new AppError(response.status, error)
}

async function* frames(body: ReadableStream<Uint8Array>, idleMs: number, signal?: AbortSignal) {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  let data: string[] = []
  let id: string | undefined
  const abort = () => { void reader.cancel().catch(() => undefined) }
  signal?.addEventListener('abort', abort, { once: true })
  try {
    while (true) {
      signal?.throwIfAborted()
      const idle = new AbortController()
      const timer = setTimeout(() => idle.abort(AppError.client('TIMEOUT')), idleMs)
      let result: ReadableStreamReadResult<Uint8Array>
      try { result = await abortable(reader.read(), signal ? AbortSignal.any([idle.signal, signal]) : idle.signal) }
      finally { clearTimeout(timer) }
      const { done, value } = result
      if (done) return
      buffer += decoder.decode(value, { stream: true })
      let end = buffer.search(/[\r\n]/)
      while (end >= 0) {
        if (buffer[end] === '\r' && end + 1 === buffer.length) break
        const line = buffer.slice(0, end)
        const width = buffer[end] === '\r' && buffer[end + 1] === '\n' ? 2 : 1
        buffer = buffer.slice(end + width)
        if (!line) {
          if (data.length) yield { id, data: data.join('\n') }
          data = []
          id = undefined
        } else {
          const colon = line.indexOf(':')
          const field = colon < 0 ? line : line.slice(0, colon)
          const value = colon < 0 ? '' : line.slice(colon + 1).replace(/^ /, '')
          if (field === 'id') id = value
          if (field === 'data') data.push(value)
        }
        end = buffer.search(/[\r\n]/)
      }
    }
  } finally {
    signal?.removeEventListener('abort', abort)
    await reader.cancel().catch(() => undefined)
    reader.releaseLock()
  }
}

const terminalEvents = new Set(['run.completed', 'run.failed', 'run.cancelled'])

async function* resumeEvents(
  open: (after: number, lastId: string | undefined) => Promise<{ response: Response; track: ReturnType<typeof traceRequest> }>,
  runId: string,
  cursor: number,
  lastId: string | undefined,
  idleMs: number,
  signal?: AbortSignal,
): AsyncGenerator<ClientRunEvent> {
  let attempts = 0
  while (!signal?.aborted) {
    let track: ReturnType<typeof traceRequest> | undefined
    let requestId: string | null = null
    try {
      const opened = await open(cursor, lastId)
      const response = opened.response
      track = opened.track
      requestId = responseId(response)
      if (response.status === 204) return
      if (!response.body || !response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
        await response.body?.cancel()
        throw contractViolation('streamRunEvents', requestId, [{ field: 'content-type', issue: 'expected_event_stream' }], response.status)
      }
      for await (const frame of frames(response.body, idleMs, signal)) {
        const data = readJson(frame.data, 'streamRunEvents', requestId, response.status)
        const event = decodeResponse(ClientRunEventSchema, data, 'streamRunEvents', requestId, response.status)
        if (event.run_id !== runId || event.id !== frame.id) {
          throw contractViolation('streamRunEvents', requestId, [{ field: 'id', issue: 'event_identity_mismatch' }], response.status)
        }
        if (Object.hasOwn(runEventSchemas, event.type)) {
          const known = runEventSchemas[event.type as RunEventType].safeParse(event)
          if (!known.success) {
            // C-02 v1 readers allow additive fields and enum values. Reject missing or malformed fields.
            const issues = known.error.issues.filter(issue => {
              if (issue.code === 'unrecognized_keys') return false
              if (issue.code !== 'invalid_value') return true
              const value = issue.path.reduce<unknown>((item, key) => item && typeof item === 'object' ? Reflect.get(item, key) : undefined, event)
              return typeof value !== 'string'
            })
            if (issues.length) throw contractViolation('streamRunEvents', requestId, issues.map(issue => ({
              field: issue.path.join('.'), issue: issue.code,
            })), response.status)
          }
        }
        if (event.seq <= cursor) continue
        if (event.seq !== cursor + 1) throw apiError('UNAVAILABLE', 'Run event stream has a sequence gap.')
        cursor = event.seq
        lastId = event.id
        yield event
        // A terminal event must be yielded before the reader is closed.
        if (terminalEvents.has(event.type)) { track({ state: 'complete' }); return }
        attempts = 0
      }
      signal?.throwIfAborted()
      throw apiError('UNAVAILABLE', 'Run event stream ended before a terminal event.')
    } catch (error) {
      if (signal?.aborted) { track?.({ state: 'cancelled' }); return }
      const reason = error instanceof TypeError ? AppError.client(isOffline() ? 'OFFLINE' : 'NETWORK', requestId) : asAppError(error)
      track?.(traceError(reason))
      if (!shouldRetry(attempts, reason)) throw reason
      await delay(retryDelay(attempts++, reason), signal)
    }
  }
}

export function createHttpAdapter(options: HttpOptions) {
  const fetchRequest = options.fetch ?? globalThis.fetch.bind(globalThis)
  const writePolicy = createWritePolicy(options.workspaceAccess)
  const call = <K extends Operation>(operation: K) => async (request: ApiRequest<K>, requestSignal?: AbortSignal): Promise<ApiResponse<K>> => {
    const spec: OperationDefinition = operations[operation]
    const sessionSignal = spec.public ? undefined : options.getSessionSignal?.()
    const signal = requestSignal && sessionSignal ? AbortSignal.any([requestSignal, sessionSignal]) : requestSignal ?? sessionSignal
    signal?.throwIfAborted()
    const parts: Parts = request
    function validate<T extends z.ZodType>(schema: T, value: unknown) {
      try { return decodeRequest(schema, value) }
      catch (error) {
        const normalized = asAppError(error)
        traceRequest(operation)(traceError(normalized))
        throw normalized
      }
    }
    const path = spec.path ? validate(spec.path, parts.path) : {}
    const query = spec.query ? validate(spec.query, parts.query ?? {}) : {}
    const headerValues = spec.headers ? validate(spec.headers, parts.headers ?? {}) : {}
    const source = operation === 'createSource' ? validate(SourceCreateSchema, parts.body) : undefined
    const payload = source ?? (spec.body ? validate(spec.body, parts.body) : undefined)
    const route = spec.route.replace(/\{(\w+)\}/g, (_, name: string) => encodeURIComponent(String(path[name])))
    const url = new URL(options.baseUrl + route)
    for (const [name, value] of Object.entries(query)) {
      if (value !== undefined) url.searchParams.set(name, String(value))
    }
    const headers = new Headers({ Accept: spec.media ?? 'application/json' })
    for (const [name, value] of Object.entries(headerValues)) {
      if (value !== undefined) headers.set(name, String(value))
    }
    let body: BodyInit | undefined
    if (source?.kind === 'FILE') {
      const upload = new FormData()
      upload.set('file', source.file)
      body = upload
    } else if (payload !== undefined) {
      headers.set('Content-Type', 'application/json')
      body = JSON.stringify(toWire(operation, payload))
    }
    let usedToken: string | undefined
    // ASSUMPTION(A-018, planning/06 §5). Deadline spans auth, request and JSON reads.
    async function send<T>(target: URL, requestHeaders: Headers, consume: (response: Response, deadline: AbortSignal) => Promise<T>) {
      let track = traceRequest(operation)
      const controller = new AbortController()
      const deadline = signal ? AbortSignal.any([signal, controller.signal]) : controller.signal
      const timeout = setTimeout(() => controller.abort(AppError.client('TIMEOUT')), options.timeoutMs ?? 15_000)
      let requestId: string | null = null
      try {
        if (isOffline()) throw AppError.client('OFFLINE')
        if (spec.method !== 'GET') writePolicy.requireWritable(path)
        async function token(rejectedToken?: string) {
          const value = await abortable(Promise.resolve(options.getToken(deadline, rejectedToken)), deadline)
          if (!value) throw apiError('UNAUTHENTICATED', 'A Firebase ID token is required.')
          return value
        }
        async function request(bearer?: string) {
          const request = new Headers(requestHeaders)
          usedToken = bearer
          if (bearer) request.set('Authorization', `Bearer ${bearer}`)
          try { return await abortable(fetchRequest(target, { method: spec.method, signal: deadline, headers: request, body }), deadline) }
          catch {
            deadline.throwIfAborted()
            throw AppError.client(isOffline() ? 'OFFLINE' : 'NETWORK')
          }
        }
        const bearer = spec.public ? undefined : await token()
        let response = await request(bearer)
        if (bearer && response.status === 401) {
          requestId = responseId(response)
          const rejected = await responseError(response, operation, deadline)
          track(traceError(rejected))
          track = traceRequest(operation)
          response = await request(await token(bearer))
        }
        requestId = responseId(response)
        if (!response.ok) throw await responseError(response, operation, deadline)
        if (response.status !== (spec.status ?? 200) && !(spec.media === 'text/event-stream' && response.status === 204)) {
          void response.body?.cancel().catch(() => undefined)
          throw contractViolation(operation, requestId, [{ field: 'status', issue: 'unexpected_status' }], response.status)
        }
        const result = await consume(response, deadline)
        track({ state: spec.media === 'text/event-stream' && response.status === 200 ? 'stream' : 'complete',
          status: response.status, requestId: requestId ?? undefined, code: undefined })
        return { result, track }
      } catch (error) {
        if (signal?.aborted) { track({ state: 'cancelled' }); throw signal.reason }
        const normalized = asAppError(error)
        track({ ...traceError(normalized), requestId: normalized.requestId ?? requestId ?? undefined })
        throw normalized
      } finally {
        clearTimeout(timeout)
      }
    }

    if (operation === 'streamRunEvents') {
      const runId = String(path.id)
      const lastId = headers.get('Last-Event-ID') ?? undefined
      if (lastId && !lastId.startsWith(runId + ':')) {
        throw apiError('VALIDATION_FAILED', 'Last-Event-ID belongs to another Run.')
      }
      const cursor = lastId ? Number(lastId.split(':')[1]) : Number(query.after_seq ?? 0)
      return resumeEvents(async (after, id) => {
        const target = new URL(url)
        const resumeHeaders = new Headers(headers)
        target.searchParams.set('after_seq', String(after))
        if (id) resumeHeaders.set('Last-Event-ID', id)
        const opened = await send(target, resumeHeaders, async response => response)
        return { response: opened.result, track: opened.track }
      }, runId, cursor, lastId, options.idleMs ?? 45_000, signal) as ApiResponse<K>
    }

    const scope = writePolicy.scope()
    if (operation === 'approveRun' || operation === 'cancelRun') {
      // The service requires the Run's current version here. The plan itself is still guarded by plan_version.
      writePolicy.requireWritable(path)
      const current = await call('getRun')({ path: { id: path.id } } as ApiRequest<'getRun'>, signal)
      headers.set('If-Match', String(current.version))
    }
    const { result } = await send(url, headers, async (response, deadline) => {
      const id = responseId(response)
      if (spec.status === 204) return decodeResponse(spec.response, undefined, operation, id, response.status)
      const text = await abortable(response.text(), deadline)
      const data = spec.media === 'text/markdown' ? text : fromWire(operation, readJson(text, operation, id, response.status), tokenUid(usedToken))
      const complete = operation !== 'listStudies' ? data : await withLatestRuns(data, async studyId => {
        const runs = await call('listRuns')({ path: { id: studyId }, query: { limit: 1 } } as ApiRequest<'listRuns'>, deadline)
        return runs.items[0] ?? null
      })
      return decodeResponse(spec.response, complete, operation, id, response.status)
    })
    writePolicy.observe(result, scope)
    return result as ApiResponse<K>
  }
  return bindApi(call)
}
