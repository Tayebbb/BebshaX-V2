import { http, HttpResponse } from 'msw'
import { operations, type ClientRunEvent, type Operation, type OperationDefinition } from './contract/index.ts'
import { apiError, asAppError } from './errors.ts'
import type { Api } from './interfaces.ts'

const escapeRegex = (path: string) => path.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

function routePattern(route: string) {
  return route.split(/(\{\w+\})/).map(part =>
    part.startsWith('{') ? `(?<${part.slice(1, -1)}>[^/:]+)` : escapeRegex(part),
  ).join('')
}

function fromWire(schema: OperationDefinition['query'], take: (key: string) => string | null) {
  return Object.fromEntries(Object.entries(schema?.shape ?? {}).flatMap(([key, field]) => {
    const value = take(key)
    if (value === null) return []
    const acceptsString = (field as { safeParse(value: unknown): { success: boolean } }).safeParse(value).success
    return [[key, !acceptsString && /^-?\d+(?:\.\d+)?$/.test(value) ? Number(value) : value]]
  }))
}

function eventsResponse(events: AsyncIterable<ClientRunEvent>, headers: Headers, cancel: AbortController) {
  const iterator = events[Symbol.asyncIterator]()
  const encoder = new TextEncoder()
  return new HttpResponse(new ReadableStream({
    async pull(output) {
      try {
        const result = await iterator.next()
        if (result.done) output.close()
        else output.enqueue(encoder.encode(`id: ${result.value.id}\ndata: ${JSON.stringify(result.value)}\n\n`))
      } catch (reason) {
        output.error(reason)
      }
    },
    async cancel() {
      cancel.abort()
      await iterator.return?.()
    },
  }), { headers })
}

/** Compile one wire handler per registered operation and reuse the same fixtures through the public Api interface. */
export function contractHandlers(baseUrl: string, api: Api, bearer: string, onRequest?: (operation: Operation) => void) {
  const dispatch = { ...api.auth, ...api.studies, ...api.evidence, ...api.plans, ...api.runs, ...api.personas, ...api.briefs, ...api.about, ...api.operations }
  return (Object.keys(operations) as Operation[]).map(operation => {
    const spec: OperationDefinition = operations[operation]
    const pattern = new RegExp(`^${escapeRegex(baseUrl)}${routePattern(spec.route)}$`)
    const method = spec.method === 'GET' ? http.get : spec.method === 'POST' ? http.post : spec.method === 'PATCH' ? http.patch : http.delete

    return method(pattern, async ({ request }) => {
      onRequest?.(operation)
      try {
        if (!spec.public && request.headers.get('authorization') !== `Bearer ${bearer}`) {
          throw apiError('UNAUTHENTICATED', 'The fixture requires a bearer token.')
        }
        const url = new URL(request.url)
        const entries = pattern.exec(url.origin + url.pathname)?.groups ?? {}
        const path = Object.fromEntries(Object.entries(entries).map(([key, value]) => [key, decodeURIComponent(value)]))
        const query = fromWire(spec.query, name => url.searchParams.get(name))
        const headers = fromWire(spec.headers, name => request.headers.get(name))
        let body: unknown
        if (spec.body) {
          if (operation === 'createSource' && request.headers.get('content-type')?.startsWith('multipart/form-data')) {
            body = { kind: 'FILE', file: (await request.formData()).get('file') }
          } else {
            body = await request.json().catch(() => { throw apiError('VALIDATION_FAILED', 'Request body must be JSON.') })
          }
        }
        const cancel = new AbortController()
        const signal = AbortSignal.any([request.signal, cancel.signal])
        // Dynamic registry dispatch. The fixture adapter validates all decoded parts with the operation's schemas.
        const data = await dispatch[operation]({ path, query, headers, body } as never, signal)
        const responseHeaders = new Headers({ 'X-Request-ID': crypto.randomUUID() })
        if (spec.media) responseHeaders.set('Content-Type', `${spec.media}; charset=utf-8`)
        if (spec.media === 'text/event-stream') return eventsResponse(data as AsyncIterable<ClientRunEvent>, responseHeaders, cancel)
        if (spec.media === 'text/markdown') return new HttpResponse(data as string, { headers: responseHeaders })
        if (spec.status === 204) return new HttpResponse(null, { status: 204, headers: responseHeaders })
        return HttpResponse.json(data as Record<string, unknown>, { status: spec.status ?? 200, headers: responseHeaders })
      } catch (reason) {
        const error = asAppError(reason)
        return HttpResponse.json(error.envelope, { status: error.status || 500, headers: { 'X-Request-ID': error.requestId ?? '' } })
      }
    })
  })
}
