/// <reference types="node" />

import { afterAll, beforeAll, describe, expect, test, vi } from 'vitest'
import { env } from 'node:process'
import { setupServer } from 'msw/node'
import { createApiClient } from './client'
import { parseApiConfig } from './config'
import { contractHandlers } from './contract-msw'
import { operations, resourceId, type Operation, type Run, type Study, type StudyCreate, type Workspace } from './contract'
import { createHttpAdapter } from './http-adapter'
import type { Api } from './interfaces'
import { createMockAdapter } from './mock-adapter'

const fixtureRoot = 'http://contract.bebshax.test'
const fixtureToken = 'contract-fixture-token'
const mockOptions = { getRole: () => 'founder' as const, latencyMs: 0, stageMs: 15 }
const live = import.meta.env.MODE === 'contract-live'
const deadlineMs = live ? 240_000 : 10_000

function liveConfig() {
  const { BEBSHAX_CONTRACT_BASE_URL, BEBSHAX_CONTRACT_TOKEN, BEBSHAX_CONTRACT_WORKSPACE_ID } = env
  const workspace = resourceId('ws').safeParse(BEBSHAX_CONTRACT_WORKSPACE_ID)
  if (!BEBSHAX_CONTRACT_BASE_URL || !BEBSHAX_CONTRACT_TOKEN?.trim() || !workspace.success) {
    throw new Error('Set BEBSHAX_CONTRACT_BASE_URL, BEBSHAX_CONTRACT_TOKEN, and BEBSHAX_CONTRACT_WORKSPACE_ID for a disposable founder workspace.')
  }
  const config = parseApiConfig({ VITE_API_MODE: 'live', VITE_API_BASE_URL: BEBSHAX_CONTRACT_BASE_URL })
  if (config.mode !== 'live') throw new Error('Expected live API configuration.')
  return { workspace: workspace.data, api: createHttpAdapter({ baseUrl: config.baseUrl, getToken: () => BEBSHAX_CONTRACT_TOKEN.trim() }) }
}

function requestKey() {
  return { 'Idempotency-Key': crypto.randomUUID() }
}

function newStudy(title: string): StudyCreate {
  return {
    title, lang: 'en',
    decision_question: 'Should a neighbourhood lunch counter offer scheduled pickup reservations?',
    context: 'Compare operational concerns for lunch pickup and a prepaid reservation. Use the attached operating note.',
    market: { region: 'Dhaka', age_min: 23, age_max: 50, occupation_keywords: ['office worker'] },
    scenarios: [
      { label: 'Walk-in pickup', description: 'Customers order at the counter and wait there.' },
      { label: 'Prepaid pickup', description: 'Customers choose a pickup time and pay in advance.' },
    ],
  }
}

async function until<T>(read: () => Promise<T>, ready: (data: T) => boolean, label: string) {
  const end = Date.now() + deadlineMs
  do {
    const snapshot = await read()
    if (ready(snapshot)) return snapshot
    await new Promise(resolve => setTimeout(resolve, live ? 1500 : 25))
  } while (Date.now() < end)
  throw new Error(`Timed out waiting for ${label}.`)
}

const adapters = live ? ['Live HttpAdapter'] : ['MockAdapter', 'HttpAdapter + MSW']

describe.each(adapters)('%s public contract', adapter => {
  let api: Api
  let workspace: Workspace['id']
  let dispose: () => void
  const created = new Set<Study['id']>()
  const started = new Set<Run['id']>()
  const wireOperations = new Set<Operation>()

  beforeAll(async () => {
    if (live) {
      ({ api, workspace } = liveConfig())
      dispose = () => {}
    } else {
      const fixture = createMockAdapter(mockOptions)
      workspace = 'ws_Personal'
      if (adapter === 'MockAdapter') {
        api = fixture
        dispose = fixture.dispose
      } else {
        const server = setupServer(...contractHandlers(fixtureRoot, fixture, fixtureToken, operation => wireOperations.add(operation)))
        server.listen({ onUnhandledFrame: 'error' })
        api = createHttpAdapter({ baseUrl: fixtureRoot, getToken: () => fixtureToken })
        dispose = () => { server.close(); fixture.dispose() }
      }
    }
    const me = await api.auth.getMe({})
    expect(me.workspaces).toContainEqual(expect.objectContaining({ id: workspace, kind: 'PERSONAL', owner_user_id: me.user.id }))
  })

  afterAll(async () => {
    try {
      const cleanup = await Promise.allSettled([...started].map(async id => {
        const path = { id }
        const run = await api.runs.getRun({ path })
        if (['PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'].includes(run.status)) {
          await api.runs.cancelRun({ path, headers: requestKey() })
          await until(() => api.runs.getRun({ path }), record => record.status === 'CANCELLED', 'fixture cleanup cancellation')
        }
      }))
      cleanup.push(...await Promise.allSettled([...created].map(removeStudy)))
      const failures = cleanup.flatMap(result => result.status === 'rejected' ? [result.reason] : [])
      if (failures.length) throw new AggregateError(failures, `Could not clean up all contract fixtures: ${[...created].join(', ')}`)
    } finally {
      dispose?.()
    }
    if (adapter === 'HttpAdapter + MSW') expect(wireOperations).toEqual(new Set(Object.keys(operations)))
  }, live ? 300_000 : 30_000)

  async function createStudy(title: string) {
    const record = await api.studies.createStudy({ path: { ws: workspace }, body: newStudy(title) })
    created.add(record.id)
    return record
  }

  async function removeStudy(id: Study['id']) {
    const current = await api.studies.getStudy({ path: { id } })
    await api.studies.deleteStudy({ path: { id }, headers: { 'If-Match': current.version } })
    created.delete(id)
  }

  test('serves probes and localized pack metadata, and keeps missing records scoped', async () => {
    expect(await api.operations.getHealth({})).toEqual({ status: 'ok' })
    expect(await api.operations.getReadiness({})).toEqual({ status: 'ok', db: true, persona_pack: true, migration_head: true })
    expect(await api.about.getAbout({ query: { lang: 'bn' } })).toEqual(expect.objectContaining({ lang: 'bn', persona_packs: expect.any(Array) }))
    const absent = `std_QA${crypto.randomUUID().replaceAll('-', '')}` as const
    await expect(api.studies.getStudy({ path: { id: absent } })).rejects.toMatchObject({ code: 'NOT_FOUND', status: 404 })
  })

  test('pages filtered Studies, enforces If-Match and preserves Scenario IDs', async () => {
    const marker = `Contract-${crypto.randomUUID().slice(0, 8)}`
    const first = await createStudy(`${marker} A`)
    const second = await createStudy(`${marker} B`)
    const path = { ws: workspace }
    const query = { limit: 1, search: marker, sort: 'title', lang: 'en' } as const
    const page = await api.studies.listStudies({ path, query })
    expect(page.items.map(item => item.id)).toEqual([first.id])
    expect(page.next_cursor).toBeTruthy()
    const next = await api.studies.listStudies({ path, query: { ...query, cursor: page.next_cursor! } })
    expect(next.items.map(item => item.id)).toEqual([second.id])
    expect(next.next_cursor).toBeNull()

    const reversed = first.scenarios.slice().reverse().map(({ id, label, description }) => ({ id, label, description }))
    const headers = { 'If-Match': first.version }
    const updated = await api.studies.patchStudy({ path: { id: first.id }, headers, body: { title: `${marker} edited`, scenarios: reversed } })
    expect(updated.version).toBeGreaterThan(first.version)
    expect(updated.scenarios.map(({ id }) => id)).toEqual(reversed.map(({ id }) => id))
    await expect(api.studies.patchStudy({ path: { id: first.id }, headers, body: { title: 'A stale title' } }))
      .rejects.toMatchObject({ code: 'VERSION_CONFLICT' })
    await removeStudy(second.id)
    await expect(api.studies.getStudy({ path: { id: second.id } })).rejects.toMatchObject({ code: 'NOT_FOUND' })
    await removeStudy(first.id)
  }, 30_000)

  test('uploads a source, approves once, resumes SSE, reads the publication and exercises replay, Interview and cancel', async () => {
    const study = await createStudy(`Contract lifecycle ${crypto.randomUUID().slice(0, 8)}`)
    const studyPath = { id: study.id }
    const source = await api.evidence.createSource({ path: studyPath, body: {
      kind: 'FILE', file: new File([
        'Pickup counter operating note. The counter holds prepaid orders until 1:30 p.m. There is a separate collection queue.',
      ], 'contract-note.txt', { type: 'text/plain' }),
    } })
    expect(source.study_id).toBe(study.id)
    await until(() => api.evidence.listSources({ path: studyPath }),
      result => result.items.some(item => item.id === source.id && item.status === 'READY'), 'the TXT Source')

    const input = { path: studyPath, body: { seed: 42 }, headers: requestKey() }
    const createdRun = await api.runs.createRun(input)
    started.add(createdRun.id)
    expect((await api.runs.createRun(input)).id).toBe(createdRun.id)
    await expect(api.runs.createRun({ ...input, headers: requestKey() })).rejects.toMatchObject({ code: 'ACTIVE_RUN_EXISTS' })
    const path = { id: createdRun.id }
    const plan = await until(() => api.runs.getRun({ path }), run => run.status === 'AWAITING_APPROVAL', 'plan approval')
    if (!plan.plan || plan.last_seq < 1) throw new Error('The approval snapshot must include its plan and event cursor.')
    await expect(api.briefs.getBrief({ path })).rejects.toMatchObject({ code: 'NOT_FOUND' })
    await expect(api.plans.approveRun({ path, body: { plan: plan.plan, plan_version: plan.plan_version + 1 }, headers: requestKey() }))
      .rejects.toMatchObject({ code: 'VERSION_CONFLICT' })
    const approval = { path, body: { plan: plan.plan, plan_version: plan.plan_version }, headers: requestKey() }
    expect((await api.plans.approveRun(approval)).id).toBe(createdRun.id)
    expect((await api.plans.approveRun(approval)).id).toBe(createdRun.id)

    const events = await api.runs.streamRunEvents({
      path, query: { after_seq: 0 }, headers: { 'Last-Event-ID': `${path.id}:${plan.last_seq}` },
    }, AbortSignal.timeout(deadlineMs))
    let seq = plan.last_seq
    let terminal: string | undefined
    for await (const event of events) {
      expect(event.seq).toBe(++seq)
      expect(event.id).toBe(`${path.id}:${seq}`)
      if (event.type === 'run.completed' || event.type === 'run.failed' || event.type === 'run.cancelled') {
        terminal = event.type
        break
      }
    }
    expect(terminal).toBe('run.completed')
    expect((await api.runs.getRun({ path })).status).toBe('PUBLISHED')
    expect((await api.runs.listRuns({ path: studyPath })).items).toContainEqual(expect.objectContaining({ id: path.id, status: 'PUBLISHED' }))

    const brief = await api.briefs.getBrief({ path })
    expect(brief.run_id).toBe(path.id)
    expect(brief.sections.length).toBeGreaterThan(0)
    expect((await api.briefs.getBriefMarkdown({ path })).trim().length).toBeGreaterThan(0)
    const { items } = await api.evidence.listClaims({ path, query: { type: 'EVIDENCE', limit: 100 } })
    const details = await Promise.all(items.map(item => api.evidence.getClaim({ path: { id: item.id } })))
    const citation = details.flatMap(item => item.citations).find(c => c.target_kind === 'CHUNK' && c.target?.source_id === source.id)
    if (!citation || citation.target_kind !== 'CHUNK' || !citation.target) {
      throw new Error('The integration fixture requires a published citation to its uploaded TXT Source.')
    }
    const chunk = await api.evidence.getSourceChunk({ path: { id: source.id, chunk_id: citation.target_id } })
    expect(chunk).toEqual(citation.target)

    const panel = await api.personas.listPanel({ path, query: { limit: 1 } })
    expect(panel.items).toHaveLength(1)
    const member = panel.items[0]
    const responses = await api.personas.listPanelResponses({ path, query: { persona_id: member.persona_id, limit: 1 } })
    expect(responses.items).toContainEqual(expect.objectContaining({ persona_id: member.persona_id, run_id: path.id }))
    expect((await api.personas.getPanelStats({ path })).n_valid).toBeGreaterThan(0)
    const interview = await api.personas.createInterview({ path: { id: path.id, pid: member.persona_id }, body: { probe: 'Pickup timing' } })
    const turn = await api.personas.createInterviewTurn({ path: { iid: interview.id }, body: { text: 'How would pickup fit into your lunch break?' } })
    expect(turn).toEqual(expect.objectContaining({ interview_id: interview.id, type: 'SYNTHETIC', role: 'PERSONA' }))

    const replay = await api.runs.replayRun({ path, headers: requestKey() })
    expect(replay).toEqual(expect.objectContaining({ mode: 'REPLAY', replayed_from_run_id: path.id }))
    const pending = await api.runs.createRun({ path: studyPath, body: {}, headers: requestKey() })
    started.add(pending.id)
    const pendingPath = { id: pending.id }
    await until(() => api.runs.getRun({ path: pendingPath }), run => run.status === 'AWAITING_APPROVAL', 'the cancellable plan')
    await api.runs.cancelRun({ path: pendingPath, headers: requestKey() })
    expect((await until(() => api.runs.getRun({ path: pendingPath }), run => run.status === 'CANCELLED', 'cancellation')).status).toBe('CANCELLED')
    await api.evidence.deleteSource({ path: { id: source.id } })
    expect((await api.evidence.listSources({ path: studyPath })).items.some(item => item.id === source.id)).toBe(false)
    await removeStudy(study.id)
    started.delete(createdRun.id)
    started.delete(pending.id)
  }, live ? 900_000 : 25_000)
})

if (!live) {
  test('the environment switch changes the adapter and the live branch reaches the HTTP boundary', async () => {
    const fixture = createMockAdapter(mockOptions)
    const requests: Operation[] = []
    const server = setupServer(...contractHandlers(fixtureRoot, fixture, fixtureToken, operation => requests.push(operation)))
    server.listen({ onUnhandledFrame: 'error' })
    try {
      vi.stubEnv('VITE_API_MODE', 'mock')
      vi.stubEnv('VITE_API_BASE_URL', '')
      const prototype = createApiClient({ mock: mockOptions })
      try {
        expect(prototype.mode).toBe('mock')
        expect(await prototype.api.operations.getHealth({})).toEqual({ status: 'ok' })
        expect(requests).toEqual([])
      } finally { prototype.dispose() }

      vi.stubEnv('VITE_API_MODE', 'live')
      vi.stubEnv('VITE_API_BASE_URL', fixtureRoot)
      const deployed = createApiClient({ getToken: () => fixtureToken })
      try {
        expect(deployed.mode).toBe('live')
        expect(await deployed.api.auth.getMe({})).toEqual(expect.objectContaining({ user: expect.any(Object) }))
        expect(requests).toEqual(['getMe'])
      } finally { deployed.dispose() }
    } finally {
      vi.unstubAllEnvs()
      server.close()
      fixture.dispose()
    }
  })
}
