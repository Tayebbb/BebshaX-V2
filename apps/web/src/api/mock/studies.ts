import type { Scenario, Source, Study, StudyCreate, StudyPatch, StudySummary } from '../contract/index.ts'
import type { EvidenceApi, StudiesApi } from '../interfaces.ts'
import { apiError } from '../errors.ts'
import { missing, now, packs, paginate, type MockStore } from './store.ts'

// ASSUMPTION(A-005, COVERAGE E02–E05). Scenarios preserve IDs when passed in a patch.
function clean<T extends StudyCreate | StudyPatch>(input: T): T {
  const field = (str: string) => str.replace(/<[^>]*>/g, '').trim()
  const result = {
    ...input,
    ...(input.title !== undefined && { title: field(input.title) }),
    ...(input.decision_question !== undefined && { decision_question: field(input.decision_question) }),
    ...(input.context !== undefined && { context: field(input.context) }),
    ...(input.market && { market: {
      ...input.market, region: field(input.market.region), occupation_keywords: input.market.occupation_keywords.map(field),
    } }),
    ...(input.scenarios && { scenarios: input.scenarios.map(s => ({ ...s, label: field(s.label), description: field(s.description) })) }),
  }
  const issues = []
  if (result.title === '') issues.push({ field: 'title', issue: 'empty' })
  if (result.decision_question !== undefined && result.decision_question.length < 15) {
    issues.push({ field: 'decision_question', issue: 'too_short', min: 15 })
  }
  if (result.market && (!result.market.region || result.market.occupation_keywords.some(word => !word))) {
    issues.push({ field: 'market', issue: 'empty' })
  }
  if (result.scenarios) {
    const labels = result.scenarios.map(s => s.label.toLowerCase())
    if (labels.some(label => !label) || new Set(labels).size !== labels.length) issues.push({ field: 'scenarios', issue: 'invalid_labels' })
  }
  if (input.persona_pack_id && input.persona_pack_id !== packs.en.id) issues.push({ field: 'persona_pack_id', issue: 'invalid' })
  if (issues.length) throw apiError('VALIDATION_FAILED', 'Some Study fields are invalid.', issues)
  return result
}

const withoutQueryNavigation = ({ cursor: _cursor, limit: _limit, ...filters }: NonNullable<Parameters<StudiesApi['listStudies']>[0]['query']>) => filters

export function studyMocks(store: MockStore): StudiesApi {
  function version(study: Study, expected: number) {
    if (study.version !== expected) throw apiError('VERSION_CONFLICT', 'Refresh the Study before saving.')
  }

  return {
    async listStudies({ path, query = {} }) {
      store.workspace(path.ws)
      const search = query.search?.toLowerCase()
      const list = [...store.studies.values()].filter(study => study.workspace_id === path.ws).map(study => {
        const { context: _context, scenarios: _scenarios, market: _market, ...summary } = study
        const runs = [...store.runs.values()].filter(run => run.study_id === study.id)
        const latest = paginate(runs, { limit: 1 }).items[0]
        const latest_run = latest ? {
          id: latest.id, study_id: latest.study_id, status: latest.status,
          mode: latest.mode, degraded: latest.degraded, created_at: latest.created_at,
        } : null
        return { ...summary, latest_run }
      }).filter(study => (
        (!search || [study.title, study.decision_question].some(text => text.toLowerCase().includes(search))) &&
        (!query.status || study.latest_run?.status === query.status) &&
        (!query.lang || study.lang === query.lang)
      ))
      const sort = query.sort
      const key = sort === 'title' ? (s: StudySummary) => `${s.title.toLowerCase()}\u0000${s.id}`
        : sort === 'updated_at' ? (s: StudySummary) => `${s.updated_at}/${s.id}` : undefined
      return paginate(list, query, [path.ws, withoutQueryNavigation(query)], key, sort === 'title' ? 1 : -1)
    },
    async createStudy({ path, body }) {
      store.workspace(path.ws, true)
      return store.putStudy(path.ws, clean(body))
    },
    async getStudy({ path }) { return store.scoped(store.studies, path.id) },
    async patchStudy({ path, body, headers }) {
      const previous = store.scoped(store.studies, path.id, true)
      version(previous, headers['If-Match'])
      const { scenarios, ...changes } = clean(body)
      const existing = new Map(previous.scenarios.map(scenario => [scenario.id, scenario]))
      const seen = new Set<string>()
      const time = now()
      const replacement = scenarios?.map((scenario, index): Scenario => {
        if (scenario.id && (!existing.has(scenario.id) || seen.has(scenario.id))) {
          throw apiError('VALIDATION_FAILED', 'Scenario does not belong to this edit.', [{ field: `scenarios.${index}.id`, issue: 'invalid' }])
        }
        const id = scenario.id ?? store.id('scn')
        seen.add(id)
        return { ...scenario, id, study_id: previous.id, position: index + 1, created_at: existing.get(id)?.created_at ?? time }
      })
      const next = { ...previous, ...changes, scenarios: replacement ?? previous.scenarios, version: previous.version + 1, updated_at: time }
      store.studies.set(previous.id, next)
      return next
    },
    async deleteStudy({ path, headers }) {
      const study = store.scoped(store.studies, path.id, true)
      version(study, headers['If-Match'])
      store.studies.delete(study.id)
      for (const source of store.sources.values()) {
        if (source.study_id === study.id) removeSource(store, source)
      }
      for (const run of store.runs.values()) {
        if (run.study_id !== study.id) continue
        store.runs.delete(run.id)
        store.studySnapshots.delete(run.id)
        store.events.delete(run.id)
        store.members.delete(run.id)
        store.responses.delete(run.id)
        store.stats.delete(run.id)
        store.briefs.delete(run.id)
        for (const claim of store.claims.get(run.id) ?? []) store.citations.delete(claim.id)
        store.claims.delete(run.id)
        for (const interview of store.interviews.values()) {
          if (interview.run_id !== run.id) continue
          store.interviews.delete(interview.id)
          store.turns.delete(interview.id)
        }
        for (const [key, entry] of store.idempotency) {
          if (entry.result.study_id === study.id) store.idempotency.delete(key)
        }
      }
    },
  }
}

function removeSource(store: MockStore, source: Source) {
  store.sources.delete(source.id)
  store.pendingText.delete(source.id)
  for (const chunk of store.chunks.values()) if (chunk.source_id === source.id) store.chunks.delete(chunk.id)
}

export function sourceMocks(store: MockStore): Pick<EvidenceApi, 'createSource' | 'listSources' | 'deleteSource' | 'getSourceChunk'> {
  function ingest(source: Source) {
    store.schedule(() => {
      if (!store.sources.has(source.id)) return
      const text = store.pendingText.get(source.id)
      store.pendingText.delete(source.id)
      if (text?.trim()) {
        store.chunk(source, text)
        source.status = 'READY'
        source.fetched_at = now()
      } else {
        source.status = 'FAILED'
        source.failure = { code: 'PROTOTYPE_SOURCE_UNAVAILABLE', message: 'Use a nonempty TXT or Markdown file for local ingestion.' }
      }
    }, store.stageMs * 2)
  }
  for (const source of store.sources.values()) if (source.status === 'PENDING') ingest(source)
  return {
    async createSource({ path, body }, signal) {
      const study = store.scoped(store.studies, path.id, true)
      // ASSUMPTION(A-006, COVERAGE E07–E10). Prototype never retrieves real URLs or parses PDFs.
      const file = body.kind === 'FILE' ? body.file : undefined
      if (file && file.size > 10_000_000) throw apiError('PAYLOAD_TOO_LARGE', 'PDF, TXT and MD are limited to 10 MB.')
      if (file && !/\.(pdf|txt|md)$/i.test(file.name)) {
        throw apiError('VALIDATION_FAILED', 'Only PDF, TXT and MD uploads are supported.', [{ field: 'file', issue: 'unsupported_extension' }])
      }
      const url = body.kind === 'URL' ? new URL(body.uri) : undefined
      if (url && (url.username || url.password || /^(localhost|127\.|10\.|192\.168\.|169\.254\.|\[)/i.test(url.hostname))) {
        throw apiError('SOURCE_FETCH_BLOCKED', 'The Source URL is blocked.')
      }
      if (url) url.hash = ''
      const raw = file ? await file.arrayBuffer() : new TextEncoder().encode(url?.href)
      const hash = [...new Uint8Array(await crypto.subtle.digest('SHA-256', raw))].map(byte => byte.toString(16).padStart(2, '0')).join('')
      signal?.throwIfAborted()
      store.scoped(store.studies, path.id, true)
      const duplicate = [...store.sources.values()].find(source => source.study_id === study.id && source.content_hash === hash)
      if (duplicate) return duplicate
      const source: Source = {
        id: store.id('src'), workspace_id: study.workspace_id, study_id: study.id, kind: body.kind,
        uri: url?.href ?? `mock://uploads/${encodeURIComponent(file?.name ?? '')}`,
        title: file?.name ?? url?.hostname ?? '', content_hash: hash, status: 'PENDING', bytes: file?.size ?? null,
        fetched_at: null, failure: null, created_at: now(),
      }
      const text = file && /\.(txt|md)$/i.test(file.name) ? new TextDecoder().decode(raw).slice(0, 2000).replace(/[\uD800-\uDBFF]$/, '') : ''
      store.sources.set(source.id, source)
      store.pendingText.set(source.id, text)
      ingest(source)
      return source
    },
    async listSources({ path, query }) {
      store.scoped(store.studies, path.id)
      return paginate([...store.sources.values()].filter(source => source.study_id === path.id), query, path.id)
    },
    async deleteSource({ path }) { removeSource(store, store.scoped(store.sources, path.id, true)) },
    async getSourceChunk({ path }) {
      const source = store.scoped(store.sources, path.id)
      const chunk = store.scoped(store.chunks, path.chunk_id)
      return chunk.source_id === source.id ? chunk : missing()
    },
  }
}
