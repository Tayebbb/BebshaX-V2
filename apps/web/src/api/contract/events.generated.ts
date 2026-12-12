// Generated from contracts/ by scripts/generate-agent-contracts.py.
import { z } from 'zod'

export const EventRunIdSchema = z.string().regex(new RegExp("^run_[0-9A-Za-z]+$"))
export type EventRunId = z.infer<typeof EventRunIdSchema>

export const RunModeSchema = z.enum(["LIVE", "LOCAL", "FAKE", "REPLAY"])
export type RunMode = z.infer<typeof RunModeSchema>

export const NodeSchema = z.enum(["guard", "planner", "await_approval", "evidence_analyst", "select_panel", "panel_fanout", "stats", "robustness", "interviews", "critic", "replan", "synthesizer", "publish_gate"])
export type Node = z.infer<typeof NodeSchema>

export const RunStatusSchema = z.enum(["PLANNING", "AWAITING_APPROVAL", "QUEUED", "RUNNING", "VERIFYING", "PUBLISHED", "CANCELLED", "BUDGET_EXCEEDED", "FAILED_POLICY", "FAILED_VALIDATION", "FAILED_LLM_OUTPUT", "FAILED_PROVIDER", "FAILED_INSUFFICIENT_DATA", "FAILED_INTERNAL"])
export type RunStatus = z.infer<typeof RunStatusSchema>

export const RunFailureCodeSchema = z.enum(["POLICY_REFUSED", "VALIDATION_FAILED", "LLM_OUTPUT_INVALID", "PROVIDER_UNAVAILABLE", "INSUFFICIENT_DATA", "BUDGET_EXCEEDED", "CANCELLED", "INTERNAL", "RATE_LIMIT", "QUOTA", "TIMEOUT", "SERVER", "AUTH", "INVALID_OUTPUT", "SAFETY_BLOCK", "CONTEXT_LENGTH"])
export type RunFailureCode = z.infer<typeof RunFailureCodeSchema>

export const EventSummarySchema = z.string().max(240)
export type EventSummary = z.infer<typeof EventSummarySchema>

export const RunFailureSchema = z.strictObject({
  code: RunFailureCodeSchema,
  message: EventSummarySchema,
  node: NodeSchema.optional(),
})
export type RunFailure = z.infer<typeof RunFailureSchema>

export const EventCountSchema = z.int().min(0)
export type EventCount = z.infer<typeof EventCountSchema>

export const EventStatusChangedSchema = z.strictObject({
  from: z.union([RunStatusSchema, z.null()]),
  to: RunStatusSchema,
  reason: EventSummarySchema.optional(),
})
export type EventStatusChanged = z.infer<typeof EventStatusChangedSchema>

export const EventPlanReadySchema = z.strictObject({
  plan_version: z.int().min(1),
  estimate: z.strictObject({
    calls: EventCountSchema,
    tokens: EventCountSchema,
  }),
})
export type EventPlanReady = z.infer<typeof EventPlanReadySchema>

export const EventNodeSchema = z.strictObject({
  node: NodeSchema,
  step_key: z.string().max(200).optional(),
  summary: EventSummarySchema.optional(),
  error_code: RunFailureCodeSchema.optional(),
})
export type EventNode = z.infer<typeof EventNodeSchema>

export const EventToolNameSchema = z.enum(["search_evidence", "select_personas", "compute_stats", "compute_robustness", "resolve_citation", "fetch_url"])
export type EventToolName = z.infer<typeof EventToolNameSchema>

export const EventToolCalledSchema = z.strictObject({
  tool: EventToolNameSchema,
  call_id: z.string().max(64).optional(),
  args_summary: EventSummarySchema,
})
export type EventToolCalled = z.infer<typeof EventToolCalledSchema>

export const EventToolCompletedSchema = z.strictObject({
  tool: EventToolNameSchema,
  call_id: z.string().max(64).optional(),
  args_summary: EventSummarySchema.optional(),
  result_summary: EventSummarySchema,
  duration_ms: EventCountSchema,
  ok: z.boolean().optional(),
})
export type EventToolCompleted = z.infer<typeof EventToolCompletedSchema>

export const EventPanelProgressSchema = z.strictObject({
  completed: EventCountSchema,
  total: z.int().min(1),
  invalid: EventCountSchema,
  variant: z.enum(["BASE", "PARAPHRASE", "REORDER", "ALT_MODEL"]).optional(),
})
export type EventPanelProgress = z.infer<typeof EventPanelProgressSchema>

export const EventClaimsExtractedSchema = z.strictObject({
  count: EventCountSchema,
  dropped_uncited: EventCountSchema.optional(),
  source_ids: z.array(z.string()).refine(values => new Set(values).size === values.length, "Duplicate items"),
})
export type EventClaimsExtracted = z.infer<typeof EventClaimsExtractedSchema>

export const EventStatsReadySchema = z.strictObject({
  question_ids: z.array(z.string()).refine(values => new Set(values).size === values.length, "Duplicate items"),
  verdict_counts: z.strictObject({
    STABLE: EventCountSchema.optional(),
    FRAGILE: EventCountSchema.optional(),
    INCONCLUSIVE: EventCountSchema.optional(),
  }).optional(),
})
export type EventStatsReady = z.infer<typeof EventStatsReadySchema>

export const EventRobustnessSkippedSchema = z.strictObject({
  reason: z.enum(["BUDGET", "DISABLED_IN_PLAN"]),
  estimated_calls: EventCountSchema,
  remaining_calls: EventCountSchema,
})
export type EventRobustnessSkipped = z.infer<typeof EventRobustnessSkippedSchema>

export const EventCriticSummarySchema = z.strictObject({
  supported: EventCountSchema,
  partial: EventCountSchema,
  unsupported: EventCountSchema,
  contradicted: EventCountSchema,
  gaps: EventCountSchema,
  unresolved_citations: EventCountSchema.optional(),
})
export type EventCriticSummary = z.infer<typeof EventCriticSummarySchema>

export const EventReplanSchema = z.strictObject({
  reason: EventSummarySchema,
  added_queries: z.int().min(0).max(3),
  added_questions: z.int().min(0).max(1).optional(),
})
export type EventReplan = z.infer<typeof EventReplanSchema>

export const EventBudgetSchema = z.strictObject({
  used_calls: EventCountSchema,
  max_calls: EventCountSchema,
  used_tokens: EventCountSchema,
  max_tokens: EventCountSchema,
})
export type EventBudget = z.infer<typeof EventBudgetSchema>

export const EventDegradedSchema = z.strictObject({
  from_provider: z.string().max(40),
  to_provider: z.string().max(40),
  reason: RunFailureCodeSchema,
})
export type EventDegraded = z.infer<typeof EventDegradedSchema>

export const EventBriefPublishedSchema = z.strictObject({
  brief_id: z.string().regex(new RegExp("^brf_[0-9A-Za-z]+$")),
  claim_counts: z.strictObject({
    EVIDENCE: EventCountSchema,
    SYNTHETIC: EventCountSchema,
    ASSUMPTION: EventCountSchema,
  }),
  withheld_claims: EventCountSchema.optional(),
})
export type EventBriefPublished = z.infer<typeof EventBriefPublishedSchema>

export const EventRunTerminalSchema = z.strictObject({
  status: RunStatusSchema,
  failure: RunFailureSchema.optional(),
})
export type EventRunTerminal = z.infer<typeof EventRunTerminalSchema>

export const RunEventEnvelopeSchema = z.strictObject({
  schema_version: z.literal(1),
  id: z.string().regex(new RegExp("^run_[0-9A-Za-z]+:[1-9][0-9]*$")),
  run_id: EventRunIdSchema,
  seq: z.int().min(1),
  ts: z.iso.datetime({ offset: true }),
  mode: RunModeSchema,
  type: z.string().regex(new RegExp("^[a-z_]+\\.[a-z_]+$")),
  node: z.union([NodeSchema, z.null()]),
  payload: z.record(z.string(), z.unknown()),
})
export type RunEventEnvelope = z.infer<typeof RunEventEnvelopeSchema>

export const runEventSchemas = {
  "run.status_changed": RunEventEnvelopeSchema.extend({ type: z.literal("run.status_changed"), payload: EventStatusChangedSchema }),
  "plan.ready": RunEventEnvelopeSchema.extend({ type: z.literal("plan.ready"), payload: EventPlanReadySchema }),
  "node.started": RunEventEnvelopeSchema.extend({ type: z.literal("node.started"), node: NodeSchema, payload: EventNodeSchema }),
  "node.completed": RunEventEnvelopeSchema.extend({ type: z.literal("node.completed"), node: NodeSchema, payload: EventNodeSchema }),
  "node.failed": RunEventEnvelopeSchema.extend({ type: z.literal("node.failed"), node: NodeSchema, payload: EventNodeSchema.required({ error_code: true }) }),
  "tool.called": RunEventEnvelopeSchema.extend({ type: z.literal("tool.called"), payload: EventToolCalledSchema }),
  "tool.completed": RunEventEnvelopeSchema.extend({ type: z.literal("tool.completed"), payload: EventToolCompletedSchema }),
  "panel.progress": RunEventEnvelopeSchema.extend({ type: z.literal("panel.progress"), payload: EventPanelProgressSchema }),
  "evidence.claims_extracted": RunEventEnvelopeSchema.extend({ type: z.literal("evidence.claims_extracted"), payload: EventClaimsExtractedSchema }),
  "stats.ready": RunEventEnvelopeSchema.extend({ type: z.literal("stats.ready"), payload: EventStatsReadySchema }),
  "robustness.ready": RunEventEnvelopeSchema.extend({ type: z.literal("robustness.ready"), payload: EventStatsReadySchema }),
  "robustness.skipped": RunEventEnvelopeSchema.extend({ type: z.literal("robustness.skipped"), payload: EventRobustnessSkippedSchema }),
  "critic.summary": RunEventEnvelopeSchema.extend({ type: z.literal("critic.summary"), payload: EventCriticSummarySchema }),
  "replan.started": RunEventEnvelopeSchema.extend({ type: z.literal("replan.started"), payload: EventReplanSchema }),
  "budget.updated": RunEventEnvelopeSchema.extend({ type: z.literal("budget.updated"), payload: EventBudgetSchema }),
  "model.degraded": RunEventEnvelopeSchema.extend({ type: z.literal("model.degraded"), payload: EventDegradedSchema }),
  "brief.published": RunEventEnvelopeSchema.extend({ type: z.literal("brief.published"), payload: EventBriefPublishedSchema }),
  "run.completed": RunEventEnvelopeSchema.extend({ type: z.literal("run.completed"), node: z.null(), payload: EventRunTerminalSchema }),
  "run.failed": RunEventEnvelopeSchema.extend({ type: z.literal("run.failed"), node: z.null(), payload: EventRunTerminalSchema.required({ failure: true }) }),
  "run.cancelled": RunEventEnvelopeSchema.extend({ type: z.literal("run.cancelled"), node: z.null(), payload: EventRunTerminalSchema }),
}

export type RunEventType = keyof typeof runEventSchemas
export type KnownRunEvent = z.infer<(typeof runEventSchemas)[RunEventType]>
export const RunEventSchema = RunEventEnvelopeSchema.superRefine((event, ctx) => {
  if (event.id !== event.run_id + ':' + event.seq) {
    ctx.addIssue({ code: 'custom', path: ['id'], message: 'Event ID must match run_id and seq' })
  }
  if (Object.hasOwn(runEventSchemas, event.type)) {
    const decoded = runEventSchemas[event.type as RunEventType].safeParse(event)
    if (!decoded.success) decoded.error.issues.forEach(issue =>
      ctx.addIssue({ code: 'custom', path: issue.path, message: issue.message }))
  }
})
export type RunEvent = z.infer<typeof RunEventSchema>
