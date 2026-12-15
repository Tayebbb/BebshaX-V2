# BebshaX system architecture

BebshaX helps early-stage Bangladeshi founders decide what to investigate next. A Study frames a decision with one to three Scenarios. An approved Research Plan guides evidence gathering and a synthetic Panel. The resulting Brief discloses the source and limitations of each Claim. Synthetic results support decisions and never constitute a measure of demand.

## System boundaries

| Layer | Responsibility |
| --- | --- |
| Web app | React and TypeScript with Router, Tailwind, shadcn/ui, Recharts and React Flow. The English and Bangla catalog supplies interface copy. Routes and visual rules come from the [interface guideline](../design/GUIDELINE.md). |
| Web data access | Components call feature hooks over API interfaces. The mock adapter uses shared fixtures under `mocks/`, with recorded event streams available under [contracts/fixtures](../contracts/fixtures/). A live adapter implements the same interfaces using the HTTP and event contracts. |
| API and domain | The planned FastAPI process authenticates requests, enforces Workspace access and applies Study, Run and Brief rules. The API accepts asynchronous work and returns the current Run snapshot. |
| Worker | The planned worker leases Postgres jobs and invokes the LangGraph workflow. The workflow checkpoints by Run ID at approval and reuses stored steps when resuming. |
| Persistence | The planned Postgres and pgvector store holds Workspace-scoped records, indexed Source Chunks, job leases, graph checkpoints and the Run event log. Object storage holds persona packs, uploads and exports. |
| External services | The deployment plan uses Firebase Auth and Cloud Run. Agent nodes reach model providers through the gateway, which handles schema validation, budgets and failover. External evidence enters through scoped tools. |

## Access and control flow

- Visitors can read the public product and methodology pages. Founders manage their Studies and Runs within a writable Workspace. Judges inspect the read-only Demo Workspace. API authorization enforces the Workspace boundary on reads and writes.
- The Run guards and validates the Study, drafts a Research Plan, and pauses for founder approval. The founder may edit the plan before approving it. Evidence gathering and synthetic panel work start after approval.
- After approval, evidence collection and persona responses feed statistics and verification. Approved budgets bound model calls and optional robustness work. The workflow can run one bounded additional evidence pass when verification identifies a gap.
- Deterministic checks resolve Citations and validate figures. A model verdict cannot override a failed deterministic check. The Publish Gate controls which Claims reach the immutable Brief.
- Workspace and Run scope are injected into tools. Treat retrieved content and model output as untrusted data. Keep persistence and provider details behind the workflow's injected interfaces.

## Repository status

The repository contains the [workflow and its test doubles](../services/core/bebshax/agents/README.md), the [model gateway](../services/core/bebshax/llm/README.md), and the [versioned event and agent schemas](../contracts/README.md). The production web stack, HTTP API, durable storage adapters and deployment described here are architecture targets. The workflow README lists the in-memory stand-ins and the production integrations they require.

Continue with [Data and API](DATA_AND_API.md) for the client integration boundaries. The detailed proposals live in [System Architecture](../planning/04_SYSTEM_ARCHITECTURE.md), [AI/ML Architecture](../planning/05_AI_ML_ARCHITECTURE.md), and [Engineering and Deployment](../planning/07_ENGINEERING_AND_DEPLOYMENT.md).
