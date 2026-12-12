// Generated from contracts/ by scripts/generate-agent-contracts.py.
import { z } from 'zod'

export const BriefDraftSchema = z.strictObject({
  sections: z.array(z.strictObject({
    key: z.enum(["SUMMARY", "EVIDENCE", "PANEL", "ROBUSTNESS", "CONTRADICTIONS", "ASSUMPTIONS", "VALIDATION_PLAN", "LIMITATIONS"]),
    claim_ids: z.array(z.string().regex(new RegExp("^clm_[0-9A-Za-z]+$"))).refine(values => new Set(values).size === values.length, "Duplicate items"),
    text: z.string().max(2000).optional(),
  })).min(1).max(8),
  validation_plan: z.array(z.strictObject({
    claim_id: z.string().regex(new RegExp("^clm_[0-9A-Za-z]+$")),
    test_type: z.enum(["SURVEY", "LANDING_PAGE_AB", "CUSTOMER_INTERVIEWS", "PILOT", "OTHER"]),
    description: z.string().min(10).max(500),
  })).max(10),
})
export type BriefDraft = z.infer<typeof BriefDraftSchema>

export const ClaimDraftSchema = z.strictObject({
  ref: z.string().regex(new RegExp("^c[0-9]{1,3}$")),
  type: z.enum(["EVIDENCE", "SYNTHETIC", "ASSUMPTION"]),
  section: z.enum(["SUMMARY", "EVIDENCE", "PANEL", "ROBUSTNESS", "CONTRADICTIONS", "ASSUMPTIONS", "VALIDATION_PLAN", "LIMITATIONS"]),
  hypothesis_id: z.string().regex(new RegExp("^h[0-9]{1,2}$")).optional(),
  text: z.string().min(5).max(600),
  citations: z.array(z.strictObject({
    target_kind: z.enum(["CHUNK", "PANEL_STAT", "RESPONSE"]),
    target_id: z.string().min(1).max(64),
    quote: z.string().max(300).optional(),
  })).max(6),
})
export type ClaimDraft = z.infer<typeof ClaimDraftSchema>

export const CritiqueSchema = z.strictObject({
  claims: z.array(z.strictObject({
    claim_ref: z.string().regex(new RegExp("^c[0-9]{1,3}$")),
    support: z.enum(["SUPPORTED", "PARTIAL", "UNSUPPORTED", "CONTRADICTED"]),
    reason: z.string().min(3).max(300),
    check: z.enum(["CITATION_RESOLUTION", "QUOTE_MATCH", "ENTAILMENT", "NUMBER_MATCH", "CONTRADICTION_SCAN"]).optional(),
  })),
  contradictions: z.array(z.strictObject({
    claim_a_ref: z.string().regex(new RegExp("^c[0-9]{1,3}$")),
    claim_b_ref: z.string().regex(new RegExp("^c[0-9]{1,3}$")),
    explanation: z.string().min(3).max(300),
  })),
  gaps: z.array(z.strictObject({
    hypothesis_id: z.string().regex(new RegExp("^h[0-9]{1,2}$")),
    missing: z.string().min(3).max(300),
    suggested_query: z.string().max(300).optional(),
  })).max(6),
})
export type Critique = z.infer<typeof CritiqueSchema>

export const EvidenceSearchStepSchema = z.strictObject({
  action: z.enum(["SEARCH", "FINISH"]),
  queries: z.array(z.string().min(3).max(300)).max(3).refine(values => new Set(values).size === values.length, "Duplicate items"),
  reason: z.string().min(3).max(200),
})
export type EvidenceSearchStep = z.infer<typeof EvidenceSearchStepSchema>

export const AnswerSchema = z.strictObject({
  question_id: z.string().regex(new RegExp("^q[0-9]{1,2}$")),
  likert: z.int().min(1).max(5).optional(),
  choice: z.string().min(1).max(120).optional(),
  text: z.string().max(600).optional(),
  rationale_short: z.string().max(200).optional(),
})
export type Answer = z.infer<typeof AnswerSchema>

export const PanelResponseOutputSchema = z.strictObject({
  answers: z.array(AnswerSchema).min(1).max(8),
})
export type PanelResponseOutput = z.infer<typeof PanelResponseOutputSchema>

export const PolicyVerdictSchema = z.strictObject({
  decision: z.enum(["ALLOW", "REFUSE"]),
  category: z.enum(["NONE", "MEDICAL", "CREDIT", "POLITICAL", "INDIVIDUAL", "MINORS"]),
  reason: z.string().min(3).max(300),
})
export type PolicyVerdict = z.infer<typeof PolicyVerdictSchema>

export const ResearchPlanSchema = z.strictObject({
  hypotheses: z.array(z.strictObject({
    id: z.string().regex(new RegExp("^h[0-9]{1,2}$")),
    text: z.string().min(5).max(300),
  })).min(1).max(6),
  panel_spec: z.strictObject({
    size: z.int().min(8).max(60),
    min_personas: z.int().min(4).max(60),
    facets: z.strictObject({
      region: z.string().max(80).optional(),
      age_min: z.int().min(18).max(95).optional(),
      age_max: z.int().min(18).max(95).optional(),
      occupation_keywords: z.array(z.string().min(1).max(60)).max(10).refine(values => new Set(values).size === values.length, "Duplicate items").optional(),
    }),
    query_text: z.string().max(500).optional(),
  }),
  questions: z.array(z.strictObject({
    id: z.string().regex(new RegExp("^q[0-9]{1,2}$")),
    hypothesis_id: z.string().regex(new RegExp("^h[0-9]{1,2}$")).optional(),
    text: z.string().min(5).max(400),
    kind: z.enum(["LIKERT5", "CHOICE", "OPEN"]),
    options: z.array(z.string().min(1).max(120)).min(2).max(6).refine(values => new Set(values).size === values.length, "Duplicate items").optional(),
    paraphrase: z.string().min(5).max(400),
  })).min(1).max(8),
  evidence_queries: z.array(z.string().min(3).max(300)).max(8).refine(values => new Set(values).size === values.length, "Duplicate items"),
  probes: z.array(z.strictObject({
    id: z.string().regex(new RegExp("^p[0-9]$")),
    hypothesis_id: z.string().regex(new RegExp("^h[0-9]{1,2}$")).optional(),
    text: z.string().min(5).max(300),
  })).max(3),
  sensitivity: z.strictObject({
    enabled: z.boolean(),
    variants: z.array(z.enum(["PARAPHRASE", "REORDER", "ALT_MODEL"])).max(3).refine(values => new Set(values).size === values.length, "Duplicate items"),
  }),
  estimate: z.strictObject({
    calls: z.int().min(0),
    tokens: z.int().min(0),
  }),
})
export type ResearchPlan = z.infer<typeof ResearchPlanSchema>

export const ToolChunkIdSchema = z.string().regex(new RegExp("^chk_[0-9A-Za-z]+$"))
export type ToolChunkId = z.infer<typeof ToolChunkIdSchema>

export const ToolSourceIdSchema = z.string().regex(new RegExp("^src_[0-9A-Za-z]+$"))
export type ToolSourceId = z.infer<typeof ToolSourceIdSchema>

export const ToolPersonaIdSchema = z.string().regex(new RegExp("^per_[0-9A-Za-z]+$"))
export type ToolPersonaId = z.infer<typeof ToolPersonaIdSchema>

export const ToolScenarioIdSchema = z.string().regex(new RegExp("^scn_[0-9A-Za-z]+$"))
export type ToolScenarioId = z.infer<typeof ToolScenarioIdSchema>

export const ToolStatIdSchema = z.string().regex(new RegExp("^st_[0-9A-Za-z]+$"))
export type ToolStatId = z.infer<typeof ToolStatIdSchema>

export const ToolQuestionIdSchema = z.string().regex(new RegExp("^q[0-9]{1,2}$"))
export type ToolQuestionId = z.infer<typeof ToolQuestionIdSchema>

export const ToolVariantSchema = z.enum(["BASE", "PARAPHRASE", "REORDER", "ALT_MODEL"])
export type ToolVariant = z.infer<typeof ToolVariantSchema>

export const ToolProvenanceSchema = z.enum(["OBSERVED", "INFERRED", "SYNTHETIC"])
export type ToolProvenance = z.infer<typeof ToolProvenanceSchema>

export const ToolFacetsSchema = z.strictObject({
  region: z.string().max(80).optional(),
  age_min: z.int().min(18).max(95).optional(),
  age_max: z.int().min(18).max(95).optional(),
  occupation_keywords: z.array(z.string().max(60)).max(10).optional(),
})
export type ToolFacets = z.infer<typeof ToolFacetsSchema>

export const ToolSearchEvidenceInSchema = z.strictObject({
  query: z.string().min(1).max(500),
  k: z.int().min(1).max(20).optional(),
  source_ids: z.array(ToolSourceIdSchema).max(20).optional(),
})
export type ToolSearchEvidenceIn = z.infer<typeof ToolSearchEvidenceInSchema>

export const ToolSearchEvidenceOutSchema = z.strictObject({
  hits: z.array(z.strictObject({
    chunk_id: ToolChunkIdSchema,
    source_id: ToolSourceIdSchema,
    source_title: z.string().max(300).optional(),
    text: z.string().max(4000),
    char_start: z.int().min(0),
    char_end: z.int().min(0),
    score: z.number(),
  })).max(20),
})
export type ToolSearchEvidenceOut = z.infer<typeof ToolSearchEvidenceOutSchema>

export const ToolSelectPersonasInSchema = z.strictObject({
  size: z.int().min(8).max(60),
  min_personas: z.int().min(4).max(60),
  facets: ToolFacetsSchema,
  query_text: z.string().max(500).optional(),
  seed: z.int(),
})
export type ToolSelectPersonasIn = z.infer<typeof ToolSelectPersonasInSchema>

export const ToolPersonaCardSchema = z.strictObject({
  persona_id: ToolPersonaIdSchema,
  pack_id: z.string(),
  region_label: z.string(),
  fields: z.record(z.string(), z.strictObject({
    value: z.union([z.string(), z.int(), z.array(z.unknown())]),
    provenance: ToolProvenanceSchema,
  })),
})
export type ToolPersonaCard = z.infer<typeof ToolPersonaCardSchema>

export const ToolSelectPersonasOutSchema = z.strictObject({
  status: z.enum(["SELECTED", "ABSTAINED"]),
  abstain_reason: z.string().max(300).optional(),
  personas: z.array(z.strictObject({
    rank: z.int().min(1),
    score: z.number(),
    card: ToolPersonaCardSchema,
  })).max(60),
  selection_meta: z.looseObject({
    pack_id: z.string(),
    manifest_hash: z.string(),
    candidates_after_filter: z.int().min(0),
    mmr_lambda: z.number().optional(),
  }),
})
export type ToolSelectPersonasOut = z.infer<typeof ToolSelectPersonasOutSchema>

export const ToolComputeStatsInSchema = z.strictObject({
  seed: z.int(),
  variant: ToolVariantSchema.optional(),
  bootstrap_b: z.int().min(200).max(10000).optional(),
  question_ids: z.array(ToolQuestionIdSchema).optional(),
})
export type ToolComputeStatsIn = z.infer<typeof ToolComputeStatsInSchema>

export const ToolPanelStatSchema = z.strictObject({
  stat_id: ToolStatIdSchema,
  question_id: ToolQuestionIdSchema,
  scenario_id: z.union([ToolScenarioIdSchema, z.null()]),
  variant: ToolVariantSchema,
  kind: z.enum(["DIST", "CI", "DELTA", "DIVERSITY"]),
  n: z.int().min(0),
  value: z.record(z.string(), z.unknown()),
})
export type ToolPanelStat = z.infer<typeof ToolPanelStatSchema>

export const ToolComputeStatsOutSchema = z.strictObject({
  seed: z.int(),
  n_valid: z.int().min(0),
  n_invalid: z.int().min(0),
  stats: z.array(ToolPanelStatSchema),
})
export type ToolComputeStatsOut = z.infer<typeof ToolComputeStatsOutSchema>

export const ToolComputeRobustnessInSchema = z.strictObject({
  seed: z.int(),
  variants: z.array(z.enum(["PARAPHRASE", "REORDER", "ALT_MODEL"])).min(1).refine(values => new Set(values).size === values.length, "Duplicate items"),
})
export type ToolComputeRobustnessIn = z.infer<typeof ToolComputeRobustnessInSchema>

export const ToolComputeRobustnessOutSchema = z.strictObject({
  verdicts: z.array(z.strictObject({
    question_id: ToolQuestionIdSchema,
    verdict: z.enum(["STABLE", "FRAGILE", "INCONCLUSIVE"]),
    base_delta_stat_id: ToolStatIdSchema,
    variants_checked: z.array(ToolVariantSchema),
    flipped_in: z.array(ToolVariantSchema).optional(),
  })),
})
export type ToolComputeRobustnessOut = z.infer<typeof ToolComputeRobustnessOutSchema>

export const ToolResolveCitationInSchema = z.strictObject({
  target_kind: z.enum(["CHUNK", "PANEL_STAT", "RESPONSE"]),
  target_id: z.string().min(1).max(64),
  quote: z.string().max(300).optional(),
})
export type ToolResolveCitationIn = z.infer<typeof ToolResolveCitationInSchema>

export const ToolResolveCitationOutSchema = z.strictObject({
  resolved: z.boolean(),
  reason: z.enum(["NOT_FOUND", "QUOTE_MISMATCH"]).optional(),
  text: z.string().max(4000).optional(),
  char_start: z.int().min(0).optional(),
  char_end: z.int().min(0).optional(),
  stat: ToolPanelStatSchema.optional(),
})
export type ToolResolveCitationOut = z.infer<typeof ToolResolveCitationOutSchema>
