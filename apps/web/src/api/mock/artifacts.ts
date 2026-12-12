import type {
  Brief, Citation, Claim, ClaimType, Interval, Language, PanelMember, PanelResponse, PanelStats, PanelStat, ResearchPlan, Run, Section, Study, Variant,
} from '../contract/index.ts'
import { copy, packs, type MockStore } from './store.ts'

export function evidenceChunk(store: MockStore, study: Study) {
  return [...store.chunks.values()].find(chunk => {
    const source = store.sources.get(chunk.source_id)
    return source?.study_id === study.id && source.status === 'READY'
  })
}

export function draftPlan(study: Study): ResearchPlan {
  const words = copy[study.lang]
  return {
    hypotheses: [{ id: 'h1', text: words.hypothesis }],
    panel_spec: { size: 8, min_personas: 4, facets: { ...study.market } },
    questions: [{ id: 'q1', hypothesis_id: 'h1', kind: 'LIKERT5', text: words.question, paraphrase: words.paraphrase }],
    evidence_queries: [words.query], probes: [{ id: 'p1', hypothesis_id: 'h1', text: words.probe }],
    sensitivity: { enabled: study.scenarios.length > 1, variants: study.scenarios.length > 1 ? ['PARAPHRASE', 'REORDER'] : [] },
    estimate: { calls: 0, tokens: 0 },
  }
}

export function estimate(plan: ResearchPlan, study: Study) {
  const calls = plan.panel_spec.size * study.scenarios.length * (1 + (plan.sensitivity.enabled ? plan.sensitivity.variants.length : 0)) + 4
  return { ...plan, estimate: { calls, tokens: calls * 320 } }
}

function random(seed: number) {
  let state = seed >>> 0
  return () => {
    state = (Math.imul(1664525, state) + 1013904223) >>> 0
    return state / 0x100000000
  }
}

const average = (values: number[]) => values.reduce((sum, value) => sum + value, 0) / values.length

function interval(values: number[], seed: number): Interval {
  const draw = random(seed)
  const samples = Array.from({ length: 2000 }, () => average(values.map(() => values[Math.floor(draw() * values.length)])))
    .sort((a, b) => a - b)
  return { mean: average(values), lo: samples[49], hi: samples[1949], level: 0.95 }
}

export function collect(store: MockStore, run: Run, study: Study, plan: ResearchPlan, variants: Variant[], time: string) {
  const words = copy[study.lang]
  const record = { run_id: run.id, workspace_id: run.workspace_id, created_at: time }
  const pack = packs[study.lang]
  const panel: PanelMember[] = Array.from({ length: plan.panel_spec.size }, (_, index) => {
    const persona_id = `per_Prototype${String(index + 1).padStart(2, '0')}` as const
    const age_min = plan.panel_spec.facets.age_min ?? study.market.age_min
    const age_max = plan.panel_spec.facets.age_max ?? study.market.age_max
    return {
      ...record, persona_id, pack_id: pack.id, rank: index + 1, score: 1 - index / 100,
      selection_meta: { manifest_hash: pack.manifest.manifest_hash },
      card: {
        persona_id, pack_id: pack.id, region_label: pack.manifest.region_label,
        fields: {
          occupation: { value: words.occupations[index % words.occupations.length], provenance: 'SYNTHETIC' },
          age: { value: age_min + (index * 7) % (age_max - age_min + 1), provenance: 'SYNTHETIC' },
          schedule: { value: words.notes, provenance: 'SYNTHETIC' },
        },
      },
    }
  })
  const results: PanelResponse[] = []
  const stats: PanelStat[] = []
  const robustness: PanelStats['robustness'] = []
  const draw = random(run.seed)
  const stat = { ...record, n: panel.length }
  function addStat<T extends PanelStat>(item: Omit<T, 'id'>): T {
    const result = { ...item, id: store.id('st') } as T
    stats.push(result)
    return result
  }
  for (const question of plan.questions) {
    const deltas: Extract<PanelStat, { kind: 'DELTA' }>[] = []
    for (const variant of variants) {
      const series: number[][] = []
      for (const scenario of study.scenarios) {
        const likert = panel.map((member) => {
          const value = Math.min(5, 1 + Math.floor(draw() * 4) + (scenario.position === 2 ? 1 : 0))
          const question_id = question.id
          const answer = question.kind === 'LIKERT5' ? { question_id, likert: value }
            : question.kind === 'CHOICE' ? { question_id, choice: question.options![(member.rank + scenario.position) % question.options!.length] }
              : { question_id, text: words.notes }
          results.push({
            ...record, id: store.id('resp'), persona_id: member.persona_id, scenario_id: scenario.id,
            question_id, variant, answer, valid: true, model_call_id: null,
          })
          return value
        })
        const scope = { ...stat, question_id: question.id, scenario_id: scenario.id, variant }
        if (question.kind !== 'OPEN') {
          const counts: Record<string, number> = Object.create(null)
          const rows = results.slice(-panel.length)
          for (const row of rows) {
            const label = String(row.answer?.choice ?? row.answer?.likert)
            counts[label] = (counts[label] ?? 0) + 1
          }
          addStat({ ...scope, kind: 'DIST', value: { counts } })
          const scale = question.kind === 'LIKERT5' ? 5 : question.options!.length
          const entropy_norm = -Object.values(counts).reduce((sum, count) => {
            const p = count / panel.length
            return sum + p * Math.log(p)
          }, 0) / Math.log(scale)
          addStat({ ...scope, kind: 'DIVERSITY', value: { entropy_norm: Math.min(1, Math.max(0, entropy_norm)), warn: entropy_norm < 0.35 } })
        }
        if (question.kind === 'LIKERT5') {
          series.push(likert)
          addStat({ ...scope, kind: 'CI', value: interval(likert, run.seed) })
        }
      }
      if (series.length >= 2) {
        deltas.push(addStat<Extract<PanelStat, { kind: 'DELTA' }>>({
          ...stat, question_id: question.id, scenario_id: null, variant, kind: 'DELTA',
          value: { ...interval(series[1].map((value, i) => value - series[0][i]), run.seed), a: study.scenarios[0].id, b: study.scenarios[1].id },
        }))
      }
    }
    if (deltas.length > 1) {
      const [base, ...alternates] = deltas
      const sign = Math.sign(base.value.mean)
      const flipped = alternates.filter(delta => Math.sign(delta.value.mean) * sign < 0)
      const verdict = flipped.length ? 'FRAGILE'
        : alternates.every(delta => Math.sign(delta.value.mean) === sign) && (base.value.lo > 0 || base.value.hi < 0) ? 'STABLE' : 'INCONCLUSIVE'
      robustness.push({
        question_id: question.id, verdict, base_delta_stat_id: base.id,
        variants_checked: alternates.map(delta => delta.variant), flipped_in: flipped.map(delta => delta.variant),
      })
    }
  }
  store.members.set(run.id, panel)
  store.responses.set(run.id, results)
  const panelStats = { seed: run.seed, n_valid: results.length, n_invalid: 0, stats, robustness }
  store.stats.set(run.id, panelStats)
  return panelStats
}

export function publish(store: MockStore, run: Run, study: Study, time: string, chunk: ReturnType<typeof evidenceChunk>, fixedSuffix?: string) {
  const lang: Language = study.lang
  const words = copy[lang]
  const record = { run_id: run.id, workspace_id: run.workspace_id, created_at: time }
  const claims: (Claim & { section: Section })[] = []
  function claim(type: ClaimType, section: Section, text: string, node: Claim['node'], robustness: Claim['robustness'] = null,
    support: Claim['support'] = type === 'ASSUMPTION' ? 'PARTIAL' : 'SUPPORTED') {
    const result = {
      ...record, id: fixedSuffix ? `clm_${fixedSuffix}${claims.length + 1}` : store.id('clm'),
      type, section, text, node, robustness, support,
    } satisfies Claim
    claims.push(result)
    return result
  }
  function cite(item: Claim, target: Pick<Citation, 'target_kind' | 'target_id' | 'quote' | 'char_start' | 'char_end'>) {
    store.citations.set(item.id, [{
      ...target, claim_id: item.id, id: store.id('cit'), created_at: time,
    } as Citation])
  }
  let evidence: Claim | undefined
  if (chunk && store.chunks.has(chunk.id)) {
    const quote = [...chunk.text].slice(0, 260).join('')
    evidence = claim('EVIDENCE', 'EVIDENCE', quote, 'evidence_analyst')
    cite(evidence, { target_kind: 'CHUNK', target_id: chunk.id, quote, char_start: chunk.char_start, char_end: chunk.char_start + [...quote].length })
  }
  const panelStats = store.stats.get(run.id)
  const mean = panelStats?.stats.find(s => s.kind === 'CI' && s.variant === 'BASE')
  const response = store.responses.get(run.id)?.[0]
  if (mean?.kind === 'CI') {
    const scenario = study.scenarios.find(s => s.id === mean.scenario_id)!.label
    const fmt = new Intl.NumberFormat(lang, { maximumFractionDigits: 2 })
    const result = claim('SYNTHETIC', 'PANEL', lang === 'bn'
      ? `অনুকরণে “${scenario}” বিকল্পের গড় স্কোর পাঁচের মধ্যে ${fmt.format(mean.value.mean)}। এতে ${fmt.format(mean.n)}টি কল্পিত পারসোনা অংশ নিয়েছে।`
      : `In the simulation, the mean score for “${scenario}” was ${fmt.format(mean.value.mean)} out of 5 across ${mean.n} fictional personas.`,
    'stats', panelStats?.robustness.find(r => r.question_id === mean.question_id)?.verdict)
    cite(result, { target_kind: 'PANEL_STAT', target_id: mean.id, quote: null, char_start: null, char_end: null })
  } else if (response) {
    const answer = response.answer?.text ?? response.answer?.choice ?? ''
    const result = claim('SYNTHETIC', 'PANEL', lang === 'bn' ? `কল্পিত পারসোনার উত্তর: ${answer}` : `Fictional persona answer: ${answer}`, 'panel_fanout')
    cite(result, { target_kind: 'RESPONSE', target_id: response.id, quote: answer, char_start: null, char_end: null })
  }
  const assumption = claim('ASSUMPTION', 'ASSUMPTIONS', words.assumption, 'synthesizer')
  const contradiction = fixedSuffix?.startsWith('Demo') && evidence ? claim(
    'ASSUMPTION', 'CONTRADICTIONS',
    lang === 'bn' ? 'ধারণা ছিল দোকান বন্ধ হওয়া পর্যন্ত বুকিংয়ের বাক্স ধরে রাখা হবে।'
      : 'The study assumed reservations were held until the counter closed.',
    'critic', null, 'CONTRADICTED',
  ) : undefined
  const withheld = fixedSuffix?.startsWith('Demo') ? claim(
    'EVIDENCE', 'LIMITATIONS',
    lang === 'bn' ? 'দেরিতে এসে কতজন বাক্স সংগ্রহ করেন, তার কোনো উৎস পাওয়া যায়নি।'
      : 'The prototype has no resolving source for the number of late pickups.',
    'critic', null, 'UNSUPPORTED',
  ) : undefined
  const brief: Brief = {
    ...record, id: fixedSuffix ? `brf_${fixedSuffix}` : store.id('brf'), published_at: time, disclaimer: words.disclaimer,
    sections: claims.map(item => ({ key: item.section, claim_ids: [item.id], text: item.text })),
    validation_plan: [assumption, ...(contradiction ? [contradiction] : []), ...(withheld ? [withheld] : [])]
      .map(item => ({ claim_id: item.id, test_type: 'INTERVIEW', description: words.validation })),
    contradictions: evidence && contradiction ? [{
      ...record, id: store.id('ctr'), claim_a_id: evidence.id, claim_b_id: contradiction.id,
      explanation: lang === 'bn' ? 'পরিচালনা নোটে বুকিং ধরে রাখার সময় পনেরো মিনিট।'
        : 'The operating note specifies a 15-minute hold, which conflicts with the all-day assumption.',
    }] : [],
  }
  store.claims.set(run.id, claims)
  store.briefs.set(run.id, brief)
  return brief
}
