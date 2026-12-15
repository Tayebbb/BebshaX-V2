import { describe, expect, it, vi } from 'vitest'
import { createHttpAdapter } from './http-adapter.ts'
// Serialized by the service's own response builders (api/me, api/studies, api/sources, domain/runs).
import wire from './wire.fixture.json'

const encode = (value: object) => btoa(JSON.stringify(value)).replace(/=+$/, '')
const token = `${encode({ alg: 'none' })}.${encode({ sub: 'uid-1' })}.x`

function setup(replies: Record<string, { status?: number; body: unknown }>) {
  const transport = vi.fn<typeof fetch>(async (input, init) => {
    const reply = replies[`${init?.method} ${new URL(String(input)).pathname}`]
    if (!reply) throw new Error(`Unexpected request ${init?.method} ${String(input)}`)
    return new Response(JSON.stringify(reply.body), { status: reply.status ?? 200 })
  })
  return { transport, api: createHttpAdapter({ baseUrl: 'https://api.example.test', getToken: () => token, fetch: transport }) }
}
const page = (item: unknown) => ({ items: [item], next_cursor: null })

describe('core service replies', () => {
  it('reads the session and binds it to the token that was sent', async () => {
    const { api } = setup({ 'GET /v1/me': { body: wire.me } })
    const me = await api.auth.getMe({})
    expect(me.user.firebase_uid).toBe('uid-1')
    expect(me.workspaces.map(item => item.owner_user_id)).toEqual(['usr_Wire1', null])
  })

  it('reads a Study whose context and region were never set', async () => {
    const { api } = setup({ 'GET /v1/studies/std_Wire1': { body: wire.study } })
    const study = await api.studies.getStudy({ path: { id: 'std_Wire1' } })
    expect(study).toMatchObject({ persona_pack_id: 'bn_in_proxy', context: '', market: { region: '', age_min: 20, age_max: 45 } })
    expect(study.scenarios).toHaveLength(3)
  })

  it('links a Study summary to its latest Run', async () => {
    const { api } = setup({
      'GET /v1/workspaces/ws_Wire1/studies': { body: page(wire.summary) },
      'GET /v1/studies/std_Wire1/runs': { body: page(wire.runSummary) },
    })
    const studies = await api.studies.listStudies({ path: { ws: 'ws_Wire1' } })
    expect(studies.items[0].latest_run).toMatchObject({ id: 'run_Wire1', status: 'AWAITING_APPROVAL' })
  })

  it('does not ask for Runs of a Study that has none', async () => {
    const { api, transport } = setup({
      'GET /v1/workspaces/ws_Wire1/studies': { body: page({ ...wire.summary, latest_run_status: null }) },
    })
    expect((await api.studies.listStudies({ path: { ws: 'ws_Wire1' } })).items[0].latest_run).toBeNull()
    expect(transport).toHaveBeenCalledTimes(1)
  })

  it('reads Run usage and failures without inventing a duration', async () => {
    const { api } = setup({ 'GET /v1/runs/run_Wire1': { body: wire.run }, 'GET /v1/runs/run_Failed': { body: wire.failedRun } })
    const run = await api.runs.getRun({ path: { id: 'run_Wire1' } })
    expect(run.usage).toEqual({ used_calls: 2, used_tokens: 1000 })
    const failed = await api.runs.getRun({ path: { id: 'run_Failed' } })
    expect(failed.failure?.code).toBe('PROVIDER_UNAVAILABLE')
    expect(failed.failure?.message).toHaveLength(240)
  })

  it('reads a failed Source', async () => {
    const { api } = setup({ 'GET /v1/studies/std_Wire1/sources': { body: page(wire.source) } })
    const sources = await api.evidence.listSources({ path: { id: 'std_Wire1' } })
    expect(sources.items[0].failure?.message).toBe('Could not read the file.')
  })

  it('sends the Run version with a cancellation and an approval', async () => {
    const { api, transport } = setup({
      'GET /v1/runs/run_Wire1': { body: wire.run },
      'POST /v1/runs/run_Wire1:cancel': { status: 202, body: wire.run },
      'POST /v1/runs/run_Wire1:approve': { status: 202, body: wire.run },
    })
    const headers = { 'Idempotency-Key': crypto.randomUUID() }
    const run = await api.runs.getRun({ path: { id: 'run_Wire1' } })
    await api.runs.cancelRun({ path: { id: 'run_Wire1' }, headers })
    await api.plans.approveRun({ path: { id: 'run_Wire1' }, headers, body: { plan: run.plan!, plan_version: 1 } })
    const posts = transport.mock.calls.filter(([, init]) => init?.method === 'POST')
    expect(posts.map(([, init]) => new Headers(init?.headers).get('If-Match'))).toEqual(['3', '3'])
  })

  it('names the persona pack the way the service does', async () => {
    const { api, transport } = setup({ 'PATCH /v1/studies/std_Wire1': { body: wire.study } })
    await api.studies.patchStudy({ path: { id: 'std_Wire1' }, headers: { 'If-Match': 1 }, body: { persona_pack_id: 'usa' } })
    expect(JSON.parse(String(transport.mock.calls[0][1]?.body))).toEqual({ persona_pack: 'usa' })
  })

  it('still reports a missing Run as not found', async () => {
    const error = { code: 'NOT_FOUND', message: 'Resource not found.', details: [], request_id: 'req', retry_after_s: null }
    const { api } = setup({ 'GET /v1/runs/run_DemoEN/brief': { status: 404, body: { error } } })
    await expect(api.briefs.getBrief({ path: { id: 'run_DemoEN' } })).rejects.toMatchObject({ code: 'NOT_FOUND' })
  })
})
