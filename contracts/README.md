# contracts/ — C-02: events, agent schemas, tool signatures, fixtures

Owner: Samprity (ADR-012). Reviewer: Pantha (tool signatures must be approved). `openapi.yaml` is Pantha's (C-01) and lives here too.
Spec: planning/06 §5–§7, 05 §1–§3.

| File | What it is |
|---|---|
| `events.schema.json` | `RunEvent` envelope, `schema_version: 1`, with a payload schema per known `type` |
| `agent/research_plan.schema.json` | Planner output; also the approve-request body |
| `agent/panel_response.schema.json` | Persona Respondent output for one persona × scenario × variant |
| `agent/claim_draft.schema.json` | One draft claim (Evidence Analyst / panel claims) |
| `agent/critique.schema.json` | Critic/Verifier output |
| `agent/brief_draft.schema.json` | Synthesizer output (before the PublishGate) |
| `agent/evidence_search.schema.json` | One step of the Evidence Analyst's search loop: search 1–3 more queries, or finish |
| `agent/policy_verdict.schema.json` | Guard classifier output for studies the BR-7 keyword filter marks ambiguous |
| `agent/tools.schema.json` | `<tool>_in` / `<tool>_out` for `search_evidence`, `select_personas`, `compute_stats`, `compute_robustness`, `resolve_citation` |
| `fixtures/*.events.jsonl` | Golden event streams (see below) |
| `fixtures/agent/*.json`, `fixtures/tools/examples.json` | Example objects, one per schema |
| `validate.py` | `python contracts/validate.py` — schema + semantic checks; exit 1 on any problem |

## Golden event streams

All fixture data is **hand-authored**. None of it is a measured result. Any screen or video frame rendered from it must be captioned "prototype (mock data)" (BR-16).

| File | Story |
|---|---|
| `run_demo.events.jsonl` | Bangla study, 24 personas × 2 scenarios, paraphrase + reorder sweep, 1 invalid response counted, 1 claim withheld because its citation does not resolve → `PUBLISHED` |
| `run_demo_replay.events.jsonl` | The same stream with `mode: "REPLAY"` (badge test) |
| `run_policy_refused.events.jsonl` | Guard refuses a medical-efficacy study → `FAILED_POLICY` |
| `run_degraded_budget.events.jsonl` | Gemini rate-limited → failover (`model.degraded`) → budget hit mid-panel → `BUDGET_EXCEEDED`, no brief |

## Design decisions to review

1. **`schema_version` is a required envelope field** (06 shows it only in the heading). It lets consumers detect a v2 stream.
2. **`type` is a pattern, not an enum.** Consumers must ignore unknown types (06 §7). Known types get strict payloads (`additionalProperties: false`) so producers can't drift; `validate.py` also rejects unknown types inside golden fixtures.
3. **New event `robustness.skipped`** `{reason, estimated_calls, remaining_calls}` — AI-09's acceptance needs an explicit skip event and 06 had none. Additive.
4. **Small additive payload fields:** `tool.*.call_id` and `ok`, `panel.progress.variant`, `evidence.claims_extracted.dropped_uncited`, `critic.summary.unresolved_citations`, `brief.published.withheld_claims`, `replan.started.added_questions`.
5. **`error_code`** = run failure kinds + the 8 gateway failure kinds (05 §8).
6. **`ClaimDraft.ref`** (`c1`, `c2`…) is a draft-local id the Critique points at; the server assigns `clm_…` ids. `BriefDraft` uses the server ids.
7. **`PanelResponse` holds only `answers`.** `persona_id`, `scenario_id`, `variant` and `valid` are attached by the node, never taken from the model.
8. **Agent schemas avoid `if/then` and cross-file `$ref`** so they can be passed to Gemini structured output as-is. Cross-field rules live in code (below).
9. **Tools never take `workspace_id` / `run_id`.** The registry injects them. Out-of-scope targets return `NOT_FOUND`, same as missing ones.
10. **Safety labels are not in any LLM schema.** SIMULATION, proxy-region and disclaimer text come from the i18n catalog (ADR-013). `persona_card.region_label` is data from the pack manifest; the UI still renders its own label.
11. **Event summaries are English** in these fixtures. Open question for Tayeb: render bn from structured payloads, or have the backend emit summaries in the study `lang`?

## Semantic rules (enforced server-side and in `validate.py`)

- ResearchPlan: unique question and hypothesis ids; `options` present exactly when `kind = CHOICE`, no duplicates case-insensitively; `hypothesis_id` exists; `min_personas ≤ size`; `age_min ≤ age_max`; sensitivity enabled ⇒ ≥ 1 variant. `estimate` is recomputed by the server.
- PanelResponse: exactly one answer per plan question; LIKERT5 → `likert` only, CHOICE → `choice` ∈ options, OPEN → `text` only. Failing after one repair ⇒ stored `valid = false`, counted, never padded.
- ClaimDraft: unique refs; EVIDENCE needs a CHUNK citation (else dropped); SYNTHETIC needs a PANEL_STAT or RESPONSE citation (S7).
- Critique: every `claim_ref` exists and appears once; contradiction refs exist. The deterministic citation result cannot be upgraded by the LLM.
- BriefDraft: every claim id exists in the run (checked against the DB, not in `validate.py`).
- EvidenceSearchStep: SEARCH ⇔ 1–3 queries, FINISH ⇔ none, no repeats case-insensitively. The server also enforces ≤ 6 searches and ≤ 3 decisions per pass and skips queries already run.
- PolicyVerdict: `ALLOW` ⇔ `category = NONE`. Kept out of the JSON Schema because provider structured-output modes do not reliably support `if/then`; a violation triggers the one repair.
- Event streams: gapless `seq` from 1, `id = run_id:seq`, constant `run_id`/`mode`, non-decreasing `ts`, status transitions chain (`from` = previous `to`), ends with a terminal event matching the final status.

## Changing a contract

Additive only within v1 (06 §7). Open a PR touching `contracts/`, regenerate TS types and MSW fixtures, run `python contracts/validate.py`, and get the ADR-012 reviewers' approval.
