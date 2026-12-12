import {
  RunEventSchema, RunStatusSchema, type KnownRunEvent, type Node, type ResearchPlan, type Run, type RunEvent, type RunFailure,
  type RunStatus, type Study, type Variant,
} from '../contract/index.ts'
import type { PlansApi, RunsApi } from '../interfaces.ts'
import { apiError, delay } from '../errors.ts'
import { collect, draftPlan, estimate, evidenceChunk, publish } from './artifacts.ts'
import { copy, createdAt, demo, isActive, mockFailures, now, paginate, personal, type MockStore } from './store.ts'

type EventFields = KnownRunEvent extends infer E ? E extends KnownRunEvent ? Pick<E, 'type' | 'node' | 'payload'> : never : never
const terminal = new Set(['run.completed', 'run.failed', 'run.cancelled'])
const approvalWindowMs = 86_400_000

function checkPlan(plan: ResearchPlan) {
  const hypothesisIds = new Set(plan.hypotheses.map(item => item.id))
  const unique = (items: { id: string }[]) => new Set(items.map(item => item.id)).size === items.length
  const issues: { field: string; issue: string }[] = []
  if (!unique(plan.hypotheses)) issues.push({ field: 'plan.hypotheses', issue: 'duplicate_id' })
  if (!unique(plan.questions)) issues.push({ field: 'plan.questions', issue: 'duplicate_id' })
  if (!unique(plan.probes)) issues.push({ field: 'plan.probes', issue: 'duplicate_id' })
  for (const [group, items] of [['questions', plan.questions], ['probes', plan.probes]] as const) {
    items.forEach((item, index) => {
      if (item.hypothesis_id && !hypothesisIds.has(item.hypothesis_id)) issues.push({ field: `plan.${group}.${index}.hypothesis_id`, issue: 'unknown_hypothesis' })
    })
  }
  plan.questions.forEach((question, index) => {
    const options = question.options
    if ((question.kind === 'CHOICE') !== Boolean(options) ||
      (options && new Set(options.map(option => option.trim().toLowerCase())).size !== options.length)) {
      issues.push({ field: `plan.questions.${index}.options`, issue: 'invalid_choices' })
    }
  })
  const { min_personas, size, facets } = plan.panel_spec
  if (min_personas > size) issues.push({ field: 'plan.panel_spec.min_personas', issue: 'exceeds_size' })
  if ((facets.age_min ?? 18) > (facets.age_max ?? 95)) issues.push({ field: 'plan.panel_spec.facets.age_max', issue: 'below_age_min' })
  if (plan.sensitivity.enabled && !plan.sensitivity.variants.length) issues.push({ field: 'plan.sensitivity.variants', issue: 'required' })
  if (issues.length) throw apiError('VALIDATION_FAILED', 'Review the Research Plan fields.', issues)
}

// ASSUMPTION(A-014, planning/06 §5). Prototype advances on timers and uses authored panel inputs.
export function runMocks(store: MockStore): RunsApi & PlansApi {
  const attemptsByUser = new Map<string, number[]>()

  function emit(run: Run, record: EventFields, time = now()) {
    const seq = run.last_seq + 1
    const event = RunEventSchema.parse({
      ...record, id: `${run.id}:${seq}`, seq, schema_version: 1, run_id: run.id, mode: run.mode, ts: time,
    })
    store.events.get(run.id)!.push(event)
    run.last_seq = seq
  }

  function transition(run: Run, to: RunStatus, time = now(), from: RunStatus | null = RunStatusSchema.parse(run.status)) {
    run.status = to
    if (from) run.version++
    emit(run, { type: 'run.status_changed', node: null, payload: { from, to } }, time)
  }

  function node(run: Run, name: Node, state: 'started' | 'completed', time = now()) {
    run.node_states[name] = state === 'started' ? 'RUNNING' : 'COMPLETED'
    if (state === 'started') emit(run, { type: 'node.started', node: name, payload: { node: name } }, time)
    else emit(run, { type: 'node.completed', node: name, payload: { node: name } }, time)
  }

  function failure(run: Run, state: RunStatus, problem: RunFailure, time = now()) {
    run.failure = problem
    if (problem.node) {
      run.node_states[problem.node] = 'FAILED'
      emit(run, { type: 'node.failed', node: problem.node, payload: { node: problem.node, error_code: problem.code } }, time)
    }
    transition(run, state, time)
    emit(run, { type: 'run.failed', node: null, payload: { status: state, failure: problem } }, time)
  }

  function fixtureFailure(run: Run, study: Study, node: Node) {
    const state = store.options.terminalFailure
    if (!state || mockFailures[state].node !== node) return false
    const problem = mockFailures[state]
    const message = study.lang === 'bn' ? 'প্রোটোটাইপ পরীক্ষায় এই ধাপে রান থেমেছে।'
      : 'The prototype stopped at this step to exercise the failure state.'
    failure(run, state, { ...problem, message })
    return true
  }

  function cancel(run: Run) {
    transition(run, 'CANCELLED')
    emit(run, { type: 'run.cancelled', node: null, payload: { status: 'CANCELLED' } })
  }

  function later(run: Run, action: () => void, ms?: number) {
    store.schedule(() => {
      if (!store.runs.has(run.id) || !isActive(run)) return
      if (run.cancel_requested) cancel(run)
      else action()
    }, ms)
  }

  function start(study: Study, input: { seed?: number; budget?: Partial<Run['budget']> }, fixedId?: Run['id'], time = now()) {
    const run: Run = {
      id: fixedId ?? store.id('run'), study_id: study.id, workspace_id: study.workspace_id, created_at: time,
      mode: 'FAKE', status: 'PLANNING', degraded: false, seed: input.seed ?? 42, plan: null, plan_version: 0,
      budget: { max_calls: 420, max_tokens: 150_000, max_wall_s: 300, ...input.budget },
      usage: { used_calls: 0, used_tokens: 0, wall_s: 0 },
      failure: null, cancel_requested: false, replayed_from_run_id: null, version: 1, last_seq: 0, node_states: {},
    }
    store.studySnapshots.set(run.id, structuredClone(study))
    store.runs.set(run.id, run)
    store.events.set(run.id, [])
    transition(run, 'PLANNING', time, null)
    node(run, 'guard', 'started', time)
    return run
  }

  function planning(run: Run, study: Study, time = now()) {
    node(run, 'guard', 'completed', time)
    node(run, 'planner', 'started', time)
    run.plan = estimate(draftPlan(study), study)
    run.plan_version = 1
    node(run, 'planner', 'completed', time)
    transition(run, 'AWAITING_APPROVAL', time)
    emit(run, { type: 'plan.ready', node: 'planner', payload: { plan_version: run.plan_version, estimate: run.plan.estimate } }, time)
  }

  function budget(run: Run, calls: number, time: string) {
    run.usage.used_calls = calls
    run.usage.used_tokens = calls * 320
    emit(run, {
      type: 'budget.updated', node: null, payload: {
        used_calls: calls, used_tokens: calls * 320, max_calls: run.budget.max_calls, max_tokens: run.budget.max_tokens,
      },
    }, time)
  }

  function execution(run: Run, study: Study, seed = false) {
    const time = () => seed ? createdAt : now()
    const started = Date.now() - run.usage.wall_s * 1000
    const defer = (action: () => void) => seed ? action() : later(run, () => {
      run.usage.wall_s = (Date.now() - started) / 1000
      if (run.usage.wall_s >= run.budget.max_wall_s) {
        failure(run, 'BUDGET_EXCEEDED', { code: 'BUDGET_EXCEEDED', message: copy[study.lang].failure }, time())
      } else action()
    })
    const plan = run.plan!
    const total = plan.panel_spec.size * study.scenarios.length
    const cap = Math.min(run.budget.max_calls, Math.floor(run.budget.max_tokens / 320))

    function currentEvidence() {
      const event = store.events.get(run.id)?.find(item => item.type === 'evidence.claims_extracted')
      const ids = event?.payload.source_ids
      return Array.isArray(ids) ? [...store.chunks.values()].find(chunk => ids.includes(chunk.source_id)) : undefined
    }

    function finish() {
      node(run, 'critic', 'completed', time())
      node(run, 'synthesizer', 'started', time())
      node(run, 'synthesizer', 'completed', time())
      node(run, 'publish_gate', 'started', time())
      if (!seed && fixtureFailure(run, study, 'publish_gate')) return
      const brief = publish(store, run, study, time(), currentEvidence(), seed ? run.id.slice(4) : undefined)
      const findings = store.claims.get(run.id)!
      const count = (support: typeof findings[number]['support']) => findings.filter(c => c.support === support).length
      emit(run, {
        type: 'critic.summary', node: 'critic',
        payload: {
          supported: count('SUPPORTED'), partial: count('PARTIAL'), unsupported: count('UNSUPPORTED'),
          contradicted: count('CONTRADICTED'), gaps: brief.validation_plan.length,
        },
      }, time())
      node(run, 'publish_gate', 'completed', time())
      transition(run, 'PUBLISHED', time())
      emit(run, {
        type: 'brief.published', node: 'publish_gate', payload: {
          brief_id: brief.id, claim_counts: {
            EVIDENCE: findings.filter(c => c.type === 'EVIDENCE' && c.support === 'SUPPORTED').length,
            SYNTHETIC: 1, ASSUMPTION: 1,
          },
          withheld_claims: count('UNSUPPORTED') + count('CONTRADICTED'),
        },
      }, time())
      emit(run, { type: 'run.completed', node: null, payload: { status: 'PUBLISHED' } }, time())
    }

    function verify() {
      const requested: Variant[] = plan.sensitivity.enabled ? plan.sensitivity.variants : []
      const variants: Variant[] = ['BASE', ...(cap >= plan.estimate.calls ? requested : [])]
      for (const variant of variants) {
        emit(run, { type: 'panel.progress', node: 'panel_fanout', payload: { completed: total, total, invalid: 0, variant } }, time())
      }
      if (variants.length === 1 && requested.length) {
        emit(run, {
          type: 'robustness.skipped', node: 'robustness',
          payload: { reason: 'BUDGET', estimated_calls: total * requested.length, remaining_calls: cap - total - 4 },
        }, time())
      }
      budget(run, total * variants.length + 4, time())
      node(run, 'panel_fanout', 'completed', time())
      node(run, 'stats', 'started', time())
      if (!seed && fixtureFailure(run, study, 'stats')) return
      const panel = collect(store, run, study, plan, variants, time())
      node(run, 'stats', 'completed', time())
      const question_ids = plan.questions.map(question => question.id)
      emit(run, { type: 'stats.ready', node: 'stats', payload: { question_ids } }, time())
      if (panel.robustness.length) {
        node(run, 'robustness', 'started', time())
        emit(run, { type: 'robustness.ready', node: 'robustness', payload: { question_ids: panel.robustness.map(item => item.question_id) } }, time())
        node(run, 'robustness', 'completed', time())
      }
      transition(run, 'VERIFYING', time())
      node(run, 'critic', 'started', time())
      defer(finish)
    }

    function fanout() {
      node(run, 'evidence_analyst', 'completed', time())
      node(run, 'select_panel', 'completed', time())
      node(run, 'panel_fanout', 'started', time())
      if (!seed && fixtureFailure(run, study, 'panel_fanout')) return
      const chunk = evidenceChunk(store, study)
      emit(run, { type: 'evidence.claims_extracted', node: 'evidence_analyst', payload: { count: chunk ? 1 : 0, source_ids: chunk ? [chunk.source_id] : [] } }, time())
      if (cap < total + 4) {
        const completed = Math.min(cap, total)
        emit(run, { type: 'panel.progress', node: 'panel_fanout', payload: { completed, total, invalid: 0, variant: 'BASE' } }, time())
        budget(run, cap, time())
        failure(run, 'BUDGET_EXCEEDED', { code: 'BUDGET_EXCEEDED', message: copy[study.lang].failure, node: 'panel_fanout' }, time())
        return
      }
      emit(run, { type: 'panel.progress', node: 'panel_fanout', payload: { completed: Math.floor(total / 2), total, invalid: 0, variant: 'BASE' } }, time())
      defer(verify)
    }

    if (run.status === 'VERIFYING') defer(finish)
    else if (run.status === 'RUNNING') defer(run.node_states.panel_fanout === 'RUNNING' ? verify : fanout)
    else defer(() => {
      transition(run, 'RUNNING', time())
      node(run, 'evidence_analyst', 'started', time())
      node(run, 'select_panel', 'started', time())
      defer(fanout)
    })
  }

  function replay(original: Run, fixedId?: Run['id']) {
    const run = structuredClone(original)
    run.id = fixedId ?? store.id('run')
    run.created_at = fixedId ? createdAt : now()
    run.mode = 'REPLAY'
    run.replayed_from_run_id = original.id
    run.version = 1
    const remap = new Map<string, string>([[original.id, run.id]])
    for (const response of store.responses.get(original.id) ?? []) remap.set(response.id, store.id('resp'))
    for (const stat of store.stats.get(original.id)?.stats ?? []) remap.set(stat.id, store.id('st'))
    for (const claim of store.claims.get(original.id) ?? []) {
      remap.set(claim.id, store.id('clm'))
      for (const citation of store.citations.get(claim.id) ?? []) remap.set(citation.id, store.id('cit'))
    }
    const brief = store.briefs.get(original.id)
    if (brief) {
      remap.set(brief.id, store.id('brf'))
      for (const item of brief.contradictions) remap.set(item.id, store.id('ctr'))
    }
    // IDs are fields, never interpolated into written content except for the SSE identity below.
    function remapIds<T>(artifact: T): T {
      if (typeof artifact === 'string') return (remap.get(artifact) ?? artifact) as T
      if (Array.isArray(artifact)) return artifact.map(remapIds) as T
      if (artifact !== null && typeof artifact === 'object') {
        return Object.fromEntries(Object.entries(artifact).map(([key, value]) => [key, remapIds(value)])) as T
      }
      return artifact
    }
    const originalEvents = store.events.get(original.id) ?? []
    store.events.set(run.id, originalEvents.map(event => ({
      ...remapIds(event), id: `${run.id}:${event.seq}`, mode: 'REPLAY',
    })))
    store.runs.set(run.id, run)
    const frozenStudy = store.studySnapshots.get(original.id)
    if (frozenStudy) store.studySnapshots.set(run.id, frozenStudy)
    const panel = store.members.get(original.id)
    const responses = store.responses.get(original.id)
    const stats = store.stats.get(original.id)
    const claims = store.claims.get(original.id)
    if (panel) store.members.set(run.id, remapIds(panel))
    if (responses) store.responses.set(run.id, remapIds(responses))
    if (stats) store.stats.set(run.id, remapIds(stats))
    if (claims) {
      store.claims.set(run.id, remapIds(claims))
      for (const claim of claims) store.citations.set(remap.get(claim.id)!, remapIds(store.citations.get(claim.id) ?? []))
    }
    if (brief) store.briefs.set(run.id, remapIds(brief))
    return run
  }

  function expirePlan(run: Run) {
    const ready = store.events.get(run.id)?.at(-1)
    const elapsed = ready ? Date.now() - Date.parse(ready.ts) : 0
    later(run, () => { if (run.status === 'AWAITING_APPROVAL') cancel(run) }, Math.max(0, approvalWindowMs - elapsed))
  }

  function queuePlanning(run: Run, study: Study) {
    later(run, () => {
      if (fixtureFailure(run, study, 'guard')) return
      // ASSUMPTION(A-014, BR-7). This deterministic example models policy refusal without a classifier.
      if (/clinical efficacy|medical efficacy|voter persuasion|credit eligibility/i.test(study.decision_question)) {
        const message = study.lang === 'bn' ? 'এই সিদ্ধান্তের জন্য গবেষণা চালানো অনুমোদিত নয়।' : 'This decision is outside the supported research policy.'
        failure(run, 'FAILED_POLICY', { code: 'POLICY_REFUSED', message, node: 'guard' })
        return
      }
      if (fixtureFailure(run, study, 'planner')) return
      planning(run, store.studySnapshots.get(run.id)!)
      expirePlan(run)
    })
  }

  if (store.restore()) {
    for (const run of store.runs.values()) {
      if (!isActive(run) || run.workspace_id === demo.id) continue
      const study = store.studySnapshots.get(run.id)
      if (!study) continue
      if (run.cancel_requested) later(run, () => cancel(run))
      else if (run.status === 'PLANNING') queuePlanning(run, study)
      else if (run.status === 'AWAITING_APPROVAL') expirePlan(run)
      else execution(run, study)
    }
  } else {
    for (const [study, id] of [
      [store.seedStudy('en', demo.id, 'DemoEN'), 'run_DemoEN'],
      [store.seedStudy('bn', demo.id, 'DemoBN'), 'run_DemoBN'],
      [store.seedStudy('en', personal.id, 'PersonalEN'), 'run_PersonalEN'],
    ] as const) {
      const run = start(study, {}, id, createdAt)
      planning(run, study, createdAt)
      transition(run, 'QUEUED', createdAt)
      execution(run, study, true)
      if (id === 'run_DemoBN') replay(run, 'run_DemoReplayBN')
    }
    const failedStudy = store.seedStudy('bn', demo.id, 'DemoBudget')
    const failedRun = start(failedStudy, { budget: { max_calls: 5 } }, 'run_DemoBudget', createdAt)
    planning(failedRun, failedStudy, createdAt)
    transition(failedRun, 'QUEUED', createdAt)
    failedRun.degraded = true
    emit(failedRun, {
      type: 'model.degraded', node: 'panel_fanout', payload: { from_provider: 'mock-primary', to_provider: 'mock-secondary', reason: 'RATE_LIMIT' },
    }, createdAt)
    execution(failedRun, failedStudy, true)
    const planStudy = store.seedStudy('bn', demo.id, 'DemoPlanBN')
    planning(start(planStudy, {}, 'run_DemoPlanBN', createdAt), planStudy, createdAt)
  }

  function once(ws: string, key: string, request: unknown, action: () => Run) {
    const scope = `${ws}:${key}`
    const time = Date.now()
    for (const [id, entry] of store.idempotency) if (time - entry.time >= approvalWindowMs) store.idempotency.delete(id)
    const prior = store.idempotency.get(scope)
    if (prior) {
      if (JSON.stringify(prior.request) !== JSON.stringify(request)) {
        throw apiError('INVALID_STATE', 'This idempotency key was already used for another request.')
      }
      return prior.result
    }
    const result = action()
    store.idempotency.set(scope, { request, result: structuredClone(result), time })
    return result
  }

  function writableRun(id: string) {
    const run = store.scoped(store.runs, id, true)
    if (run.mode === 'REPLAY') throw apiError('INVALID_STATE', 'Replay Runs are read-only.')
    return run
  }

  async function* stream(run: Run, cursor: number, speed: number, signal?: AbortSignal): AsyncGenerator<RunEvent> {
    let previousTime: number | undefined
    while (!signal?.aborted) {
      store.scoped(store.runs, run.id)
      const events = store.events.get(run.id)!
      for (const event of events.slice(cursor)) {
        const eventTime = Date.parse(event.ts)
        if (run.mode === 'REPLAY' && previousTime !== undefined) {
          const wait = (eventTime - previousTime || store.stageMs / 10) / speed
          try { await delay(wait, signal) } catch { if (signal?.aborted) return; throw Error('Replay wait failed.') }
          store.scoped(store.runs, run.id)
        }
        if (signal?.aborted) return
        previousTime = eventTime
        cursor = event.seq
        yield structuredClone(event)
        if (terminal.has(event.type)) return
      }
      if (!isActive(run) && cursor >= run.last_seq) return
      try { await delay(Math.max(10, store.stageMs / 4), signal) } catch { if (signal?.aborted) return; throw Error('Event wait failed.') }
    }
  }

  return {
    async createRun({ path, body, headers }) {
      const study = store.scoped(store.studies, path.id, true)
      return once(study.workspace_id, headers['Idempotency-Key'], ['create', path.id, body], () => {
        if ([...store.runs.values()].some(run => run.workspace_id === study.workspace_id && isActive(run))) {
          throw apiError('ACTIVE_RUN_EXISTS', 'The workspace already has an active Run.')
        }
        const userId = store.me().user.id
        const recent = (attemptsByUser.get(userId) ?? []).filter(t => Date.now() - t < 3_600_000)
        if (recent.length >= 5) throw apiError('RATE_LIMITED', 'Run limit reached.', [], Math.ceil((recent[0] + 3_600_000 - Date.now()) / 1000))
        attemptsByUser.set(userId, [...recent, Date.now()])
        const run = start(study, body)
        queuePlanning(run, study)
        return run
      })
    },
    async listRuns({ path, query }) {
      store.scoped(store.studies, path.id)
      const list = [...store.runs.values()].filter(run => run.study_id === path.id)
        .map(({ id, study_id, status, mode, degraded, created_at }) => ({ id, study_id, status, mode, degraded, created_at }))
      return paginate(list, query, path.id)
    },
    async getRun({ path }) { return store.scoped(store.runs, path.id) },
    async approveRun({ path, body, headers }) {
      const run = writableRun(path.id)
      return once(run.workspace_id, headers['Idempotency-Key'], ['approve', path.id, body], () => {
        if (run.plan_version !== body.plan_version) throw apiError('VERSION_CONFLICT', 'Refresh the Research Plan before approving.')
        if (run.status !== 'AWAITING_APPROVAL' || run.cancel_requested) throw apiError('INVALID_STATE', 'The Run is not awaiting approval.')
        checkPlan(body.plan)
        const study = store.studySnapshots.get(run.id)!
        const next = estimate(body.plan, study)
        if (JSON.stringify(next) !== JSON.stringify(run.plan)) run.plan_version++
        run.plan = next
        transition(run, 'QUEUED')
        execution(run, study)
        return run
      })
    },
    async cancelRun({ path, headers }) {
      const run = writableRun(path.id)
      return once(run.workspace_id, headers['Idempotency-Key'], ['cancel', path.id], () => {
        if (!isActive(run)) throw apiError('INVALID_STATE', 'The Run is already terminal.')
        run.cancel_requested = true
        run.version++
        later(run, () => cancel(run))
        return run
      })
    },
    async replayRun({ path, headers }) {
      const original = writableRun(path.id)
      return once(original.workspace_id, headers['Idempotency-Key'], ['replay', path.id], () => {
        if (isActive(original)) throw apiError('INVALID_STATE', 'A Run must finish before it can be replayed.')
        return replay(original)
      })
    },
    async streamRunEvents({ path, query, headers }, signal) {
      const run = store.scoped(store.runs, path.id)
      const lastId = headers?.['Last-Event-ID']
      if (lastId && !lastId.startsWith(run.id + ':')) throw apiError('VALIDATION_FAILED', 'Last-Event-ID belongs to another Run.')
      if (query?.speed && run.mode !== 'REPLAY') throw apiError('VALIDATION_FAILED', 'Speed applies only to replay streams.')
      const cursor = lastId ? Number(lastId.split(':')[1]) : query?.after_seq ?? 0
      if (cursor > run.last_seq) throw apiError('VALIDATION_FAILED', 'The cursor is beyond the current Run sequence.')
      return stream(run, cursor, query?.speed ?? 1, signal)
    },
  }
}
