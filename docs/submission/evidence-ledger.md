# Evidence ledger (AX-INF-05)

Every capability we might claim, with where its code is, what tests it and what evidence exists. Use this before
writing any claim into the dossier, the method page, the pitch or the video: **if a row does not say it, do not claim it.**

Checked by `python docs/submission/check_ledger.py`: every path must exist, every commit must be in git, and each row's
commit must be the last commit that touched the row's first file (so a stale row fails the check).
Last full update: 15 Dec, by Samprity. Update a row whenever its status changes, in the same commit as the change.

## Status words

| Word | Means |
|---|---|
| Implemented | Code exists on `main` |
| Unit | Unit tests pass (fakes, no database) |
| Integration | Tests pass against a real local Postgres / Neo4j / Delta lakehouse |
| LIVE standalone | Run on real models through an eval script, **not** through the product's run worker |
| Integrated | Used by the real product path (API → run worker → database) |
| Deployed | Running on staging or production |
| Accepted | Signed off by the named reviewer (none yet) |

Each row lists the highest level reached. **Nothing is Integrated end to end, Deployed or Accepted yet.**

Rubric field and eligibility source wait on AX-INF-00 (organizer answers, not received): column shows `AX-INF-00`.
Demo timestamp waits on the SUB-02 video: column shows `—` until it is recorded.

## Core AI workflow

| Capability | Task | Owner | Highest level | Commit | Code | Test / report | Rubric | Demo | Not yet true |
|---|---|---|---|---|---|---|---|---|---|
| Multi-agent workflow (Guard → Planner → Evidence → Panel → Stats → Robustness → Critic → Synthesizer → Publish) | AI-03 | Samprity | LIVE standalone | `f16f6b2` | `services/core/bebshax/agents/graph.py` | `services/core/tests/unit/agents/test_skeleton.py` | AX-INF-00 | — | Run worker still uses stand-in tools (Sazid) |
| Policy guard refuses minors, medical, political and targeted requests | AI-04 | Samprity | LIVE standalone | `86d850b` | `services/core/bebshax/agents/nodes/guard.py` | `evals/reports/2026-12-14-86d850b-ai04-live.md` | AX-INF-00 | — | Classifier routing fix proposed, not applied |
| Research planner with founder approval | AI-04 | Samprity | LIVE standalone | `3dcc14b` | `services/core/bebshax/agents/nodes/planner.py` | `evals/reports/2026-12-14-86d850b-ai04-live.md` | AX-INF-00 | — | Human plan rubric not scored |
| Evidence analyst with cited claims, ≤ 6 searches | AI-05 | Samprity | LIVE standalone | `de11c8d` | `services/core/bebshax/agents/nodes/evidence.py` | `evals/reports/2026-12-12-06964ce-ai05-live.md` | AX-INF-00 | — | Citation audit (human) not done |
| Synthetic persona panel, answers labelled SYNTHETIC | AI-06 | Samprity | LIVE standalone | `fc88ddc` | `services/core/bebshax/agents/nodes/panel.py` | `evals/reports/2026-12-12-fc88ddc-ai06-live.md` | AX-INF-00 | — | Real persona selector (ML-02, Pantha); fidelity review |
| Critic checks every citation and quote | AI-07 | Samprity | LIVE standalone | `e160ee6` | `services/core/bebshax/agents/nodes/critic.py` | `evals/reports/2026-12-12-fd10eed-ai07-LIVE.md` | AX-INF-00 | — | Fact-checker agreement with humans (κ) not measured |
| Synthesizer brief keeps EVIDENCE / SYNTHETIC / ASSUMPTION apart | AI-08 | Samprity | LIVE standalone | `934c823` | `services/core/bebshax/agents/nodes/synthesize.py` | `evals/reports/2026-12-14-7f3450b-ai08-LIVE-focused.md` | AX-INF-00 | — | PublishGate (BE-07, Pantha) |
| Robustness sweep (reorder / reframe variants) | AI-09 | Samprity | LIVE standalone | `2263a92` | `services/core/bebshax/ml/robustness.py` | `evals/reports/2026-12-14-02d7c57-ai09-LIVE.md` | AX-INF-00 | — | Reviewer verdict |
| One bounded replan | AI-11 | Samprity | Unit | `e160ee6` | `services/core/bebshax/agents/nodes/critic.py` | `services/core/tests/unit/agents/test_replan.py` | AX-INF-00 | — | Termination acceptance report |
| Simulated interviews with drift detection | AI-10 | Samprity | LIVE standalone | `9670b7a` | `services/core/bebshax/agents/interview/session.py` | `evals/reports/2026-12-14-cb327d8-ai10-LIVE.md` | AX-INF-00 | — | Interview API (BE-08), UI (FE-09), human review |
| Model gateway with budgets, repair and fallbacks | AI-02 | Samprity | LIVE standalone | `17ee258` | `services/core/bebshax/llm/gateway.py` | `services/core/tests/unit/llm/test_gateway.py` | AX-INF-00 | — | — |
| Deterministic panel statistics | ML-04 | Samprity | Unit | `a5a4a8c` | `services/core/bebshax/ml/stats.py` | `services/core/tests/unit/ml/test_stats.py` | AX-INF-00 | — | Not called by the run worker yet |
| Simulation-quality warnings | AX-BE-06 | Samprity | Unit | `14c893f` | `services/core/bebshax/ml/quality.py` | `services/core/tests/unit/ml/test_quality.py` | AX-INF-00 | — | Not stored with briefs; no UI (AX-FE-03) |

## Evidence, citations and retrieval

| Capability | Task | Owner | Highest level | Commit | Code | Test / report | Rubric | Demo | Not yet true |
|---|---|---|---|---|---|---|---|---|---|
| Evidence search over pinned, unexpired sources | BE-06 | Pantha | Integration | `eae2ac5` | `services/core/bebshax/domain/sources/search.py` | `services/core/tests/integration/test_evidence_search.py` | AX-INF-00 | — | Hybrid search not verified as better |
| Citation lookup in Postgres (chunk, stat, response), run-scoped | BE-07 | Samprity | Integration | `2459f88` | `services/core/bebshax/domain/runs/citations.py` | `services/core/tests/integration/test_citation_resolution.py` | AX-INF-00 | — | Run worker still uses the fake lookup |
| Graph RAG (graph walk adds chunks, Postgres supplies text) | AX-BE-03 | Samprity | Integration | `eae2ac5` | `services/core/bebshax/graph/retrieval.py` | `services/core/tests/integration/test_graph_rag.py` | AX-INF-00 | — | Not shown better than plain search (ML-07) |
| Retrieval comparison (plain / hybrid / graph) | ML-07 | Samprity | Integration | `ca44b88` | `services/core/tests/integration/test_retrieval_eval_ml07.py` | `evals/ml07/README.md` | AX-INF-00 | — | Self-built queries; 20 human-labelled queries missing |

## Graph, lakehouse and projections

| Capability | Task | Owner | Highest level | Commit | Code | Test / report | Rubric | Demo | Not yet true |
|---|---|---|---|---|---|---|---|---|---|
| Neo4j customer map, workspace-scoped, published runs only | AX-BE-02 | Samprity | Integration | `5169c20` | `services/core/bebshax/graph/store.py` | `services/core/tests/integration/test_graph_neo4j.py` | AX-INF-00 | — | Local Neo4j only; not deployed |
| Delta Lake + DuckDB lakehouse (bronze / silver / gold, snapshots) | AX-BE-04 | Samprity | Integration | `2da044e` | `services/core/bebshax/lakehouse/store.py` | `services/core/tests/unit/lakehouse/test_lakehouse.py` | AX-INF-00 | — | Local files only; no cloud storage |
| Projection job (outbox → graph + lakehouse, retries) | AX-INF-02 | Samprity | Integration | `0ef7a7e` | `services/core/bebshax/domain/projection/worker.py` | `services/core/tests/integration/test_projection_job.py` | AX-INF-00 | — | Nothing enqueues it yet (PublishGate) |
| Insights API: genome, snapshot, history, compare | AX-FE-01/02 backend | Samprity | Integration | `47b541d` | `services/core/bebshax/api/insights/router.py` | `services/core/tests/integration/test_insights_api.py` | AX-INF-00 | — | Empty in the product until projections run |

## MCP

| Capability | Task | Owner | Highest level | Commit | Code | Test / report | Rubric | Demo | Not yet true |
|---|---|---|---|---|---|---|---|---|---|
| Read-only MCP server (evidence, brief, personas), workspace-scoped | AI-13 | Samprity | Integration | `7cc46eb` | `services/core/bebshax/mcp/server.py` | `services/core/tests/integration/test_mcp_server.py` | AX-INF-00 | — | `/mcp` not mounted in the API; no recorded client session |
| Genome, analytics and verification MCP tools | AX-AI-03/05 | Samprity | Integration | `d2226e6` | `services/core/bebshax/mcp/genome.py` | `services/core/tests/integration/test_mcp_extended.py` | AX-INF-00 | — | Same as above |

## Evaluations (measured results only)

| Result | Task | Highest level | Commit | Report | What it may support | What it may **not** support |
|---|---|---|---|---|---|---|
| EV-02 automated metrics: 9 pass, 8 pending humans | EV-02 | LIVE standalone | `cd00489` | `evals/reports/2026-12-14-6634bc3-ev02.md` | The listed metrics with their N and ranges | Any human-reviewed quality claim |
| EV-03 Full vs one prompt (G1–G8): full workflow is complete in 8/8 vs 4/8 scenarios covered | EV-03 | LIVE standalone | `08411e1` | `evals/reports/2026-12-14-ca44b88-ev03-LIVE.json` | "Covers every scenario" | **"More diverse panel"** (one prompt scored higher: −0.36) |
| EV-03 A1 and Full − Critic arms | EV-03 | Unit (FAKE run) | `822a226` | `evals/ev03/README.md` | Nothing yet | Any comparison; not run LIVE |
| ML-07 retrieval comparison | ML-07 | Integration | `ca44b88` | `evals/ml07/README.md` | "Graph RAG is built and adds linked chunks" | "Graph RAG improves retrieval" |

## Never claim

- Real customer demand, revenue, targeting effectiveness or business-model validation (no real evidence).
- That simulated personas represent the real population; quality warnings are about the simulated panel only.
- Production readiness, deployment or end-to-end integration for any row above.
- Human-reviewed or accepted status for any task (no reviews entered).
- Organizer confirmation of eligibility or scoring (AX-INF-00 pending).
