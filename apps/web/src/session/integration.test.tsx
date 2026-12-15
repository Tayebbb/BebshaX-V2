import { renderToStaticMarkup } from 'react-dom/server'
import { expect, it, vi } from 'vitest'
import { createTokenProvider } from './token'
import { canWriteWorkspace, roleFromSession } from './permissions'
import { createHttpAdapter } from '../api/http-adapter'
import { createMockAdapter } from '../api/mock-adapter'
import { progressAnchor, applyProgress } from '../api/progress'
import { SessionContext, type Session } from './context'
import { I18nContext } from '../contexts'
import { createTranslator, loadBangla } from '../i18n'
import { RequestFailure, RequireWorkspaceWrite } from '../components/integration'
import { diagnostics } from '../api/diagnostics'
import type { Run } from '../api/contract'

const ws = 'ws_Demo' as const
const personal = { id: 'std_PersonalEN' } as const
const headers = () => ({ 'Idempotency-Key': crypto.randomUUID() })
const root = 'https://api.example.test'

it('uses validated workspace authorization for Judge UI and keeps scoped API denial', async () => {
  const adapter = createMockAdapter({ getRole: () => 'judge', latencyMs: 0 })
  try {
    const me = await adapter.auth.getMe({})
    expect(roleFromSession(me)).toBe('judge')
    expect(canWriteWorkspace(me, ws)).toBe(false)
    const session: Session = {
      mode: 'mock', status: 'ready', me, workspace: me.workspaces[0],
      canWrite: id => canWriteWorkspace(me, id ?? ws),
      selectWorkspace: vi.fn(), signIn: vi.fn(), signOut: vi.fn(), retry: vi.fn(),
    }
    const html = renderToStaticMarkup(<I18nContext.Provider value={{ language: 'en', setLanguage: vi.fn(), t: createTranslator('en') }}>
      <SessionContext.Provider value={session}>
        <RequireWorkspaceWrite workspaceId={ws}><button>Write control</button></RequireWorkspaceWrite>
      </SessionContext.Provider>
    </I18nContext.Provider>)
    expect(html).toContain('Read-only workspace')
    expect(html).not.toContain('Write control')
    await expect(adapter.runs.cancelRun({ path: { id: 'run_DemoPlanBN' }, headers: headers() })).rejects
      .toMatchObject({ code: 'READ_ONLY_WORKSPACE', status: 403 })
    await expect(adapter.runs.cancelRun({ path: { id: 'run_PersonalEN' }, headers: headers() })).rejects
      .toMatchObject({ code: 'NOT_FOUND', status: 404 })
  } finally { adapter.dispose() }
})

it('blocks live writes to a known Demo resource and lets the API scope unknown resources', async () => {
  const mock = createMockAdapter({ getRole: () => 'judge', latencyMs: 0 })
  try {
    const known = { id: 'run_DemoPlanBN' } as const
    const run = await mock.runs.getRun({ path: known })
    const me = await mock.auth.getMe({})
    const fetch = vi.fn<typeof globalThis.fetch>()
      .mockImplementationOnce(async () => Response.json(run))
      .mockImplementationOnce(async () => Response.json({
        error: { code: 'NOT_FOUND', message: 'Missing', details: [], request_id: 'scoped', retry_after_s: null },
      }, { status: 404 }))
    const api = createHttpAdapter({ baseUrl: root, getToken: () => 'judge-token', fetch, workspaceAccess: () => ({ scope: 'judge', me }) })
    await api.runs.getRun({ path: known })
    await expect(api.runs.cancelRun({ path: known, headers: headers() })).rejects.toMatchObject({ code: 'READ_ONLY_WORKSPACE' })
    expect(fetch).toHaveBeenCalledTimes(1)
    await expect(api.runs.cancelRun({ path: { id: 'run_PersonalEN' }, headers: headers() })).rejects.toMatchObject({
      code: 'NOT_FOUND', requestId: 'scoped',
    })
    expect(fetch).toHaveBeenCalledTimes(2)
  } finally { mock.dispose() }
})

it('refreshes a rejected bearer once across concurrent requests and keeps mutation idempotency headers', async () => {
  let currentToken = 'expired-token'
  const getIdToken = vi.fn(async (force?: boolean) => {
    if (force) {
      await Promise.resolve()
      currentToken = 'refreshed-token'
    }
    return currentToken
  })
  let current = { uid: 'founder', getIdToken }
  const getToken = createTokenProvider(() => current)
  const sent: Headers[] = []
  const prototype = createMockAdapter({ latencyMs: 0 })
  try {
    const output = await prototype.runs.getRun({ path: { id: 'run_PersonalEN' } })
    const transport = vi.fn<typeof fetch>(async (_, init) => {
      const sentHeader = new Headers(init?.headers)
      sent.push(sentHeader)
      return sentHeader.get('Authorization') === 'Bearer expired-token'
        ? Response.json({ error: { code: 'UNAUTHENTICATED', message: 'expired', request_id: 'expired', details: [], retry_after_s: null } }, { status: 401 })
        : Response.json(output, { status: 201 })
    })
    const api = createHttpAdapter({ baseUrl: root, getToken, fetch: transport })
    const path = { id: output.id }
    const first = headers()
    const second = headers()
    await Promise.all([api.runs.replayRun({ path, headers: first }), api.runs.replayRun({ path, headers: second })])
    expect(getIdToken.mock.calls.filter(([force]) => force)).toHaveLength(1)
    expect(sent.map(item => item.get('Idempotency-Key'))).toEqual([
      first['Idempotency-Key'], second['Idempotency-Key'], first['Idempotency-Key'], second['Idempotency-Key'],
    ])
    current = { uid: 'another', getIdToken: vi.fn(async () => 'another-token') }
    expect(await getToken(undefined, 'expired-token')).toBeNull()
    expect(current.getIdToken).not.toHaveBeenCalled()
  } finally { prototype.dispose() }
})

it('uses the restored snapshot cursor after a reload and never restarts the Run', async () => {
  const values = new Map<string, string>()
  const storage = { getItem: (key: string) => values.get(key) ?? null, setItem: (key: string, value: string) => { values.set(key, value) } }
  let adapter = createMockAdapter({ storage, latencyMs: 0, stageMs: 150 })
  try {
    const first = await adapter.runs.createRun({ path: personal, body: {}, headers: headers() })
    const path = { id: first.id }
    await expect.poll(async () => (await adapter.runs.getRun({ path })).status).toBe('AWAITING_APPROVAL')
    const ready = await adapter.runs.getRun({ path })
    await adapter.plans.approveRun({ path, headers: headers(), body: { plan: ready.plan!, plan_version: ready.plan_version } })
    await expect.poll(async () => (await adapter.runs.getRun({ path })).status).toBe('RUNNING')
    const before = await adapter.runs.getRun({ path })
    adapter.dispose()
    adapter = createMockAdapter({ storage, latencyMs: 0, stageMs: 25 })
    const snapshot = await adapter.runs.getRun({ path })
    expect(snapshot.id).toBe(first.id)
    expect(snapshot.last_seq).toBeGreaterThanOrEqual(before.last_seq)
    const after_seq = progressAnchor(snapshot)
    const events = []
    for await (const event of await adapter.runs.streamRunEvents({ path, query: { after_seq } })) events.push(event)
    expect(events.map(event => event.seq)).toEqual(events.map((_, index) => snapshot.last_seq + index + 1))
    expect(events.at(-1)?.type).toBe('run.completed')
    expect(events.some(event => event.payload.to === 'PLANNING')).toBe(false)
    expect(applyProgress(snapshot, [...events, ...events]).run.status).toBe('PUBLISHED')
    const original = await adapter.runs.getRun({ path })
    adapter.dispose()
    adapter = createMockAdapter({ storage, latencyMs: 0 })
    expect(await adapter.runs.getRun({ path })).toEqual(original)
    expect((await adapter.briefs.getBrief({ path })).run_id).toBe(first.id)
    expect(progressAnchor(original)).toBeUndefined()
  } finally { adapter.dispose() }
})

it('rejects malformed response data, logs only issue metadata, and renders a Bangla error', async () => {
  const log = vi.spyOn(console, 'error').mockImplementation(() => {})
  try {
    const api = createHttpAdapter({
      baseUrl: root, getToken: () => 'sensitive-token',
      fetch: async () => Response.json({ items: [{ title: 'secret unvalidated data' }] }, { headers: { 'X-Request-ID': 'trace-test' } }),
    })
    const result = await api.studies.listStudies({ path: { ws } }).catch((error: unknown) => error)
    expect(result).toMatchObject({ code: 'CONTRACT_VIOLATION', requestId: 'trace-test' })
    expect(log).toHaveBeenCalledWith('API contract violation', expect.objectContaining({ requestId: 'trace-test' }))
    expect(JSON.stringify(log.mock.calls)).not.toMatch(/secret unvalidated data|sensitive-token/)
    expect(diagnostics.snapshot()[0]).toMatchObject({
      operation: 'listStudies', code: 'CONTRACT_VIOLATION', requestId: 'trace-test',
    })
    // The Bangla strings are loaded on demand, so the translator needs them
    // before it can set the page in Bangla.
    const bangla = await loadBangla()
    const html = renderToStaticMarkup(<I18nContext.Provider value={{ language: 'bn', setLanguage: vi.fn(), t: createTranslator('bn', bangla) }}>
      <RequestFailure error={result} />
    </I18nContext.Provider>)
    expect(html).toContain('সেবা থেকে অপ্রত্যাশিত উত্তর এসেছে')
    expect(html).not.toContain('secret unvalidated data')
  } finally { log.mockRestore(); diagnostics.clear() }
})

it('times out during an unresponsive request, and rejects malformed known SSE payloads', async () => {
  const stalled = createHttpAdapter({ baseUrl: root, getToken: () => 'token', fetch: () => new Promise(() => {}), timeoutMs: 5 })
  await expect(stalled.runs.getRun({ path: { id: 'run_Test' } })).rejects.toMatchObject({ code: 'TIMEOUT' })
  const runId: Run['id'] = 'run_Test'
  const frame = {
    id: `${runId}:1`, run_id: runId, seq: 1, schema_version: 1, ts: '2026-12-11T00:00:00Z',
    mode: 'LIVE', node: null, type: 'run.status_changed', payload: { from: null },
  }
  const log = vi.spyOn(console, 'error').mockImplementation(() => {})
  try {
    const api = createHttpAdapter({ baseUrl: root, getToken: () => 'token', fetch: async () =>
      new Response(`id: ${frame.id}\ndata: ${JSON.stringify(frame)}\n\n`, { headers: { 'content-type': 'text/event-stream' } }),
    })
    const stream = await api.runs.streamRunEvents({ path: { id: runId } })
    await expect(stream[Symbol.asyncIterator]().next()).rejects.toMatchObject({ code: 'CONTRACT_VIOLATION' })
  } finally { log.mockRestore() }
})
