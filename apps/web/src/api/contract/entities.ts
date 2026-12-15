import { z } from 'zod'
import { AnswerSchema, ResearchPlanSchema, ToolPersonaCardSchema, ToolVariantSchema } from './agent.generated.ts'
import { NodeSchema, RunFailureCodeSchema, RunFailureSchema, RunModeSchema, RunStatusSchema } from './events.generated.ts'

/**
 * The schema for a resource identifier of one kind.
 *
 * The identifier is a fixed prefix, an underscore, and one or more letters or
 * digits. A regular expression states that directly. The schema it replaced
 * used a template literal, which is the slowest shape Zod has: it parses the
 * value piece by piece and keeps the parts in a list. Every response the
 * application reads is checked against these, and the brief carries an
 * identifier for the brief, for the run, for the workspace and for every
 * claim and citation it holds, so the difference was several hundred
 * milliseconds of main thread time on a throttled processor.
 *
 * The regular expression is built once per kind and then reused.
 */
const resourceIdSchemas = new Map<string, z.ZodType>()

export function resourceId<Prefix extends string>(prefix: Prefix) {
  const cached = resourceIdSchemas.get(prefix)
  if (cached) return cached as ReturnType<typeof buildResourceId<Prefix>>
  const schema = buildResourceId(prefix)
  resourceIdSchemas.set(prefix, schema)
  return schema
}

function buildResourceId<Prefix extends string>(prefix: Prefix) {
  return z.string().regex(new RegExp(`^${prefix}_[0-9A-Za-z]+$`)) as unknown as ReturnType<typeof buildResourceIdShape<Prefix>>
}

function buildResourceIdShape<Prefix extends string>(prefix: Prefix) {
  return z.templateLiteral([`${prefix}_` as `${Prefix}_`, z.string().regex(/[0-9A-Za-z]+/)])
}

export const TimestampSchema = z.iso.datetime({ offset: true })
export const VersionSchema = z.int().min(1)
export const LanguageSchema = z.enum(['en', 'bn'])
export const RoleSchema = z.enum(['visitor', 'founder', 'judge'])
export const WorkspaceKindSchema = z.enum(['PERSONAL', 'DEMO'])
// The display wrapper lives in its own module so that modules needing only the
// wrapper do not pull in every entity schema.
import { displayEnum } from './display-enum.ts'
export { displayEnum }
export const UserSchema = z.object({ id: resourceId('usr'), firebase_uid: z.string(), email: z.email(), created_at: TimestampSchema.optional() })
export const WorkspaceSchema = z.object({
  id: resourceId('ws'), owner_user_id: resourceId('usr').nullable(), kind: WorkspaceKindSchema,
  name: z.string(), created_at: TimestampSchema.optional(),
})
export const MeSchema = z.object({ user: UserSchema, workspaces: z.array(WorkspaceSchema) })

const marketRecord = z.object({
  region: z.string().max(80), age_min: z.int().min(18).max(95), age_max: z.int().min(18).max(95),
  occupation_keywords: z.array(z.string().min(1).max(60)).max(10),
})
const ageOrder = { path: ['age_max'], message: 'Must be at least age_min' }
export const MarketSchema = marketRecord.extend({ region: z.string().max(80).min(1) })
  .refine(market => market.age_min <= market.age_max, ageOrder)
// A stored Study may have no region. The form still asks for one before saving.
const StoredMarketSchema = marketRecord.refine(market => market.age_min <= market.age_max, ageOrder)
export const ScenarioInputSchema = z.object({ label: z.string().min(1), description: z.string(), id: resourceId('scn').optional() })
export const ScenarioSchema = ScenarioInputSchema.required().extend({
  study_id: resourceId('std'), position: z.int().min(1).max(3), created_at: TimestampSchema,
})
export const StudyCreateSchema = z.object({
  title: z.string().min(1).max(120), decision_question: z.string().min(15).max(500), context: z.string().max(4000),
  market: MarketSchema,
  // ASSUMPTION(A-005, COVERAGE E02–E05)
  lang: LanguageSchema.optional(),
  persona_pack_id: z.string().min(1).optional(),
  scenarios: z.array(ScenarioInputSchema.omit({ id: true })).min(1).max(3),
})
export const StudyPatchSchema = StudyCreateSchema.extend({
  scenarios: z.array(ScenarioInputSchema).min(1).max(3),
}).partial()
export const StudySchema = StudyCreateSchema.extend({
  id: resourceId('std'), workspace_id: resourceId('ws'), version: VersionSchema,
  market: StoredMarketSchema,
  lang: LanguageSchema, persona_pack_id: z.string(), scenarios: z.array(ScenarioSchema).min(1).max(3),
  created_at: TimestampSchema, updated_at: TimestampSchema,
})
export const RunSummarySchema = z.object({
  id: resourceId('run'), study_id: resourceId('std'), status: displayEnum(RunStatusSchema.options), mode: displayEnum(RunModeSchema.options),
  degraded: z.boolean(), created_at: TimestampSchema,
})
export const StudySummarySchema = StudySchema.omit({ context: true, scenarios: true, market: true }).extend({
  decision_question: z.string().optional(),
  latest_run: RunSummarySchema.nullable(),
})

export const SourceKindSchema = z.enum(['URL', 'FILE', 'SEARCH'])
export const SourceStatusSchema = z.enum(['PENDING', 'READY', 'FAILED'])
export const SourceSchema = z.object({
  id: resourceId('src'), workspace_id: resourceId('ws'), study_id: resourceId('std'), kind: SourceKindSchema,
  uri: z.string(), title: z.string(), content_hash: z.string().nullable(), status: SourceStatusSchema,
  bytes: z.int().nonnegative().nullable(), fetched_at: TimestampSchema.nullable(), created_at: TimestampSchema,
  // ASSUMPTION(A-006, COVERAGE E07–E10)
  failure: z.object({ code: z.string(), message: z.string() }).nullable(),
})
export const SourceChunkSchema = z.object({
  id: resourceId('chk'), source_id: resourceId('src'), workspace_id: resourceId('ws'),
  ordinal: z.int().nonnegative(), text: z.string(), char_start: z.int().nonnegative(), char_end: z.int().nonnegative(),
  created_at: TimestampSchema,
})
export const SourceUrlSchema = z.object({ kind: z.literal('URL'), uri: z.url({ protocol: /^https?$/ }) })
export const SourceFileSchema = z.object({ kind: z.literal('FILE'), file: z.file() })
export const SourceCreateSchema = z.discriminatedUnion('kind', [SourceUrlSchema, SourceFileSchema])

// ASSUMPTION(A-007, planning/06 §2, §4)
export const BudgetSchema = z.object({
  max_calls: z.int().positive(), max_tokens: z.int().positive(), max_wall_s: z.int().positive().optional(),
})
export const BudgetOverrideSchema = BudgetSchema.partial()
export const UsageSchema = z.object({
  used_calls: z.int().nonnegative(), used_tokens: z.int().nonnegative(), wall_s: z.number().nonnegative().optional(),
})
export const RunCreateSchema = z.object({
  mode: z.literal('LIVE').optional(), seed: z.int().optional(), budget: BudgetOverrideSchema.optional(),
})
export const RunApproveSchema = z.object({ plan: ResearchPlanSchema, plan_version: VersionSchema })
export const NodeStatusSchema = z.enum(['PENDING', 'RUNNING', 'COMPLETED', 'FAILED'])
export const RunSchema = RunSummarySchema.extend({
  workspace_id: resourceId('ws'), seed: z.int(), plan: ResearchPlanSchema.nullable(), plan_version: z.int().nonnegative(),
  budget: BudgetSchema, usage: UsageSchema, failure: RunFailureSchema.nullable(), cancel_requested: z.boolean(),
  replayed_from_run_id: resourceId('run').nullable(), version: VersionSchema, last_seq: z.int().nonnegative(),
  node_states: z.object(Object.fromEntries(NodeSchema.options.map(node => [node, displayEnum(NodeStatusSchema.options).optional()]))),
})

export const ProvenanceSchema = z.enum(['OBSERVED', 'INFERRED', 'SYNTHETIC'])
export const VariantSchema = ToolVariantSchema
export const PersonaCardSchema = ToolPersonaCardSchema
// ASSUMPTION(A-008, COVERAGE E22–E24, E27)
export const PersonaPackManifestSchema = z.object({
  dataset: z.string(), dataset_url: z.url(), license: z.string(), attribution: z.string(), modification_notice: z.string(),
  region_label: z.string(), proxy_for: z.string().nullable(), manifest_hash: z.string(),
})
export const PersonaPackSchema = z.object({
  id: z.string(), version: z.string(), dataset_revision: z.string(), manifest: PersonaPackManifestSchema,
  uri: z.string(), active: z.boolean(), created_at: TimestampSchema,
})
const runRecord = { run_id: resourceId('run'), workspace_id: resourceId('ws'), created_at: TimestampSchema }
export const PanelMemberSchema = z.object({
  ...runRecord, persona_id: resourceId('per'), pack_id: z.string(), rank: z.int().positive(), score: z.number(),
  card: PersonaCardSchema,
  selection_meta: z.object({ manifest_hash: z.string() }).catchall(z.unknown()),
})
export const PanelResponseSchema = z.object({
  ...runRecord, id: resourceId('resp'), persona_id: resourceId('per'), scenario_id: resourceId('scn'),
  question_id: z.string(), variant: VariantSchema, answer: AnswerSchema.nullable(), valid: z.boolean(),
  model_call_id: resourceId('mc').nullable(),
})
export const IntervalSchema = z.object({ mean: z.number(), lo: z.number(), hi: z.number(), level: z.number().gt(0).lte(1) })
const statRecord = {
  ...runRecord, id: resourceId('st'), question_id: z.string(),
  scenario_id: resourceId('scn').nullable(), variant: VariantSchema, n: z.int().nonnegative(),
}
export const PanelStatKindSchema = z.enum(['DIST', 'CI', 'DELTA', 'DIVERSITY'])
export const PanelStatSchema = z.discriminatedUnion('kind', [
  z.object({ ...statRecord, kind: z.literal('DIST'), value: z.object({ counts: z.record(z.string(), z.int().nonnegative()) }) }),
  z.object({ ...statRecord, kind: z.literal('CI'), value: IntervalSchema }),
  z.object({ ...statRecord, kind: z.literal('DELTA'), value: IntervalSchema.extend({ a: resourceId('scn'), b: resourceId('scn') }) }),
  z.object({ ...statRecord, kind: z.literal('DIVERSITY'), value: z.object({ entropy_norm: z.number().min(0).max(1), warn: z.boolean() }) }),
])
export const RobustnessSchema = z.enum(['STABLE', 'FRAGILE', 'INCONCLUSIVE'])
export const RobustnessVerdictSchema = z.object({
  question_id: z.string(), verdict: RobustnessSchema, base_delta_stat_id: resourceId('st'),
  variants_checked: z.array(VariantSchema), flipped_in: z.array(VariantSchema).optional(),
})
export const PanelStatsSchema = z.object({
  seed: z.int(), n_valid: z.int().nonnegative(), n_invalid: z.int().nonnegative(),
  stats: z.array(PanelStatSchema), robustness: z.array(RobustnessVerdictSchema),
})

export const ClaimTypeSchema = z.enum(['EVIDENCE', 'SYNTHETIC', 'ASSUMPTION'])
export const SupportSchema = z.enum(['SUPPORTED', 'PARTIAL', 'UNSUPPORTED', 'CONTRADICTED'])
export const SectionSchema = z.enum(['SUMMARY', 'EVIDENCE', 'PANEL', 'ROBUSTNESS', 'CONTRADICTIONS', 'ASSUMPTIONS', 'VALIDATION_PLAN', 'LIMITATIONS'])
export const ClaimSchema = z.object({
  ...runRecord, id: resourceId('clm'), type: displayEnum(ClaimTypeSchema.options), section: displayEnum(SectionSchema.options), text: z.string(),
  support: displayEnum(SupportSchema.options), robustness: displayEnum(RobustnessSchema.options).nullable(), node: NodeSchema,
})
export const CitationTargetKindSchema = z.enum(['CHUNK', 'PANEL_STAT', 'RESPONSE'])
const citation = {
  id: resourceId('cit'), claim_id: resourceId('clm'), created_at: TimestampSchema, quote: z.string().nullable(),
  char_start: z.int().nonnegative().nullable(), char_end: z.int().nonnegative().nullable(),
}
export const CitationSchema = z.discriminatedUnion('target_kind', [
  z.object({ ...citation, target_kind: z.literal('CHUNK'), target_id: resourceId('chk') }),
  z.object({ ...citation, target_kind: z.literal('PANEL_STAT'), target_id: resourceId('st') }),
  z.object({ ...citation, target_kind: z.literal('RESPONSE'), target_id: resourceId('resp') }),
])
// ASSUMPTION(A-009, COVERAGE E18–E21)
export const ResolvedCitationSchema = z.discriminatedUnion('target_kind', [
  CitationSchema.options[0].extend({ target: SourceChunkSchema.nullable() }),
  CitationSchema.options[1].extend({ target: PanelStatSchema.nullable() }),
  CitationSchema.options[2].extend({ target: PanelResponseSchema.nullable() }),
])
export const ClaimDetailSchema = ClaimSchema.extend({ citations: z.array(ResolvedCitationSchema) })
export const ContradictionSchema = z.object({
  ...runRecord, id: resourceId('ctr'), claim_a_id: resourceId('clm'), claim_b_id: resourceId('clm'), explanation: z.string(),
})
export const BriefSectionSchema = z.object({ key: SectionSchema, claim_ids: z.array(resourceId('clm')), text: z.string() })
export const ValidationTestTypeSchema = z.enum(['INTERVIEW', 'LANDING_PAGE', 'AD_TEST', 'PREORDER', 'DESK_RESEARCH'])
export const ValidationPlanItemSchema = z.object({
  claim_id: resourceId('clm'), test_type: ValidationTestTypeSchema, description: z.string(),
})
export const BriefSchema = z.object({
  ...runRecord, id: resourceId('brf'), sections: z.array(BriefSectionSchema), disclaimer: z.string(), published_at: TimestampSchema,
  validation_plan: z.array(ValidationPlanItemSchema), contradictions: z.array(ContradictionSchema),
})
// ASSUMPTION(A-010, COVERAGE E25–E27)
export const InterviewCreateSchema = z.object({ probe: z.string().trim().min(1).max(300) })
export const InterviewTurnCreateSchema = z.object({ text: z.string().trim().min(1).max(600) })
export const InterviewSchema = z.object({ ...runRecord, id: resourceId('int'), persona_id: resourceId('per'), probe: z.string() })
export const InterviewRoleSchema = z.enum(['USER', 'PERSONA'])
export const InterviewTurnSchema = z.object({
  ...runRecord, id: resourceId('trn'), interview_id: resourceId('int'), ordinal: z.int().positive(),
  role: InterviewRoleSchema, type: z.literal('SYNTHETIC'), text: z.string(), drift_flag: z.boolean(),
  model_call_id: resourceId('mc').nullable(),
})
export const AboutSchema = z.object({
  lang: LanguageSchema, method: z.string(), limitations: z.array(z.string()), persona_packs: z.array(PersonaPackSchema),
})
export const HealthSchema = z.object({ status: z.literal('ok') })
export const ReadinessSchema = HealthSchema.extend({ db: z.boolean(), persona_pack: z.boolean(), migration_head: z.boolean() })

// ASSUMPTION(A-011, planning/06 §2). Server records have no public endpoints.
export const RunStepSchema = z.object({
  ...runRecord, step_key: z.string(), node: NodeSchema, status: NodeStatusSchema, attempt: z.int().positive(),
  output: z.unknown(), started_at: TimestampSchema.nullable(), finished_at: TimestampSchema.nullable(),
})
export const JobKindSchema = z.enum(['PLAN', 'EXECUTE', 'INGEST_SOURCE', 'REPLAY'])
export const JobStatusSchema = z.enum(['QUEUED', 'RUNNING', 'COMPLETED', 'FAILED'])
export const JobSchema = z.object({
  ...runRecord, id: resourceId('job'), kind: JobKindSchema, status: JobStatusSchema, attempts: z.int().nonnegative(),
  lease_until: TimestampSchema.nullable(), idempotency_key: z.string(), last_error: RunFailureSchema.nullable(),
})
export const ApiIdempotencySchema = z.object({
  workspace_id: resourceId('ws'), key: z.uuid(), endpoint: z.string(), response_status: z.int(),
  response_body: z.unknown(), created_at: TimestampSchema, expires_at: TimestampSchema,
})
export const ModelCallStatusSchema = z.enum(['OK', 'FAILED'])
export const ModelCallSchema = z.object({
  ...runRecord, id: resourceId('mc'), step_key: z.string(), provider: z.string(), model: z.string(), prompt_id: z.string(),
  tokens_in: z.int().nonnegative(), tokens_out: z.int().nonnegative(), latency_ms: z.int().nonnegative(),
  status: ModelCallStatusSchema, failure_kind: RunFailureCodeSchema.nullable(), cache_hit: z.boolean(),
  degraded: z.boolean(), est_cost_micros: z.int().nonnegative(),
})

export type Timestamp = z.infer<typeof TimestampSchema>
export type Version = z.infer<typeof VersionSchema>
export type Language = z.infer<typeof LanguageSchema>
export type Role = z.infer<typeof RoleSchema>
export type WorkspaceKind = z.infer<typeof WorkspaceKindSchema>
export type User = z.infer<typeof UserSchema>
export type Workspace = z.infer<typeof WorkspaceSchema>
export type Me = z.infer<typeof MeSchema>
export type Market = z.infer<typeof MarketSchema>
export type ScenarioInput = z.infer<typeof ScenarioInputSchema>
export type Scenario = z.infer<typeof ScenarioSchema>
export type StudyCreate = z.infer<typeof StudyCreateSchema>
export type StudyPatch = z.infer<typeof StudyPatchSchema>
export type Study = z.infer<typeof StudySchema>
export type RunSummary = z.infer<typeof RunSummarySchema>
export type StudySummary = z.infer<typeof StudySummarySchema>
export type SourceKind = z.infer<typeof SourceKindSchema>
export type SourceStatus = z.infer<typeof SourceStatusSchema>
export type Source = z.infer<typeof SourceSchema>
export type SourceChunk = z.infer<typeof SourceChunkSchema>
export type SourceUrl = z.infer<typeof SourceUrlSchema>
export type SourceFile = z.infer<typeof SourceFileSchema>
export type SourceCreate = z.infer<typeof SourceCreateSchema>
export type Budget = z.infer<typeof BudgetSchema>
export type BudgetOverride = z.infer<typeof BudgetOverrideSchema>
export type Usage = z.infer<typeof UsageSchema>
export type RunCreate = z.infer<typeof RunCreateSchema>
export type RunApprove = z.infer<typeof RunApproveSchema>
export type NodeStatus = z.infer<typeof NodeStatusSchema>
export type Run = z.infer<typeof RunSchema>
export type Provenance = z.infer<typeof ProvenanceSchema>
export type Variant = z.infer<typeof VariantSchema>
export type PersonaCard = z.infer<typeof PersonaCardSchema>
export type PersonaPackManifest = z.infer<typeof PersonaPackManifestSchema>
export type PersonaPack = z.infer<typeof PersonaPackSchema>
export type PanelMember = z.infer<typeof PanelMemberSchema>
export type PanelResponse = z.infer<typeof PanelResponseSchema>
export type Interval = z.infer<typeof IntervalSchema>
export type PanelStatKind = z.infer<typeof PanelStatKindSchema>
export type PanelStat = z.infer<typeof PanelStatSchema>
export type Robustness = z.infer<typeof RobustnessSchema>
export type RobustnessVerdict = z.infer<typeof RobustnessVerdictSchema>
export type PanelStats = z.infer<typeof PanelStatsSchema>
export type ClaimType = z.infer<typeof ClaimTypeSchema>
export type Support = z.infer<typeof SupportSchema>
export type Section = z.infer<typeof SectionSchema>
export type Claim = z.infer<typeof ClaimSchema>
export type CitationTargetKind = z.infer<typeof CitationTargetKindSchema>
export type Citation = z.infer<typeof CitationSchema>
export type ResolvedCitation = z.infer<typeof ResolvedCitationSchema>
export type ClaimDetail = z.infer<typeof ClaimDetailSchema>
export type Contradiction = z.infer<typeof ContradictionSchema>
export type BriefSection = z.infer<typeof BriefSectionSchema>
export type ValidationTestType = z.infer<typeof ValidationTestTypeSchema>
export type ValidationPlanItem = z.infer<typeof ValidationPlanItemSchema>
export type Brief = z.infer<typeof BriefSchema>
export type InterviewCreate = z.infer<typeof InterviewCreateSchema>
export type InterviewTurnCreate = z.infer<typeof InterviewTurnCreateSchema>
export type Interview = z.infer<typeof InterviewSchema>
export type InterviewRole = z.infer<typeof InterviewRoleSchema>
export type InterviewTurn = z.infer<typeof InterviewTurnSchema>
export type About = z.infer<typeof AboutSchema>
export type Health = z.infer<typeof HealthSchema>
export type Readiness = z.infer<typeof ReadinessSchema>
export type RunStep = z.infer<typeof RunStepSchema>
export type JobKind = z.infer<typeof JobKindSchema>
export type JobStatus = z.infer<typeof JobStatusSchema>
export type Job = z.infer<typeof JobSchema>
export type ApiIdempotency = z.infer<typeof ApiIdempotencySchema>
export type ModelCallStatus = z.infer<typeof ModelCallStatusSchema>
export type ModelCall = z.infer<typeof ModelCallSchema>
