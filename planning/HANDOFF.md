# BebshaX V2 — Team Handoff (10 Dec)

> Paste this into the team chat. It is the starting point: read it, then your own `team/<NAME>.md`.

## TL;DR

We are rebuilding BebshaX from scratch for the **CloudCamp International AI Builders Congress**, track **CommerceSphere AI**. The legacy repo is a reference only: do not copy its code.

**The product:** a Bangla/English **synthetic-research copilot for Bangladeshi founders**. A founder asks a business question, the agent plans the study (the founder approves it), gathers cited evidence and asks a panel of independent synthetic personas. It then stress-tests every finding and publishes a decision brief in which **every claim is labelled EVIDENCE / SYNTHETIC / ASSUMPTION**.

| Date | What happens |
|---|---|
| **11 Dec** | Contracts merged, LangGraph spike verdict |
| **14 Dec 23:59 BD** | **Submission closes** (form + video ≤ 181 s). Hard deadline. |
| ~18 Dec | Bangla demo runs live end to end on staging |
| **22 Dec** | Feature freeze |
| 23–25 Dec | Rehearsals: ≥ 20 runs, ≥ 95% success |
| **26 Dec** | Congress Day, live demo at DIU Ashulia |

## Read in this order (about 20 min)

1. [00_TEAM_BRIEF.md](00_TEAM_BRIEF.md): the whole plan in 5 minutes.
2. Your own brief:
   - [team/TAYEB.md](team/TAYEB.md)
   - [team/SAMPRITY.md](team/SAMPRITY.md)
   - [team/PANTHA.md](team/PANTHA.md)
   - [team/SAZID.md](team/SAZID.md)
3. Your tasks in [09_TASKS_AND_ROADMAP.md](09_TASKS_AND_ROADMAP.md) §2. This is the canonical list of owners, dependencies, hours and acceptance criteria.
4. Contracts in [06_CONTRACTS_AND_DATA.md](06_CONTRACTS_AND_DATA.md). Read these before writing any code that another person depends on.

## Who does what

| Person | Owns | Start now (10–11 Dec) |
|---|---|---|
| **Sazid** | Repo, CI, environments, deployment, E2E and eval harness, security, venue fallback laptop, **submission form** | **C-00**: confirm with the organizers our shortlist status, track, demo slot length, venue Wi-Fi and power, and whether edits are allowed after 14 Dec. Then INF-01/02/04 (repo, CI, `make up`). Start the SUB-01 dossier. |
| **Pantha** | OpenAPI, database, auth, run state machine and SSE, evidence store, persona packs, statistics and robustness, publish gate | **C-01** `openapi.yaml`, then **BE-01** schema. Start ML-01/ML-06 persona packs in parallel. *You carry the critical path.* |
| **Samprity** | LangGraph workflow, 5 LLM roles, model gateway, MCP server, event/agent schemas, AI evals, **submission video** | **C-02** event/agent schemas and fixtures, then script and record **SUB-02** with FE-01 screens from Tayeb; continue with **AI-01** LangGraph spike (≤ 4 h; outcome is go or no-go), then **AI-02** gateway |
| **Tayeb** | The entire web app, Bangla i18n, all views, frontend cleanup/performance check, founder conversations | **FE-01** on MSW mocks and provide mock screens to Samprity for the video. Book 3–5 founder conversations (BIZ-01); complete FE-13 after the core frontend is in place. |

**Rules:** one owner per task; the reviewer is listed in 09. Everyone writes tests for their own work, and Sazid verifies across the system.

## Working rules (non-negotiable)

1. **Contracts first.** Shared interfaces change only through a reviewed PR to the contract owner:
   - `openapi.yaml` belongs to Pantha;
   - the event and agent schemas belong to Samprity.

   CI fails on contract drift.
2. **Stay in your own directories** (07 §1). If you need a change in someone else's area, open an issue or PR for them; don't edit it yourself.
3. **Honesty rule.** CloudCamp disqualifies teams for fake demos or for presenting simulated output as real data. Therefore:
   - personas are always labelled as **simulations**, and the Bengali-speaking India pack as a **proxy**;
   - cached runs carry a **REPLAY** badge;
   - the form and the video claim only what actually runs; everything else is marked "planned";
   - every number in the docs is a **target**, not a result.
4. **Branches** (07 §2): trunk-based on a protected `main`. Name branches `<owner>/<task-id>-slug`, open one PR per task ID, keep each PR under about 400 changed lines, and get the reviewer's approval before merging.
5. **No secrets in git.** Never push API keys.

## Decisions already made (don't reopen without a reason)

- **Topology:** a modular monolith in Python: FastAPI `api` and a `worker` on Cloud Run, with Postgres 16 and pgvector. There is no Redis and no Kubernetes.
- **Orchestration:** LangGraph 1.x with PostgresSaver. If the AI-01 spike fails, we use a thin custom asyncio state machine instead.
- **Models:**
  - Gemini as the primary provider;
  - one secondary provider for failover, badged in the UI;
  - Ollama for development, CI evals and the venue-outage fallback.
- **Frontend and platform:** React 19, Vite, TypeScript, TanStack, Tailwind/shadcn and React Flow, with Firebase Auth and Hosting.
- **Personas:** Nemotron-Personas-India (CC-BY-4.0), filtered to Bengali speakers and labelled as a proxy.
- **Persona selection:** a lexical TF-IDF selector. The legacy NMF model scored MRR 0.43 against 0.75 for plain TF-IDF, so we dropped it.

Full rationale: ADR-001…014 in [02](02_RESEARCH_AND_DECISIONS.md).

## Open questions (Sazid resolves these in C-00 today)

| ID | Question | If the answer is bad |
|---|---|---|
| A-8 | Are we a shortlisted finalist with edit access until 14 Dec? | The submission tasks become moot; the plan becomes a post-hackathon build. |
| A-3 | Is reusing prior or legacy work allowed? | Disclose the legacy reuse in the form anyway. |
| A-7 | Do we have a real NRB (non-resident Bangladeshi) advisor? | Without one, claim no NRB points. |
| A-2 | How many hours can each person actually work? | The plan needs about 410 h. Post daily availability; if the burn-down slips, apply the cut order in 09 §6. |

## Daily rhythm

- **Daily stand-up, 15 minutes:** what you finished yesterday, what's next, what's blocking you, and your hours burned against plan.
- **Integration checkpoints** (09 §5):

  | Checkpoint | Date | What gets checked |
  |---|---|---|
  | IC-1 | 11 Dec | Contracts |
  | IC-0 | 14 Dec 20:00 | Claims review before submitting |
  | IC-2 | ~16 Dec | Fake-model run end to end on staging |
  | IC-3 | ~18 Dec | First live Bangla run |
  | IC-4 | ~21 Dec | Evals and edge cases, replay mode, fallback laptop |
  | IC-5 | 22 Dec | Freeze |

- **If you're behind:** say so at stand-up. Cuts follow 09 §6, from the top.
- **Never cut:**
  - the verifier and publish gate;
  - the simulation and proxy labels;
  - the Bangla UI;
  - the REPLAY badge;
  - the security tests;
  - the submission;
  - the venue fallback.

## Definition of done (every task)

- [ ] The acceptance criteria in 09 are met and tests pass in CI.
- [ ] The contract is unchanged, or was changed through a reviewed contract PR.
- [ ] The reviewer from 09 has approved.
- [ ] No unlabelled synthetic, replay or fake output appears anywhere in the UI.
