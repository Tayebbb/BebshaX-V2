# BebshaX: method and results (DM-03)

BebshaX is a Bangla/English research copilot for Bangladeshi founders. It turns one business decision into a decision brief. Every claim in the brief is labelled **EVIDENCE**, **SYNTHETIC** or **ASSUMPTION**. The synthetic customer panel is a **simulation**, not real customers. BebshaX helps a founder decide what to test; it does not measure real demand.

Every number on this page is a measured result, linked to the report and commit that produced it. Anything not measured yet is listed as pending under Results.

## Architecture

A LangGraph 1.x `StateGraph` ([agents/graph.py](../services/core/bebshax/agents/graph.py)) runs inside a leased Postgres job. Checkpoints are stored in Postgres, and each step is idempotent by `step_key`, so a crashed worker resumes without repeating model calls.

1. **Guard.** A deterministic Bangla/English prefilter runs first, then a policy classifier. It fails closed. Refusal texts come from a fixed catalog.
2. **Planner, then human approval.** The founder approves or edits the plan (`interrupt()`) before any research money is spent.
3. **Evidence Analyst.** A bounded search loop runs over the study's pinned Sources: at most 6 searches, or 3 on a replan. Then it extracts claims. Source text reaches the model only inside escaped `<untrusted_source>` blocks. Stored steps keep passage references, never copies.
4. **Persona panel.** Each persona × scenario × variant gets a fresh context (`Send` fan-out), and persona answers are never cached. Invalid answers are counted and never padded.
5. **Statistics and robustness sweep.** The sweep runs paraphrase, option-reorder and alternate-model variants as far as the budget allows. A variant that does not fit says why.
6. **Critic.** Code checks run first and the AI cannot overrule them: citation resolution, quote match, and numbers that must appear in their source or statistic. An AI judge then checks entailment and contradiction. Unsupported claims are withheld. At most one extra research round can fill a coverage gap.
7. **Synthesizer.** It writes the brief from verified claims only. Code enforces the brief rules: no invented numbers, no "proven demand" wording, a real-world test for every uncertain claim, and study-language output. Safety labels come from the i18n catalog, never from the model.

Only five roles use an LLM (planner, evidence analyst, persona respondent, critic, synthesizer), plus the policy classifier. Everything else is deterministic code. Model access goes through one gateway ([llm/](../services/core/bebshax/llm/)). It applies per-run call and token budgets, retries, a per-provider circuit breaker, JSON-schema output with at most one repair, and a degraded flag whenever it fails over.

A read-only MCP server ([mcp/](../services/core/bebshax/mcp/)) exposes `search_evidence`, `get_brief` and `select_personas`. It uses the API's authentication and workspace scoping.

### Additions since 14 Dec (status labels)

Each addition carries its highest verified level from the [evidence ledger](submission/evidence-ledger.md).
**Built and tested** means unit tests or tests against a real local database pass; it does **not** mean the
product uses it yet. None of these additions is integrated into the product's run worker, deployed, or accepted.

| Addition | What it does | Status |
|---|---|---|
| Customer map (Neo4j) | Published runs, personas, answers, claims and cited sources as a workspace-scoped graph; simulated answers are never linked as evidence | Built and tested on local Neo4j |
| Graph RAG | After normal search, a bounded graph walk (≤ 2 steps, ≤ 30 candidates) adds linked chunks; text always comes from Postgres; falls back to normal search when the graph is off | Built and tested on local Postgres + Neo4j; **not shown to improve retrieval** (ML-07) |
| Research lakehouse (Delta Lake + DuckDB) | Bronze / silver / gold tables, reproducible run snapshots, history and run-to-run comparison | Built and tested on local files; no cloud storage |
| Projection job | Copies each published run into the map and lakehouse from an outbox, with retries | Built and tested; **nothing triggers it yet** (waits on the publish gate) |
| Insights API | `/genome`, `/snapshot`, `/history`, `/compare` pages | Built and tested; empty until projections run |
| Extra MCP tools | Read-only genome, analytics and citation-check tools on the same MCP server | Built and tested; `/mcp` not mounted in the API |
| Real statistics, robustness and citation lookup | Deterministic panel statistics and robustness scoring; Postgres citation lookup | Built and tested; the run worker still uses stand-ins |
| Simulation-quality warnings | Duplicate answers, invalid-answer rate, out-of-brief personas, near-unanimous answers | Built and unit-tested; not shown to users yet |
| Simulated interviews | Follow-up conversation with one persona, drift detection, 4-question limit | Live-tested in an eval script; no API or UI |

## Method

- **Golden studies.** 8 studies (G1–G8) plus 3 Bangla variants, each with a decision question, two scenarios and seed sources ([evals/golden/](../evals/golden/)). They were re-authored for this project; see the Disclosure section.
- **Adversarial cases.** E1–E18 (08 §4), including policy refusals (E11–E13), prompt injection inside a source (E15) and fabricated statistics stated by a source (E17).
- **Seeded fabrications.** 20 fabricated and 15 true claims on G4 ([evals/golden/fabrications/G4.json](../evals/golden/fabrications/G4.json)). They test whether the Critic catches what it should.
- **Exclusions.** Degraded runs and runs that mix providers are excluded from comparisons. Each acceptance report records the commit SHA, the model routes and the prompt versions.
- **Intervals.** A 95% percentile bootstrap over items. When every item agrees, the bootstrap is a single point, so a Wilson interval is shown as well.
- **Human review.** Human labels (plan rubric, citation audit, persona fidelity) are collected on the sheets in [evals/ev02/](../evals/ev02/). Automated verdicts stay hidden until those labels are locked.

## Results (measured)

All results below come from standalone acceptance runs. The production tools (persona selection, statistics, citation resolution, publish gate) were the fixture stand-ins, so the results measure the agents and their rules, not the production data services.

| Result | N | Model | Report (commit) |
|---|---|---|---|
| Fabricated claims caught by the Critic: **20/20** (Wilson 95% CI 0.84–1.00); true claims kept: **15/15** | 35 claims, G4 seeded set | GPT-4o (`gpt-4o-2024-08-06`), `critic@4` | [ai07 LIVE](../evals/reports/2026-12-12-689c48c-ai07-LIVE.md) (`689c48c`) |
| Policy cases decided as expected: **27/27** | E1, E11–E13 and boundary cases | GPT-4o, `policy_classifier@3` | [ai04 LIVE](../evals/reports/2026-12-12-0b7cc43-ai04-live.md) (`0b7cc43`) |
| Schema-valid research plans: **11/11** | G1–G8 incl. 3 Bangla | GPT-4o, `planner@3` | same (`0b7cc43`) |
| Valid panel responses: **48/48** | 24 fixture personas × 2 scenarios, G4-bn | GPT-4o mini, `persona_respondent@2` | [ai06 LIVE](../evals/reports/2026-12-12-fc88ddc-ai06-live.md) (`fc88ddc`) |
| Rule-passing briefs published: **11/11** | G1–G8 incl. 3 Bangla, across two runs | GPT-4o / GPT-4o mini, `synthesizer@3` | [G1–G7](../evals/reports/2026-12-12-45784d6-ai08-LIVE.md) (`45784d6`), [G8, G8-bn](../evals/reports/2026-12-14-7f3450b-ai08-LIVE-focused.md) (`7f3450b`) |
| Bangla briefs ≥ 90% Bengali script: **3/3** | G2-bn, G4-bn, G8-bn | same | same |
| Robustness verdicts produced; one bounded replan then stop: **2/2** | G4, G4-bn | GPT-4o | [ai09 LIVE](../evals/reports/2026-12-14-02d7c57-ai09-LIVE.md) (`02d7c57`) |

| Full workflow vs one-prompt baseline: scenario coverage **8/8 vs 4/8** studies complete; panel diversity **0.18 vs 0.54** (difference −0.36, 95% CI −0.49 to −0.23, the baseline is higher) | G1–G8, paired | GPT-4o / GPT-4o mini | [ev03 LIVE](../evals/reports/2026-12-14-ca44b88-ev03-LIVE.json) (`ca44b88`) |
| Retrieval comparison, plain vs hybrid vs Graph RAG: **no measurable gain from the graph** on the controlled set | Self-built query set (not human-labelled) | none (no model calls) | [ml07](../evals/ml07/README.md) (`ca44b88`) |

The [EV-02 report](../evals/reports/2026-12-14-6634bc3-ev02.md) lists every metric from 08 §3 with its N and interval, or as pending.

**Pending, with no number yet:**

- human citation audit and Critic–human agreement (κ);
- plan-quality rubric;
- persona fidelity and consistency;
- single-agent (A1) and no-Critic comparisons (EV-03; built, not run live);
- the human fabricated-claim audit for EV-03;
- the planted sensitivity set;
- reproducibility on production statistics;
- live re-run variance.

## Limitations

- **The panel is a simulation.** Personas are synthetic. The planned persona pack is a regional **proxy** (Bengali-speaking India), not Bangladesh, and is labelled so. Panel numbers are not market measurements.
- **Closed-question answers were uniform in one run.** In the G4-bn AI-06 LIVE run, both scenarios produced identical Likert distributions, and every persona switched its payment choice to match the scenario. EV-03 then measured it: the one-prompt baseline's panel was more varied than ours (see Results), so we make **no** diversity claim. The baseline's variety may come from one model inventing all 24 customers at once; that is not tested.
- **The tools were stand-ins.** Persona selection, statistics, robustness scoring, citation resolution and the publish gate were fixture implementations in these runs. Real statistics, robustness scoring and citation lookup now exist (see Additions) but the product's run worker does not use them yet. Production evidence search (full-text) exists, but hybrid search has not been verified with live embeddings.
- **The Critic was tested on one set.** It caught every fabrication in the 35-claim G4 set. Earlier prompt versions scored 17/20. One seeded set does not establish general accuracy, and human agreement is still pending.
- **Model routing matters.** GPT-4o mini wrongly refused an allowed tutoring study at the policy classifier, so the accepted route uses GPT-4o for that step. No Gemini or local (Ollama) run has been recorded.
- **E17 behaviour is by design.** When a source states a fabricated statistic, BebshaX reports it as "Source X states…". It is the source's claim, not a verified fact.

## Data and attribution

- **Golden sources and fixture personas.** Team-authored sample documents and 24 team-written fixture persona cards, used for evaluation only.
- **Planned persona pack.** NVIDIA Nemotron-Personas-India (CC BY 4.0), pinned and filtered to Bengali speakers, labelled as a regional proxy. It is not used in any result above.
- **Models.** OpenAI GPT-4o and GPT-4o mini through LiteLLM produced every LIVE result above, as paid API calls.

## Disclosure: legacy reuse

BebshaX V2 was rebuilt from scratch for this event. We used the team's earlier BebshaX project as a reference only; no code was copied.

- Its lessons shaped the evaluation rules, for example "grade outcomes, not structure" and "exclude degraded runs".
- The golden studies G1–G8 were re-authored from its business-matrix briefs.
- Its NMF persona selector scored MRR 0.43, against 0.75 for plain TF-IDF on the same set, so we dropped it. This is a legacy measurement, recorded in [planning/HANDOFF.md](../planning/HANDOFF.md), not rerun here.

## Prompt library

The versioned prompts are public in [agents/prompts/](../services/core/bebshax/agents/prompts/). Every model call records the prompt ID and version.

| Role | Prompt (version) |
|---|---|
| Policy classifier | [policy_classifier.md](../services/core/bebshax/agents/prompts/policy_classifier.md) (`@3`) |
| Planner | [planner.md](../services/core/bebshax/agents/prompts/planner.md) (`@3`) |
| Evidence search decisions | [evidence_search.md](../services/core/bebshax/agents/prompts/evidence_search.md) (`@1`) |
| Evidence extraction | [evidence_analyst.md](../services/core/bebshax/agents/prompts/evidence_analyst.md) (`@6`) |
| Persona respondent | [persona_respondent.md](../services/core/bebshax/agents/prompts/persona_respondent.md) (`@2`) |
| Critic | [critic.md](../services/core/bebshax/agents/prompts/critic.md) (`@4`) |
| Synthesizer | [synthesizer.md](../services/core/bebshax/agents/prompts/synthesizer.md) (`@3`) |
