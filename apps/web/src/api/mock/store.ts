import { createdAt, demo, founder, judge, personal, packs, studyInputs, copy } from '../../../../../mocks/seed.ts'
import type {
  Citation, Claim, Brief, Language, PanelMember, PanelResponse, PanelStats, Page, PageQuery, Role,
  Run, RunEvent, Source, SourceChunk, Study, StudyCreate, Interview, InterviewTurn, Workspace,
} from '../contract/index.ts'
import { apiError } from '../errors.ts'
import { z } from 'zod'
import {
  BriefSchema, CitationSchema, ClaimSchema, InterviewSchema, InterviewTurnSchema, PanelMemberSchema,
  PanelResponseSchema, PanelStatsSchema, RunEventSchema, RunSchema, SourceChunkSchema, SourceSchema, StudySchema,
} from '../contract/index.ts'

export { copy, packs, personal, demo, createdAt }

// ASSUMPTION(A-014, planning/06 §5). A fixture can force a terminal branch without changing any request.
export const mockFailures = {
  FAILED_VALIDATION: { code: 'VALIDATION_FAILED', node: 'guard' },
  FAILED_LLM_OUTPUT: { code: 'LLM_OUTPUT_INVALID', node: 'planner' },
  FAILED_PROVIDER: { code: 'PROVIDER_UNAVAILABLE', node: 'panel_fanout' },
  FAILED_INSUFFICIENT_DATA: { code: 'INSUFFICIENT_DATA', node: 'stats' },
  FAILED_INTERNAL: { code: 'INTERNAL', node: 'publish_gate' },
} as const
export type MockOptions = {
  getRole?: () => Role
  latencyMs?: number
  stageMs?: number
  terminalFailure?: keyof typeof mockFailures
  storage?: Pick<Storage, 'getItem' | 'setItem'>
  getFaultSearch?: () => string
  getSessionSignal?: () => AbortSignal
}
export const isActive = (run: Run) => ['PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'].includes(run.status)

export function mockStore(options: MockOptions) {
  const studies = new Map<string, Study>()
  const sources = new Map<string, Source>()
  const chunks = new Map<string, SourceChunk>()
  const runs = new Map<string, Run>()
  const studySnapshots = new Map<string, Study>()
  const events = new Map<string, RunEvent[]>()
  const members = new Map<string, PanelMember[]>()
  const responses = new Map<string, PanelResponse[]>()
  const stats = new Map<string, PanelStats>()
  const claims = new Map<string, Claim[]>()
  const citations = new Map<string, Citation[]>()
  const briefs = new Map<string, Brief>()
  const interviews = new Map<string, Interview>()
  const turns = new Map<string, InterviewTurn[]>()
  const timers = new Set<ReturnType<typeof setTimeout>>()
  const idempotency = new Map<string, { request: unknown; result: Run; time: number }>()
  const pendingText = new Map<string, string>()
  const stageMs = options.stageMs ?? 320
  let sequence = 0
  const id = <P extends string>(prefix: P): `${P}_${string}` =>
    `${prefix}_${Date.now().toString(36)}${(++sequence).toString(36).padStart(6, '0')}`

  // ASSUMPTION(A-017, COVERAGE E17). Scope persistence to this tab's mock session.
  function table<S extends z.ZodType>(records: Map<string, z.output<S>>, schema: S) {
    return {
      capture: () => [...records],
      decode: (value: unknown) => z.array(z.tuple([z.string(), schema])).parse(value),
      apply: (entries: [string, z.output<S>][]) => { records.clear(); entries.forEach(([key, value]) => records.set(key, value)) },
    }
  }
  const tables = {
    studies: table(studies, StudySchema), studySnapshots: table(studySnapshots, StudySchema),
    sources: table(sources, SourceSchema), chunks: table(chunks, SourceChunkSchema),
    runs: table(runs, RunSchema), events: table(events, z.array(RunEventSchema)),
    members: table(members, z.array(PanelMemberSchema)), responses: table(responses, z.array(PanelResponseSchema)),
    stats: table(stats, PanelStatsSchema), claims: table(claims, z.array(ClaimSchema)),
    citations: table(citations, z.array(CitationSchema)), briefs: table(briefs, BriefSchema),
    interviews: table(interviews, InterviewSchema), turns: table(turns, z.array(InterviewTurnSchema)),
    idempotency: table(idempotency, z.object({ request: z.unknown(), result: RunSchema, time: z.number() })),
    pendingText: table(pendingText, z.string()),
  }
  const storageKey = 'bebshax:mock-workspace:v1'
  function persist() {
    if (!options.storage) return
    try {
      options.storage.setItem(storageKey, JSON.stringify({
        sequence, tables: Object.fromEntries(Object.entries(tables).map(([key, item]) => [key, item.capture()])),
      }))
    } catch { /* A storage denial or full quota leaves the in-memory session usable. */ }
  }
  function restore() {
    if (!options.storage) return false
    try {
      const value = JSON.parse(options.storage.getItem(storageKey) ?? 'null')
      const base = z.object({ sequence: z.int().nonnegative(), tables: z.record(z.string(), z.unknown()) }).parse(value)
      const restored = Object.entries(tables).map(([key, item]) => {
        // Each entry owns both its decoder and its Map. Prepare all entries before applying any.
        const entries = item.decode(base.tables[key])
        return () => (item.apply as (values: typeof entries) => void)(entries)
      })
      restored.forEach(apply => apply())
      sequence = base.sequence
      return true
    } catch { return false }
  }

  function schedule(fn: () => void, ms = stageMs) {
    const timer = setTimeout(() => {
      timers.delete(timer)
      fn()
      persist()
    }, ms)
    timers.add(timer)
  }

  function me() {
    const role = options.getRole?.() ?? 'founder'
    if (role === 'visitor') throw apiError('UNAUTHENTICATED', 'Sign in to continue.')
    return role === 'founder' ? { user: founder, workspaces: [personal, demo] } : { user: judge, workspaces: [demo] }
  }

  function workspace(id: string, write = false) {
    const found = me().workspaces.find(item => item.id === id) ?? missing()
    if (write && found.kind === 'DEMO') throw apiError('READ_ONLY_WORKSPACE', 'The Demo workspace is read-only.')
    return found
  }

  function scoped<T extends { workspace_id: string }>(table: Map<string, T>, id: string, write = false) {
    me()
    const found = table.get(id) ?? missing()
    workspace(found.workspace_id, write)
    return found
  }

  function putStudy(ws: Study['workspace_id'], input: StudyCreate, fixedId?: Study['id'], time = now()) {
    const studyId = fixedId ?? id('std')
    const lang = input.lang ?? 'en'
    const study: Study = {
      ...input, id: studyId, workspace_id: ws, version: 1, lang, created_at: time, updated_at: time,
      persona_pack_id: input.persona_pack_id ?? packs[lang].id,
      scenarios: input.scenarios.map((scenario, index) => ({
        ...scenario, id: fixedId ? `scn_${fixedId.slice(4)}${index + 1}` : id('scn'),
        study_id: studyId, position: index + 1, created_at: time,
      })),
    }
    studies.set(studyId, study)
    return study
  }

  function chunk(source: Source, text: string, fixedId?: SourceChunk['id']) {
    const result: SourceChunk = {
      id: fixedId ?? id('chk'), source_id: source.id, workspace_id: source.workspace_id, ordinal: 0,
      text, char_start: 0, char_end: [...text].length, created_at: source.created_at,
    }
    chunks.set(result.id, result)
    return result
  }

  function seedStudy(lang: Language, ws: Workspace['id'], suffix: string) {
    const study = putStudy(ws, studyInputs[lang], `std_${suffix}`, createdAt)
    const source: Source = {
      id: `src_${suffix}`, study_id: study.id, workspace_id: ws, kind: 'FILE',
      uri: `mock://sources/${suffix}`, title: copy[lang].sourceTitle, content_hash: `fixture-${suffix}`,
      bytes: new TextEncoder().encode(copy[lang].sourceText).length,
      status: 'READY', failure: null, fetched_at: createdAt, created_at: createdAt,
    }
    sources.set(source.id, source)
    chunk(source, copy[lang].sourceText, `chk_${suffix}`)
    return study
  }

  return {
    options, stageMs, me, workspace, scoped, id, schedule, putStudy, seedStudy, chunk, idempotency, pendingText, restore, persist,
    studies, sources, chunks, runs, studySnapshots, events, members, responses, stats, claims, citations, briefs, interviews, turns,
    dispose() { for (const timer of timers) clearTimeout(timer); timers.clear() },
  }
}

export type MockStore = ReturnType<typeof mockStore>
export const now = () => new Date().toISOString()
export function missing(): never { throw apiError('NOT_FOUND', 'The requested record was not found.') }

export function paginate<T extends { created_at: string }>(
  items: T[], query: PageQuery = {}, scope: unknown = '', key: (item: T) => string = item =>
    `${Date.parse(item.created_at).toString().padStart(16, '0')}/${'id' in item ? item.id : 'persona_id' in item ? item.persona_id : ''}`,
  direction = -1,
): Page<T> {
  const fingerprint = JSON.stringify(scope)
  let anchor: string | undefined
  if (query.cursor) {
    try {
      const decoded: unknown = JSON.parse(decodeURIComponent(atob(query.cursor)))
      if (!Array.isArray(decoded) || decoded[0] !== fingerprint || typeof decoded[1] !== 'string') throw Error()
      anchor = decoded[1]
    } catch {
      throw apiError('VALIDATION_FAILED', 'Cursor is invalid for this list.', [{ field: 'cursor', issue: 'invalid' }])
    }
  }
  const compare = (a: string, b: string) => direction * (a < b ? -1 : a > b ? 1 : 0)
  const limit = query.limit ?? 20
  const sorted = items.filter(item => anchor === undefined || compare(key(item), anchor) > 0)
    .sort((a, b) => compare(key(a), key(b)))
  const selected = sorted.slice(0, limit)
  const last = selected.at(-1)
  return {
    items: selected,
    next_cursor: last && sorted.length > limit ? btoa(encodeURIComponent(JSON.stringify([fingerprint, key(last)]))) : null,
  }
}
