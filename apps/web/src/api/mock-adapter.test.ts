import { afterEach, beforeEach, describe, expect, it } from 'vitest'
import { createMockAdapter } from './mock-adapter.ts'
import type { ClientRunEvent, Role, StudyCreate } from './contract/index.ts'

let role: Role
let api: ReturnType<typeof createMockAdapter>
const personal = { id: 'std_PersonalEN' } as const
const workspace = { ws: 'ws_Personal' } as const
const demo = { ws: 'ws_Demo' } as const
const headers = () => ({ 'Idempotency-Key': crypto.randomUUID() })
const body = {
  title: 'Evening repair slots', decision_question: 'Should a bicycle repair shop test evening booking slots?',
  context: 'A fictional Dhaka repair bench.', lang: 'en',
  market: { region: 'Bangladesh', age_min: 22, age_max: 55, occupation_keywords: ['courier'] },
  scenarios: [{ label: 'Late slot', description: 'Collect the bicycle before 8 PM.' }],
} satisfies StudyCreate

beforeEach(() => {
  role = 'founder'
  api = createMockAdapter({ getRole: () => role, latencyMs: 0, stageMs: 18 })
})
afterEach(() => api?.dispose())

describe('Auth and Studies adapters', () => {
  it('distinguishes unauthenticated, cross-workspace access and Demo writes', async () => {
    expect((await api.auth.getMe({})).workspaces.map(ws => ws.kind)).toEqual(['PERSONAL', 'DEMO'])
    role = 'judge'
    expect((await api.auth.getMe({})).workspaces.map(ws => ws.kind)).toEqual(['DEMO'])
    await expect(api.studies.getStudy({ path: personal })).rejects.toMatchObject({ status: 404, code: 'NOT_FOUND' })
    await expect(api.studies.deleteStudy({ path: { id: 'std_DemoEN' }, headers: { 'If-Match': 1 } }))
      .rejects.toMatchObject({ status: 403, code: 'READ_ONLY_WORKSPACE' })
    role = 'visitor'
    await expect(api.auth.getMe({})).rejects.toMatchObject({ status: 401, code: 'UNAUTHENTICATED' })
    await expect(api.operations.getHealth({})).resolves.toEqual({ status: 'ok' })
  })

  it('paginates stable tuples and filters the full Study collection before slicing', async () => {
    const first = await api.studies.listStudies({ path: demo, query: { limit: 1 } })
    expect(first.items).toHaveLength(1)
    expect(first.next_cursor).toBeTruthy()
    const cursor = first.next_cursor!
    const second = await api.studies.listStudies({ path: demo, query: { limit: 1, cursor } })
    expect(second.items[0].id).not.toBe(first.items[0].id)
    await expect(api.studies.listStudies({ path: demo, query: { limit: 1, lang: 'bn', cursor } }))
      .rejects.toMatchObject({ code: 'VALIDATION_FAILED' })
    const filtered = await api.studies.listStudies({ path: demo, query: { lang: 'bn', status: 'PUBLISHED', search: 'আমের' } })
    expect(filtered.items.map(item => item.id)).toContain('std_DemoBN')
    expect(filtered.items.every(item => item.latest_run?.status === 'PUBLISHED')).toBe(true)
  })

  it('sanitizes input, validates scenarios and rejects stale writes', async () => {
    const input = { ...body, scenarios: [...body.scenarios] }
    const created = await api.studies.createStudy({ path: workspace, body: { ...input, title: '<b>Evening repair slots</b>' } })
    expect(created.title).toBe(body.title)
    const path = { id: created.id }
    await expect(api.studies.patchStudy({ path, headers: { 'If-Match': 1 }, body: {
      scenarios: [...input.scenarios, { label: 'LATE SLOT', description: 'Same label' }],
    } })).rejects.toMatchObject({ code: 'VALIDATION_FAILED' })
    const patched = await api.studies.patchStudy({ path, headers: { 'If-Match': 1 }, body: {
      scenarios: [{ id: created.scenarios[0].id, label: 'Earlier slot', description: 'Close at 7 PM.' }],
    } })
    expect(patched.version).toBe(2)
    expect(patched.scenarios[0].id).toBe(created.scenarios[0].id)
    await expect(api.studies.patchStudy({ path, headers: { 'If-Match': 1 }, body: { title: 'Stale' } }))
      .rejects.toMatchObject({ code: 'VERSION_CONFLICT' })
    await api.studies.deleteStudy({ path, headers: { 'If-Match': 2 } })
    await expect(api.studies.getStudy({ path })).rejects.toMatchObject({ code: 'NOT_FOUND' })
  })
})

describe('Evidence and Personas adapters', () => {
  it('handles pending ingestion, duplicate upload, validation, and scope', async () => {
    const file = new File(['কাল্পনিক মেরামতের সময়সূচি।'], 'repair.md', { type: 'text/markdown' })
    const request = { path: personal, body: { kind: 'FILE', file } } as const
    const source = await api.evidence.createSource(request)
    expect(source.status).toBe('PENDING')
    expect((await api.evidence.createSource(request)).id).toBe(source.id)
    await expect.poll(async () => (await api.evidence.listSources({ path: personal })).items.find(s => s.id === source.id)?.status)
      .toBe('READY')
    await expect(api.evidence.createSource({ path: personal, body: { kind: 'URL', uri: 'http://127.0.0.1/' } }))
      .rejects.toMatchObject({ code: 'SOURCE_FETCH_BLOCKED' })
    await expect(api.evidence.createSource({ path: personal, body: { kind: 'FILE', file: new File(['doc'], 'repair.csv') } }))
      .rejects.toMatchObject({ code: 'VALIDATION_FAILED' })
    const url = await api.evidence.createSource({ path: personal, body: { kind: 'URL', uri: 'https://example.test/study' } })
    await expect.poll(async () => (await api.evidence.listSources({ path: personal })).items.find(s => s.id === url.id)?.status)
      .toBe('FAILED')
    await api.evidence.deleteSource({ path: { id: source.id } })
    expect((await api.evidence.listSources({ path: personal })).items.some(s => s.id === source.id)).toBe(false)
  })

  it('resolves both kinds of seeded provenance and filters persona responses', async () => {
    const path = { id: 'run_DemoBN' } as const
    const evidence = await api.evidence.listClaims({ path, query: { type: 'EVIDENCE', support: 'SUPPORTED' } })
    const claim = await api.evidence.getClaim({ path: { id: evidence.items[0].id } })
    const citation = claim.citations[0]
    expect(citation.target_kind).toBe('CHUNK')
    if (citation.target_kind !== 'CHUNK' || !citation.target) throw Error('Missing Source Chunk')
    const chunk = await api.evidence.getSourceChunk({ path: { id: citation.target.source_id, chunk_id: citation.target.id } })
    expect([...chunk.text].slice(citation.char_start!, citation.char_end!).join('')).toBe(citation.quote)
    const synthetic = (await api.evidence.listClaims({ path, query: { type: 'SYNTHETIC' } })).items[0]
    const linked = await api.evidence.getClaim({ path: { id: synthetic.id } })
    expect(linked.citations[0]).toMatchObject({ target_kind: 'PANEL_STAT', target: { kind: 'CI' } })
    const persona_id = 'per_Prototype01'
    const member = await api.personas.listPanel({ path, query: { persona_id } })
    expect(member.items).toHaveLength(1)
    expect(member.items[0].card.fields.occupation.provenance).toBe('SYNTHETIC')
    const responses = await api.personas.listPanelResponses({ path, query: { persona_id, variant: 'BASE', scenario_id: 'scn_DemoBN2' } })
    expect(responses.items).toHaveLength(1)
    expect(responses.items[0].answer?.likert).toBeGreaterThanOrEqual(1)
    expect(await api.briefs.getBriefMarkdown({ path })).toContain('প্রোটোটাইপ ডেটা')
    expect((await api.about.getAbout({ query: { lang: 'bn' } })).persona_packs[0].manifest.proxy_for).toBe('বাংলাদেশ')
  })

  it('writes scoped synthetic interview turns with ordinals', async () => {
    const interview = await api.personas.createInterview({ path: { id: 'run_PersonalEN', pid: 'per_Prototype01' }, body: { probe: 'Pickup barriers' } })
    const path = { iid: interview.id }
    await expect(api.personas.createInterviewTurn({ path, body: { text: 'When can you arrive?' } }))
      .resolves.toMatchObject({ role: 'PERSONA', ordinal: 2, type: 'SYNTHETIC' })
    await expect(api.personas.createInterviewTurn({ path, body: { text: 'What if the shift ends late?' } }))
      .resolves.toMatchObject({ ordinal: 4 })
    role = 'judge'
    await expect(api.personas.createInterviewTurn({ path, body: { text: 'Private' } })).rejects.toMatchObject({ code: 'NOT_FOUND' })
  })
})

async function waitFor(id: `run_${string}`, status: string) {
  await expect.poll(async () => (await api.runs.getRun({ path: { id } })).status).toBe(status)
  return api.runs.getRun({ path: { id } })
}

async function drain(events: AsyncIterable<ClientRunEvent>) {
  const result: ClientRunEvent[] = []
  for await (const event of events) result.push(event)
  return result
}

describe('Plans and Runs adapters', () => {
  it('enforces one active Run, approval validation and idempotency, streaming through publication', async () => {
    const create = { path: personal, headers: headers(), body: {} }
    const initial = await api.runs.createRun(create)
    expect(initial.status).toBe('PLANNING')
    expect(await api.runs.createRun(create)).toEqual(initial)
    await expect(api.runs.createRun({ ...create, headers: headers() })).rejects.toMatchObject({ code: 'ACTIVE_RUN_EXISTS' })
    const review = await waitFor(initial.id, 'AWAITING_APPROVAL')
    const path = { id: initial.id }
    const plan = review.plan!
    expect((await api.personas.listPanel({ path })).items).toHaveLength(0)
    await expect(api.plans.approveRun({ path, body: { plan, plan_version: 99 }, headers: headers() }))
      .rejects.toMatchObject({ code: 'VERSION_CONFLICT' })
    await expect(api.plans.approveRun({ path, body: { plan: { ...plan, questions: [plan.questions[0], plan.questions[0]] }, plan_version: 1 }, headers: headers() }))
      .rejects.toMatchObject({ code: 'VALIDATION_FAILED' })
    const stream = drain(await api.runs.streamRunEvents({ path, query: { after_seq: review.last_seq } }))
    const approval = { path, headers: headers(), body: { plan: { ...plan, estimate: { calls: 0, tokens: 0 } }, plan_version: 1 } }
    const queued = await api.plans.approveRun(approval)
    expect(queued.status).toBe('QUEUED')
    expect(queued.plan?.estimate.calls).toBeGreaterThan(0)
    const events = await stream
    expect(events.map(event => event.seq)).toEqual(events.map((_, i) => i + review.last_seq + 1))
    expect(events.filter(event => event.type === 'run.status_changed').map(event => event.payload.to))
      .toEqual(['QUEUED', 'RUNNING', 'VERIFYING', 'PUBLISHED'])
    expect(events.at(-1)?.type).toBe('run.completed')
    expect(await api.plans.approveRun(approval)).toEqual(queued)
    expect((await api.briefs.getBrief({ path })).run_id).toBe(initial.id)
    const resumed = await drain(await api.runs.streamRunEvents({
      path, headers: { 'Last-Event-ID': events.at(-2)!.id }, query: { after_seq: 0 },
    }))
    expect(resumed.map(event => event.type)).toEqual(['run.completed'])
  })
  it('cancels cooperatively and cannot publish without budget', async () => {
    let run = await api.runs.createRun({ path: personal, headers: headers(), body: {} })
    const path = { id: run.id }
    const cancel = await api.runs.cancelRun({ path, headers: headers() })
    expect(cancel.cancel_requested).toBe(true)
    await waitFor(run.id, 'CANCELLED')
    await expect(api.briefs.getBrief({ path })).rejects.toMatchObject({ code: 'NOT_FOUND' })

    run = await api.runs.createRun({ path: personal, headers: headers(), body: { budget: { max_calls: 2 } } })
    const ready = await waitFor(run.id, 'AWAITING_APPROVAL')
    await api.plans.approveRun({ path: { id: run.id }, headers: headers(), body: { plan: ready.plan!, plan_version: ready.plan_version } })
    const failed = await waitFor(run.id, 'BUDGET_EXCEEDED')
    expect(failed.usage.used_calls).toBe(2)
    await expect(api.briefs.getBrief({ path: { id: run.id } })).rejects.toMatchObject({ code: 'NOT_FOUND' })
  })

  it('replays a terminal Run with scoped artifacts, stable sequence, and no approval', async () => {
    const originalPath = { id: 'run_PersonalEN' } as const
    const original = await api.briefs.getBrief({ path: originalPath })
    const replay = await api.runs.replayRun({ path: originalPath, headers: headers() })
    const path = { id: replay.id }
    expect(replay).toMatchObject({ mode: 'REPLAY', replayed_from_run_id: original.run_id })
    const brief = await api.briefs.getBrief({ path })
    expect(brief.id).not.toBe(original.id)
    const events = await drain(await api.runs.streamRunEvents({ path, query: { speed: 16 } }))
    expect(events.every(event => event.mode === 'REPLAY' && event.run_id === replay.id)).toBe(true)
    expect(events.find(event => event.type === 'brief.published')?.payload.brief_id).toBe(brief.id)
    await expect(api.runs.cancelRun({ path, headers: headers() })).rejects.toMatchObject({ code: 'INVALID_STATE' })
    await api.studies.deleteStudy({ path: personal, headers: { 'If-Match': 1 } })
    await expect(api.briefs.getBrief({ path })).rejects.toMatchObject({ code: 'NOT_FOUND' })
    await expect(api.evidence.getClaim({ path: { id: brief.sections[0].claim_ids[0] } })).rejects.toMatchObject({ code: 'NOT_FOUND' })
  })

  it('preserves terminal provider failure events without publishing', async () => {
    api.dispose()
    api = createMockAdapter({ latencyMs: 0, stageMs: 18, terminalFailure: 'FAILED_PROVIDER' })
    const run = await api.runs.createRun({ path: personal, headers: headers(), body: {} })
    const review = await waitFor(run.id, 'AWAITING_APPROVAL')
    const path = { id: run.id }
    const events = drain(await api.runs.streamRunEvents({ path, query: { after_seq: review.last_seq } }))
    await api.plans.approveRun({ path, headers: headers(), body: { plan: review.plan!, plan_version: 1 } })
    expect((await events).at(-1)).toMatchObject({ type: 'run.failed', payload: {
      status: 'FAILED_PROVIDER', failure: { code: 'PROVIDER_UNAVAILABLE' },
    } })
    expect((await api.runs.getRun({ path })).node_states.panel_fanout).toBe('FAILED')
    await expect(api.briefs.getBrief({ path })).rejects.toMatchObject({ code: 'NOT_FOUND' })
  })
})
