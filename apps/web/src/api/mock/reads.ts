import type { ResolvedCitation } from '../contract/index.ts'
import type { AboutApi, BriefsApi, EvidenceApi, PersonasApi } from '../interfaces.ts'
import { apiError } from '../errors.ts'
import { copy, missing, now, packs, paginate, type MockStore } from './store.ts'

export function claimMocks(store: MockStore): Pick<EvidenceApi, 'listClaims' | 'getClaim'> {
  return {
    async listClaims({ path, query = {} }) {
      store.scoped(store.runs, path.id)
      const { type, support, robustness, section } = query
      const list = (store.claims.get(path.id) ?? []).filter(item =>
        (!type || item.type === type) && (!support || item.support === support) &&
        (!robustness || item.robustness === robustness) && (!section || item.section === section))
      return paginate(list, query, [path.id, type, support, robustness, section])
    },
    async getClaim({ path }) {
      store.me()
      // The claim is read by its own identifier, and the store keeps an index
      // of them. Flattening the whole table and scanning it made the cost of
      // a claim grow with the size of the table, and the brief route asks
      // for one claim at a time.
      const item = store.claimById(path.id) ?? missing()
      store.workspace(item.workspace_id)
      // A claim may cite a statistic from the panel. The panel is built the
      // first time something reads it, and a claim that cites one reads one,
      // so the citation has a target to resolve.
      store.panel(item.run_id)
      const citations = (store.citations.get(item.id) ?? []).map((citation): ResolvedCitation => {
        if (citation.target_kind === 'CHUNK') {
          const target = store.chunks.get(citation.target_id)
          return { ...citation, target: target?.workspace_id === item.workspace_id ? target : null }
        }
        if (citation.target_kind === 'PANEL_STAT') {
          const target = store.stats.get(item.run_id)?.stats.find(stat => stat.id === citation.target_id) ?? null
          return { ...citation, target }
        }
        const target = store.responses.get(item.run_id)?.find(response => response.id === citation.target_id) ?? null
        return { ...citation, target }
      })
      return { ...item, citations }
    },
  }
}

export function briefMocks(store: MockStore): BriefsApi {
  function read(runId: string) {
    const run = store.scoped(store.runs, runId)
    return store.briefs.get(run.id) ?? missing()
  }
  return {
    async getBrief({ path }) { return read(path.id) },
    async getBriefMarkdown({ path }) {
      const brief = read(path.id)
      const run = store.scoped(store.runs, path.id)
      const study = store.studySnapshots.get(run.id)!
      const pack = packs[study.lang].manifest
      const claimMap = new Map((store.claims.get(run.id) ?? []).map(claim => [claim.id, claim]))
      const sections = brief.sections.map(section => {
        const annotations = section.claim_ids.map(id => {
          const claim = claimMap.get(id)!
          const targets = (store.citations.get(id) ?? []).map(c => `${c.target_kind} ${c.target_id}`)
          return `- ${claim.type} · ${claim.support} · ${id}${targets.length ? ` (${targets.join(', ')})` : ''}`
        })
        return [section.text, ...annotations].join('\n')
      })
      const validation = brief.validation_plan.map(test => `- ${test.test_type} · ${test.description} (${test.claim_id})`)
      return [`# ${study.title}`, brief.disclaimer, ...sections, validation.join('\n'), pack.attribution, pack.modification_notice].join('\n\n')
    },
  }
}

export function personaMocks(store: MockStore): PersonasApi {
  const rate = new Map<string, number[]>()
  return {
    async listPanel({ path, query = {} }) {
      store.scoped(store.runs, path.id)
      // The panel is built the first time something reads it. The store owns
      // the builder, and building it here means the members are there.
      store.panel(path.id)
      const list = (store.members.get(path.id) ?? []).filter(item => !query.persona_id || item.persona_id === query.persona_id)
      return paginate(list, query, [path.id, query.persona_id])
    },
    async getPanelStats({ path }) {
      const run = store.scoped(store.runs, path.id)
      store.panel(path.id)
      return store.stats.get(path.id) ?? { seed: run.seed, n_valid: 0, n_invalid: 0, stats: [], robustness: [] }
    },
    async listPanelResponses({ path, query = {} }) {
      store.scoped(store.runs, path.id)
      store.panel(path.id)
      const { persona_id, scenario_id, variant } = query
      const list = (store.responses.get(path.id) ?? []).filter(item =>
        (!persona_id || item.persona_id === persona_id) && (!scenario_id || item.scenario_id === scenario_id)
        && (!variant || item.variant === variant))
      return paginate(list, query, [path.id, persona_id, scenario_id, variant])
    },
    async createInterview({ path, body }) {
      const run = store.scoped(store.runs, path.id, true)
      if (run.status !== 'PUBLISHED' || run.mode === 'REPLAY') throw apiError('INVALID_STATE', 'Interview requires a published original Run.')
      store.panel(run.id)
      if (!store.members.get(run.id)?.some(member => member.persona_id === path.pid)) missing()
      const interview = {
        id: store.id('int'), run_id: run.id, workspace_id: run.workspace_id, persona_id: path.pid, probe: body.probe, created_at: now(),
      }
      store.interviews.set(interview.id, interview)
      store.turns.set(interview.id, [])
      return interview
    },
    async createInterviewTurn({ path, body }) {
      const interview = store.scoped(store.interviews, path.iid, true)
      const run = store.scoped(store.runs, interview.run_id)
      const study = store.studySnapshots.get(run.id)!
      const turns = store.turns.get(interview.id)!
      const userId = store.me().user.id
      const time = Date.now()
      const recent = (rate.get(userId) ?? []).filter(t => time - t < 3_600_000)
      if (recent.length >= 60) throw apiError('RATE_LIMITED', 'Interview limit reached.', [], Math.ceil((recent[0] + 3_600_000 - time) / 1000))
      rate.set(userId, [...recent, time])
      const record = {
        interview_id: interview.id, workspace_id: interview.workspace_id, run_id: interview.run_id, created_at: now(),
        type: 'SYNTHETIC', drift_flag: false, model_call_id: null,
      } as const
      const answer = {
        ...record, id: store.id('trn'), ordinal: turns.length + 2, role: 'PERSONA', text: copy[study.lang].notes,
      } as const
      turns.push({ ...record, id: store.id('trn'), ordinal: turns.length + 1, role: 'USER', text: body.text }, answer)
      return answer
    },
  }
}

export function aboutMocks(store: MockStore): AboutApi {
  return {
    async getAbout({ query }) {
      store.me()
      const lang = query?.lang ?? 'en'
      return {
        lang, method: lang === 'bn' ? 'পরিকল্পনা অনুমোদনের পরে প্রমাণ ও অনুকরণ যাচাই করে গবেষণা সংক্ষিপ্তসার তৈরি হয়।'
          : 'After plan approval, verified evidence and simulation outputs inform a decision brief.',
        limitations: [copy[lang].disclaimer], persona_packs: [packs[lang]],
      }
    },
  }
}
