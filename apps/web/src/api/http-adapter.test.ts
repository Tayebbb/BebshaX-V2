import { describe, expect, it, vi } from 'vitest'
import { createHttpAdapter } from './http-adapter.ts'
import { parseApiConfig } from './config.ts'
import { RunEventSchema } from './contract/index.ts'

const root = 'https://api.example.test'
const run = { id: 'run_Test' } as const
const ev = (seq: number, type: string, payload: object) => ({
  schema_version: 1, id: `run_Test:${seq}`, seq, run_id: 'run_Test', ts: '2026-12-11T00:00:00.000Z',
  mode: 'LIVE', node: null, type, payload,
})
const frame = (event: ReturnType<typeof ev>) => `id: ${event.id}\r\ndata: ${JSON.stringify(event)}\r\n\r\n`

describe('HTTP adapter', () => {
  it('uses the documented paths, provider token, multipart and precondition headers', async () => {
    const transport = vi.fn<typeof fetch>().mockResolvedValue(new Response(null, { status: 204 }))
    const api = createHttpAdapter({ baseUrl: root, getToken: () => 'fresh-token', fetch: transport })
    await api.studies.deleteStudy({ path: { id: 'std_Test' }, headers: { 'If-Match': 4 } })
    const [url, init] = transport.mock.calls[0]
    expect(String(url)).toBe(root + '/v1/studies/std_Test')
    expect(init?.method).toBe('DELETE')
    expect(new Headers(init?.headers).get('If-Match')).toBe('4')
    expect(new Headers(init?.headers).get('Authorization')).toBe('Bearer fresh-token')
    transport.mockResolvedValueOnce(new Response(JSON.stringify({ error: {
      code: 'RATE_LIMITED', message: 'Retry later', details: [], request_id: 'test', retry_after_s: null,
    } }), { status: 429, headers: { 'Retry-After': '7' } }))
    await expect(api.evidence.createSource({ path: { id: 'std_Test' }, body: { kind: 'FILE', file: new File(['x'], 'source.txt') } }))
      .rejects.toMatchObject({ code: 'RATE_LIMITED', retryAfterSeconds: 7 })
    const [uploadUrl, upload] = transport.mock.calls[1]
    expect(String(uploadUrl)).toBe(root + '/v1/studies/std_Test/sources')
    expect(upload?.body).toBeInstanceOf(FormData)
    expect((upload!.body as FormData).get('file')).toMatchObject({ name: 'source.txt' })
    expect(new Headers(upload?.headers).has('Content-Type')).toBe(false)
  })

  it('resumes SSE with fresh credentials, skips duplicate sequences and preserves additive event types', async () => {
    vi.useFakeTimers()
    try {
      const added = ev(2, 'future.event', { summary: 'পরবর্তী ঘটনা' })
      const complete = ev(3, 'run.completed', { status: 'PUBLISHED' })
      function sse(parts: string[]) {
        return new Response(new ReadableStream<Uint8Array>({
          start(controller) {
            for (const part of parts) controller.enqueue(new TextEncoder().encode(part))
            controller.close()
          },
        }), { headers: { 'Content-Type': 'text/event-stream' } })
      }
      const transport = vi.fn<typeof fetch>()
        .mockImplementationOnce(async () => sse([': hb\r', '\n\r\n', frame(added)]))
        .mockImplementationOnce(async () => sse([frame(added), frame(complete)]))
      const getToken = vi.fn().mockResolvedValueOnce('first').mockResolvedValueOnce('second')
      const api = createHttpAdapter({ baseUrl: root, getToken, fetch: transport })
      const events = await api.runs.streamRunEvents({ path: run, query: { after_seq: 1 } })
      const consumed = (async () => {
        const seq = []
        for await (const item of events) seq.push(item)
        return seq
      })()
      await vi.runAllTimersAsync()
      expect(await consumed).toEqual([added, complete])
      const [url, request] = transport.mock.calls[1]
      expect(String(url)).toBe(root + '/v1/runs/run_Test/events?after_seq=2')
      expect(new Headers(request?.headers).get('Last-Event-ID')).toBe('run_Test:2')
      expect(new Headers(request?.headers).get('Authorization')).toBe('Bearer second')
    } finally { vi.useRealTimers() }
  })

  it('fails fast for invalid or absent configuration', () => {
    expect(() => parseApiConfig({})).toThrow(/VITE_API_MODE/)
    expect(() => parseApiConfig({ VITE_API_MODE: 'live' })).toThrow(/VITE_API_BASE_URL/)
    expect(() => parseApiConfig({ VITE_API_MODE: 'live', VITE_API_BASE_URL: root + '/v1' })).toThrow(/without/)
    expect(parseApiConfig({ VITE_API_MODE: 'live', VITE_API_BASE_URL: root + '/' })).toEqual({ mode: 'live', baseUrl: root })
    expect(parseApiConfig({ VITE_API_MODE: 'mock' })).toEqual({ mode: 'mock' })
  })
})

it('matches all checked-in v1 golden events and rejects malformed known payloads', () => {
  const fixtures = import.meta.glob<string>('../../../../contracts/fixtures/*.events.jsonl', { query: '?raw', import: 'default', eager: true })
  expect(Object.keys(fixtures)).toHaveLength(4)
  for (const fixture of Object.values(fixtures)) {
    const lines = fixture.trim().split(/\r?\n/)
    for (const line of lines) expect(RunEventSchema.safeParse(JSON.parse(line)).success, line).toBe(true)
  }
  expect(RunEventSchema.safeParse(ev(1, 'run.failed', { status: 'FAILED_POLICY' })).success).toBe(false)
})
