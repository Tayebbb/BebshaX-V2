# SUB-01 AI evidence summary (submission-ready)

All commits below are on `origin/main` at `6a193acb0187639029897ffb5d3ac0de518fd6db` (pushed 14 Dec). Only measured results appear here. Each comes from a standalone acceptance run that used fixture stand-ins for persona selection, statistics, citation resolution and the publish gate. **None of these results shows production readiness.**

## Paste-ready text (AI evidence)

> BebshaX's agent core is built and tested in standalone runs against real models (OpenAI GPT-4o and GPT-4o mini). On our seeded test set of 35 claims about a Dhaka lunch-box decision, the fact checker caught 20 of 20 fabricated claims and kept all 15 true ones (GPT-4o, commit 689c48c). The policy guard handled 27 of 27 safety cases as expected (commit 0b7cc43). Across our 11 golden study variants, including 3 in Bangla, every run published a decision brief that passed our code-enforced brief rules, and all 3 Bangla briefs were at least 90% Bengali script (commits 45784d6 and 7f3450b). The persona panel is a labelled simulation, and these runs used fixture personas and stand-in statistics. Human review of plan quality, citation accuracy and persona fidelity is still in progress.

## Measured results

| Result | Test set | Model / prompt | Commit, report |
|---|---|---|---|
| 20/20 seeded fabrications caught; 15/15 true claims kept | G4, 35 claims | GPT-4o, `critic@4` | `689c48c`, `evals/reports/2026-12-12-689c48c-ai07-LIVE.md` |
| 27/27 policy cases decided as expected | E1, E11–E13, boundaries | GPT-4o, `policy_classifier@3` | `0b7cc43`, `evals/reports/2026-12-12-0b7cc43-ai04-live.md` |
| 11/11 schema-valid plans at the approval step | G1–G8 + 3 Bangla | GPT-4o, `planner@3` | same |
| 48/48 valid panel responses | 24 fixture personas × 2 scenarios | GPT-4o mini, `persona_respondent@2` | `fc88ddc`, `evals/reports/2026-12-12-fc88ddc-ai06-live.md` |
| 11/11 rule-passing briefs, across two runs | G1–G8 + 3 Bangla | GPT-4o / GPT-4o mini, `synthesizer@3` | `45784d6` (G1–G7), `7f3450b` (G8, G8-bn) |
| 3/3 Bangla briefs ≥ 90% Bengali script | G2-bn, G4-bn, G8-bn | same | same |
| Robustness verdicts produced; one bounded replan, then stop | G4, G4-bn | GPT-4o | `02d7c57`, `evals/reports/2026-12-14-02d7c57-ai09-LIVE.md` |

Do not quote any other number. Everything else in the [EV-02 report](../../evals/reports/2026-12-14-6634bc3-ev02.md) is pending.

## Capability status

Columns:

- **Implemented**: the code is on `main`.
- **Tested locally**: unit or PostgreSQL integration tests pass.
- **LIVE tested**: a recorded run against a real model exists.
- **Integrated**: the capability runs in the product Run worker with production services.
- **Deployed**: it runs on staging.

| Capability | Implemented | Tested locally | LIVE tested | Integrated | Deployed |
|---|---|---|---|---|---|
| Policy guard + planner + approval | ✅ | ✅ | ✅ | ❌ worker is FAKE-only | ❌ |
| Evidence Analyst | ✅ | ✅, incl. real PostgreSQL search | ✅ (BM25 stand-in) | ❌ BE-07 and worker activation pending | ❌ |
| Persona panel | ✅ | ✅ | ✅ (fixture personas) | ❌ ML-02 pending | ❌ |
| Fact checker (Critic) | ✅ | ✅ | ✅ | ❌ BE-07, ML-04 pending | ❌ |
| Brief writer | ✅ | ✅ | ✅ | ❌ BE-07 publish gate pending | ❌ |
| Robustness sweep + bounded replan | ✅ | ✅ | ✅ (stand-in scoring) | ❌ ML-05 pending | ❌ |
| Read-only MCP server | ✅ | ✅ | n/a (no model calls) | ⚠️ real search and auth; fixture persona selector | ❌ |
| Evidence search, full-text (Pantha, BE-06) | ✅ | ✅ | n/a | ⚠️ the agent can use it; the worker does not yet | ⚠️ intake disabled until Sazid's gate |
| Hybrid search / embeddings (BE-06) | ✅ | ✅ (controlled vectors) | ❌ | ❌ | ❌ |
| Gemini / Ollama models | adapters only | ✅ | ❌ | ❌ | ❌ |

**Formal acceptance:** AI-04 through AI-09, AI-11 and AI-13 remain **OPEN**. Each waits on its roadmap review (Pantha or Sazid) and, where required, human validation. No human evaluation has been recorded yet.

## Claims that can now be upgraded in the dossier

These are now on `origin/main`, so the ★ rows in the [claims review](SUB-01-ai-claims-review.md) are unblocked:

- **Row 11 (brief writer):** "evaluated LIVE: 11/11 golden variants publish rule-passing briefs (two runs)".
- **Row 12 (robustness sweep):** "evaluated LIVE on the demo study; statistics are a stand-in".
- **Row 20 and §2.12 (MCP):** "implemented and tested, not deployed" (wording is in the review).
- **Row 2:** 469 unit tests.
- **Row 8:** add the PostgreSQL search integration test.

These rows were already outdated, independent of today's push:

- **Row 24 (HTTP API):** implemented.
- **Row 26 (CI, REPLAY, E2E):** implemented. Sazid should confirm the CI runs.
- **Row 13:** full-text evidence search implemented; hybrid not verified.

## Production routing issue: policy classifier

**Issue.** The guard's `policy_classifier` runs on the FAST tier. In the AI-08 full run, the FAST tier was `gpt-4o-mini`, which refused the allowed tutoring study (G8, G8-bn) as `POLICY_REFUSED`. On `gpt-4o-2024-08-06` the same study passed with no code change. AI-04 had already rejected `gpt-4o-mini` for boundary cases.

**Proposal: role-specific, not tier-wide.** Move only the classifier to the REASONING tier and keep every other FAST role on the cheaper model.

| Role | Tier now | Proposed | Calls per run (G4 LIVE) |
|---|---|---|---|
| `policy_classifier` | FAST | **REASONING** | ~1 |
| `persona_respondent` | FAST | FAST (unchanged) | ~250 including the sweep |
| `evidence_search`, `evidence_analyst` | FAST | FAST (unchanged; AI-05 passed LIVE on gpt-4o-mini) | ~4–9 |
| `planner`, `critic`, `synthesizer` | REASONING | REASONING (unchanged) | ~3–6 |

- **Change.** One line in `agents/nodes/guard.py` (`Tier.FAST` → `Tier.REASONING`), owned by Samprity. Configure `BEBSHAX_SECONDARY_REASONING_MODEL=openai/gpt-4o-2024-08-06` and keep `BEBSHAX_SECONDARY_FAST_MODEL=openai/gpt-4o-mini`.
- **Cost.** The classifier uses about 700 input and 20 output tokens per run. The change moves one call per run, not the panel.
- **Gate before enabling.** Re-run the 27 AI-04 policy cases and G8/G8-bn on this mixed route. Note that the robustness ALT_MODEL variant uses the REASONING model as its "other model", so this routing keeps the cross-model check meaningful.
- **Status.** **Proposed, not applied.** It is deliberately not committed before the submission. Until it is applied, deployments must set both tiers to `gpt-4o-2024-08-06`, the verified AI-04 route.

## ML-03 (persona selector evaluation)

- **Owner: Pantha.** Samprity is the second labeller on 40 of the 120 relevance items (about 3 h).
- **Status: not started, blocked.** It depends on ML-06 (persona pack) and ML-02 (selector), and neither exists yet: `bebshax/ml/` is an empty package and `evals/selector/` does not exist. The tracker lists ML-03 as pending.
- **Next step.** Pantha builds the pack and selector and drafts the 120-item set and rubric. Samprity then labels the 40 shared items blind, and κ ≥ 0.6 gates the nDCG results. It is due in M3 (~21 Dec).

## Coordination asks

- **Pantha:**
  - review AI-04 to AI-09 (roadmap reviewer);
  - give dates for BE-07 (citation resolution and publish gate), ML-02, ML-04 and ML-05;
  - when ready, mount `bebshax.mcp.app.http_app()` at `/mcp` in the API (one line in `api/`; see `bebshax/mcp/README.md`);
  - start the ML-03 relevance set.
- **Sazid:**
  - apply the claims-review changes to the dossier before 23:59;
  - confirm the CI, REPLAY and E2E rows;
  - review AI-11;
  - activate real evidence search in the Run worker (`jobs/run_common.py`: replace `search_evidence` with `PostgresEvidenceSearch`, as in the AI-05 integration test).
