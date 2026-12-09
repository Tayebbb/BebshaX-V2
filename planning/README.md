# BebshaX V2 — Planning Index

**Status: architecture proposal, ready for approval. Planning only; no code.** The legacy repository (`Tayebbb/BebshaX` @ `23ec69d`) was used read-only as a knowledge source.

**Evidence labels used throughout:**

| Label | Meaning |
|---|---|
| V | Verified in source or primary page |
| D | Documented, not verified |
| I | Inferred |
| U | Unknown |
| R | Reported by a secondary source |

All metric values are **targets**, not measurements.

| File | Canonical for |
|---|---|
| [HANDOFF.md](HANDOFF.md) | Kickoff message for teammates: reading order, first tasks, rules, open questions |
| [00_TEAM_BRIEF.md](00_TEAM_BRIEF.md) | 5-minute overview for the team (start here) |
| [01_LEGACY_AUDIT.md](01_LEGACY_AUDIT.md) | What the legacy system is, ML benchmark, RETAIN/REDESIGN/REPLACE/REMOVE/DEFER table, regression knowledge |
| [02_RESEARCH_AND_DECISIONS.md](02_RESEARCH_AND_DECISIONS.md) | CloudCamp rules and rubric (verified), winner patterns, framework comparison, **ADR-001…014**, baselines, risks R1–R7 |
| [03_PRODUCT_SPEC.md](03_PRODUCT_SPEC.md) | Users, workflow, flagships F1–F3, business rules BR-1…14, FR-01…23 (P0/P1/P2), NFR-1…8 |
| [04_SYSTEM_ARCHITECTURE.md](04_SYSTEM_ARCHITECTURE.md) | Context/container diagrams, module boundaries, frontend design, backend services, run/job lifecycle, key sequence |
| [05_AI_ML_ARCHITECTURE.md](05_AI_ML_ARCHITECTURE.md) | Typed state, agent-state graph, node and tool registry, persona ML, panel safeguards S1–S7, memory, model gateway, HITL |
| [06_CONTRACTS_AND_DATA.md](06_CONTRACTS_AND_DATA.md) | ERD, entities, API conventions, endpoints, run states, event schema, agent schemas, compatibility, licensing |
| [07_ENGINEERING_AND_DEPLOYMENT.md](07_ENGINEERING_AND_DEPLOYMENT.md) | Repo tree and ownership, quality gates, CI/CD, environments, operations, cost policy, **threat model** |
| [08_EVALUATION_AND_DEMO.md](08_EVALUATION_AND_DEMO.md) | Eval methods and gates, golden sets G1–G8/E1–E18, ablation, test pyramid, demo script, fallback ladder, rubric mapping |
| [09_TASKS_AND_ROADMAP.md](09_TASKS_AND_ROADMAP.md) | Task table (owner, deps, effort, acceptance, reviewer), traceability, milestones, dependency graph, cut order, assumptions |
| [team/TAYEB.md](team/TAYEB.md), [team/SAMPRITY.md](team/SAMPRITY.md), [team/PANTHA.md](team/PANTHA.md), [team/SAZID.md](team/SAZID.md) | Individual briefs |

## Mermaid diagrams

| Diagram | Location |
|---|---|
| Context | 04 §1 |
| Containers | 04 §2 |
| Key sequence | 04 §6 |
| Agent-state graph | 05 §2 |
| ERD | 06 §1 |
| CI/CD and deployment | 07 §3–§4 |
| Task dependencies | 09 §4 |

## Approval checklist

Before any implementation starts:

- [ ] C-00 rules check done; ADR-001/002/004 confirmed.
- [ ] The team agrees on ownership (09 §1) and the cut order (09 §6).
- [ ] Contracts C-01/C-02 are scheduled first.
