import {
  ClientRunEventSchema, ErrorEnvelopeSchema, SourceCreateSchema, operations,
  type ApiRequest, type ApiResponse, type ClientRunEvent, type Operation, type OperationDefinition,
} from './contract/index.ts'
import { ApiError, apiError, decodeRequest, delay, retryDelay, shouldRetry } from './errors.ts'
import { bindApi } from './interfaces.ts'

export type TokenProvider = (signal?: AbortSignal) => string | null | Promise<string | null>
type HttpOptions = { baseUrl: string; getToken: TokenProvider; fetch?: typeof fetch }
type Parts = { path?: unknown; query?: unknown; body?: unknown; headers?: unknown }

function retryAfter(response: Response) {
  const header = response.headers.get('Retry-After')
  if (!header) return null
  const seconds = /^\d+$/.test(header) ? Number(header) : (Date.parse(header) - Date.now()) / 1000
  return Number.isFinite(seconds) ? Math.max(0, seconds) : null
}

async function responseError(response: Response) {
  const error = ErrorEnvelopeSchema.safeParse(await response.json().catch(() => null))
  const seconds = retryAfter(response)
  if (error.success) {
    if (seconds !== null) error.data.error.retry_after_s = seconds
    return new ApiError(response.status, error.data)
  }
  const code = response.status === 401 ? 'UNAUTHENTICATED'
    : response.status === 429 ? 'RATE_LIMITED' : response.status >= 500 ? 'UNAVAILABLE' : 'INTERNAL'
  const fallback = apiError(code, `HTTP ${response.status} returned no valid error envelope.`, [], seconds)
  return new ApiError(response.status, fallback.envelope)
}

async function* frames(body: ReadableStream<Uint8Array>, signal?: AbortSignal) {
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
      const { done, value } = await reader.read()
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
  open: (after: number, lastId: string | undefined) => Promise<Response>,
  runId: string,
  cursor: number,
  lastId: string | undefined,
  signal?: AbortSignal,
): AsyncGenerator<ClientRunEvent> {
  let attempts = 0
  while (!signal?.aborted) {
    try {
      const response = await open(cursor, lastId)
      if (response.status === 204) return
      if (!response.body || !response.headers.get('Content-Type')?.startsWith('text/event-stream')) {
        throw new Error('Expected a Run event stream.')
      }
      for await (const frame of frames(response.body, signal)) {
        const event = ClientRunEventSchema.parse(JSON.parse(frame.data))
        if (event.run_id !== runId || event.id !== frame.id) throw new Error('SSE event identity does not match the Run.')
        if (event.seq <= cursor) continue
        if (event.seq !== cursor + 1) throw apiError('UNAVAILABLE', 'Run event stream has a sequence gap.')
        cursor = event.seq
        lastId = event.id
        yield event
        // A terminal event must be yielded before the reader is closed.
        if (terminalEvents.has(event.type)) return
        attempts = 0
      }
      signal?.throwIfAborted()
      throw apiError('UNAVAILABLE', 'Run event stream ended before a terminal event.')
    } catch (error) {
      if (signal?.aborted) return
      const reason = error instanceof TypeError ? apiError('UNAVAILABLE', 'Run event connection was interrupted.') : error
      if (!shouldRetry(attempts, reason)) throw reason
      await delay(retryDelay(attempts++, reason), signal)
    }
  }
}

export function createHttpAdapter(options: HttpOptions) {
  const fetchRequest = options.fetch ?? globalThis.fetch.bind(globalThis)
  return bindApi(<K extends Operation>(operation: K) => async (request: ApiRequest<K>, signal?: AbortSignal) => {
    const spec: OperationDefinition = operations[operation]
    const parts: Parts = request
    const path = spec.path ? decodeRequest(spec.path, parts.path) : {}
    const query = spec.query ? decodeRequest(spec.query, parts.query ?? {}) : {}
    const headerValues = spec.headers ? decodeRequest(spec.headers, parts.headers ?? {}) : {}
    const source = operation === 'createSource' ? decodeRequest(SourceCreateSchema, parts.body) : undefined
    const payload = source ?? (spec.body ? decodeRequest(spec.body, parts.body) : undefined)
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
      body = JSON.stringify(payload)
    }
    async function send(target: URL, requestHeaders: Headers) {
      if (!spec.public) {
        const token = await options.getToken(signal)
        if (!token) throw apiError('UNAUTHENTICATED', 'A Firebase ID token is required.')
        requestHeaders.set('Authorization', `Bearer ${token}`)
      }
      let response: Response
      try {
        response = await fetchRequest(target, { method: spec.method, signal, headers: requestHeaders, body })
      } catch {
        signal?.throwIfAborted()
        throw apiError('UNAVAILABLE', 'Could not reach the API.')
      }
      if (!response.ok) throw await responseError(response)
      return response
    }

    if (operation === 'streamRunEvents') {
      const runId = String(path.id)
      const lastId = headers.get('Last-Event-ID') ?? undefined
      if (lastId && !lastId.startsWith(runId + ':')) {
        throw apiError('VALIDATION_FAILED', 'Last-Event-ID belongs to another Run.')
      }
      const cursor = lastId ? Number(lastId.split(':')[1]) : Number(query.after_seq ?? 0)
      return resumeEvents((after, id) => {
        const target = new URL(url)
        const resumeHeaders = new Headers(headers)
        target.searchParams.set('after_seq', String(after))
        if (id) resumeHeaders.set('Last-Event-ID', id)
        return send(target, resumeHeaders)
      }, runId, cursor, lastId, signal) as ApiResponse<K>
    }

    const response = await send(url, headers)
    const data: unknown = spec.status === 204 ? undefined : spec.media === 'text/markdown' ? await response.text() : await response.json()
    return spec.response.parse(data) as ApiResponse<K>
  })
}
