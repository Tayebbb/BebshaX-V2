# Screen and API coverage

Routes and UI rules come from [GUIDELINE.md](../design/GUIDELINE.md). Planned components and priorities come from [System Architecture §3](../planning/04_SYSTEM_ARCHITECTURE.md#3-frontend-owner-tayeb). The reverse map covers each HTTP method/path in [Contracts and Data §4](../planning/06_CONTRACTS_AND_DATA.md#4-endpoints-planning-level-openapi-summary), including service probes. See the [Make inventory](../design/FIGMA_INVENTORY.md) for observed UI and the [system map](SYSTEM_MAP.md) for contract status. Endpoint paths in the table are relative to `/v1`, except the two probes.

## Screen and action → contract

| Route | Screen and actions | Contract or entity | Coverage gap |
| --- | --- | --- | --- |
| `/` | Public Landing. About and method links, open Demo, sign in, language and theme. | Local Router and catalog/theme. Proposed Firebase sign-in followed by E01 for User and Workspace discovery. Demo selection chooses an authorized DEMO Workspace, then opens Studies. | Firebase provider configuration and Demo entry behavior before sign-in need confirmation. Make Google and email controls are prototype-only. Its landing Claim examples need visibly labeled provenance. |
| `/studies` | Workspace Study list. Search, filter by latest Run status and language, sort recently updated or title, load next page, open a Study or relevant Run, create a Study. Row menu opens latest Run, edits or confirms deletion. | E01, E02, E06 for confirmed deletion, optional E12 for Run history. Make row navigation opens the pending plan, latest Run or edit form. | Search, status, language and alternate sort are absent from E02. Cursor pages cannot provide complete client-only results until loaded. Confirm latest-Run summary fields and the route or disabled state for a Demo Study with no Run. |
| `/studies/new` | Frame the decision. Edit title, question, context, facets, locale, Scenarios and staged Sources. Add, remove and reorder Scenarios; add URL/file, remove staged items; create plan. | E03 creates a Study with Scenarios. E07 and E08 attach or read persisted Sources once it has an ID. E11 starts planning with an idempotency key. | Compound create, upload and Run behavior, recovery after partial success, locale/Persona Pack fields and async Source readiness semantics are unspecified. |
| `/studies/:id/edit` | Load saved Study and Sources, edit and reorder fields, add/remove Sources, save and create plan. | E04/E05, E07–E09, E11. `If-Match` protects the Study version. | Save plus new Run is a multi-request action. Apply the new-form gaps and preserve saved edits if Run creation fails. |
| `/studies/:id/plan/:runId` | Review or reset hypotheses, panel facets/size, questions/options/order, evidence queries, probes, sensitivity, budget and estimate. Approve/start, or exit the plan. | E13 snapshot, E17 SSE (`plan.ready`, `run.status_changed`, `budget.updated`), E14 approval with version and edited Research Plan. Reset/reorder is local form state. Make's “Cancel plan” returns to Studies. E15 is the separate Run cancellation operation. Verify the Run belongs to the route Study. | No standalone plan save/reset or estimate endpoint. Define budget editability, draft state and version rules. The Make editor shows evidence-query IDs even though the schema uses strings. Give actual Run cancellation a clear affordance if exposed from plan review. |
| `/runs/:runId` | Inspect workflow graph, node status, event timeline/filter, budget, panel progress and mode. Cancel eligible Run, follow published Brief, support replay controls and failure cards. | E13 + E17. E15 cancels, E16 creates a replay and E18 serves publication. Node, budget, panel, verification and terminal events drive the displayed state. Local graph/timeline views and filters do not have endpoints. | Separate starting a server REPLAY from replaying an existing recording locally. `speed` is documented for an existing replay stream. Resolve remaining terminal-to-Brief navigation and how to fetch partial artifacts. |
| `/runs/:runId/brief` | View typed Claims, sections, contradiction pairs, assumptions, real-world tests and limits. Filter by type/support/robustness; open Claim stamp and citation drawer; toggle chart/table; explore robustness verdict, variant comparison and diversity; export Markdown or replay. | E18–E21, E23 plus E10 for exact span, or E24 for linked synthetic responses. E16 creates replay where authorized. Brief, Claim, Citation, Contradiction, Panel Stat and Variant. | Filter query parameters and contradiction/validation-plan payload fields need schema confirmation. PDF has no endpoint. Unsupported Claims belong in gaps/contradictions even where Make puts them in findings. |
| `/runs/:runId/evidence` | Inspect Claims, filter by type/support, open a Claim and highlighted Source Chunk, browse Sources, inspect Panel Stat/Response, open Panel Member detail. Planned view includes Claim/source/persona graph. | E20/E21; E10 for a resolved CHUNK; E22–E24 for panel artifacts. E08 lists Study Sources when the Run snapshot identifies the Study. | No Run-scoped Source list, search-artifact inclusion guarantee, or separate graph endpoint. Join supported references from Claim details. Distinguish the Make split viewer from the planned graph. |
| `/runs/:runId/personas/:personaId` | Identity card and field provenance, Scenario/Variant response filters, simulated Interview panel and planned start/send. | E22 Panel Member page, E24 filtered response page, E25 starts published-Run Interview and E26 submits turns. Use E13 to determine state and mode. | No single-member route or member ID filter for E22. No Interview list/read endpoint for restored conversations or seeded transcripts. Confirm permissions and provider behavior before enabling Interview writes. |
| `/about` | Public methodology, safeguards, limitations, Persona Pack attribution and modification notice. | The architecture lists static content. E27 is the proposed About API. Pack manifest supplies dataset provenance. | Confirm the public/authenticated API split. The Make About frame is a placeholder and omits the full attribution. |

Shared shell controls use local UI state for language, theme, skip link, focus and tab state. Workspace/account identity comes from E01, with sign-out through Firebase. Form errors use structured HTTP codes. Read-only controls use Workspace permissions. Loading, empty, error, success and permission states use request and entity state. An unsupported operation remains a coverage gap.

## Endpoint → screen or consumer

| Ref | Method and path | Screen or consumer |
| --- | --- | --- |
| E01 | `GET /me` | Landing after sign in; Studies and protected app shell for identity and access. |
| E02 | `GET /workspaces/{ws}/studies` | Studies list and load more. |
| E03 | `POST /workspaces/{ws}/studies` | New Study save before Source attachment and plan creation. |
| E04 | `GET /studies/{id}` | Edit Study initial state; optional plan header metadata when the Run snapshot lacks it. |
| E05 | `PATCH /studies/{id}` | Edit Study save. |
| E06 | `DELETE /studies/{id}` | Studies row menu and confirmation, mapped from the Make design. Writable Workspace only. |
| E07 | `POST /studies/{id}/sources` | New/Edit Study upload or URL after a Study exists. |
| E08 | `GET /studies/{id}/sources` | New/Edit Study Source status and Evidence Source browse when Study scope fits. |
| E09 | `DELETE /sources/{id}` | New/Edit Study removes a persisted Source. |
| E10 | `GET /sources/{id}/chunks/{chunk_id}` | Brief Citation drawer and Evidence highlighted span. |
| E11 | `POST /studies/{id}/runs` | New/Edit Study create plan, or eligible existing Study workflow. |
| E12 | `GET /studies/{id}/runs` | Studies navigation to an existing Run. **Unplaced** as an explicit paginated history surface. |
| E13 | `GET /runs/{id}` | Plan, Run, and Run subroute guards/context. |
| E14 | `POST /runs/{id}:approve` | Plan approval. |
| E15 | `POST /runs/{id}:cancel` | Run cancel. Plan review would need an explicit Run cancellation action. |
| E16 | `POST /runs/{id}:replay` | Draft mapping to a Run or Brief replay action in a writable Workspace. Existing DEMO replay playback is read-only. |
| E17 | `GET /runs/{id}/events` | Plan waiting state, Run graph and timeline, replay and terminal update. |
| E18 | `GET /runs/{id}/brief` | Published Brief screen. |
| E19 | `GET /runs/{id}/brief.md` | Brief Markdown export. |
| E20 | `GET /runs/{id}/claims` | Brief ledger and Evidence Claims list. |
| E21 | `GET /claims/{id}` | Brief claim/citation drawer and Evidence link resolution. |
| E22 | `GET /runs/{id}/panel` | Run panel access, Evidence panel provenance and Persona identity lookup. |
| E23 | `GET /runs/{id}/panel/stats` | Brief chart/table and Robustness tab, Evidence synthetic citation view. |
| E24 | `GET /runs/{id}/panel/responses` | Persona response history, Evidence synthetic response source. |
| E25 | `POST /runs/{id}/personas/{pid}/interviews` | Persona Interview start, P1. |
| E26 | `POST /interviews/{iid}/turns` | Persona Interview send, P1. |
| E27 | `GET /about` | About, if API-backed. **Unresolved** with static public route. |
| E28 | `GET /healthz` | Infrastructure liveness, no product screen. |
| E29 | `GET /readyz` | Infrastructure readiness, no product screen. |

The proposed read-only product MCP interface (FR-21) has a separate integration audience. The planning docs mention `search_evidence`, `get_brief` and `select_personas` as tools. Their public transport and route are outside the endpoint inventory, and no first-party screen depends on them.

## Run event → UI

| Schema v1 event | Screen and job |
| --- | --- |
| `run.status_changed`, `plan.ready` | Plan becomes reviewable; Run status and route guards update. Refetch the Research Plan snapshot when its version changes. |
| `node.started`, `node.completed`, `node.failed` | Run graph, accessible timeline and node failure detail. |
| `tool.called`, `tool.completed`, `evidence.claims_extracted` | Run timeline and safe verification/evidence summaries. |
| `panel.progress`, `stats.ready`, `robustness.ready`, `robustness.skipped` | Run progress, chart readiness and skip reason; read stored stats from the API. |
| `critic.summary`, `replan.started` | Verification counts, coverage gaps and the additional evidence pass. |
| `budget.updated`, `model.degraded` | Run budget meter and degraded disclosure, carried to derived screens. |
| `brief.published`, `run.completed` | Update Run and enable published Brief navigation. |
| `run.failed`, `run.cancelled` | Terminal status and reason. Keep the user on a truthful Run state. |

## Cross-cutting gaps to resolve before wiring

- **Request/response contract.** Check in OpenAPI for auth exceptions, locale and Persona Pack fields, Study summaries, filters, version headers, error details, partial-run artifacts and pagination sample payloads.
- **Event transport.** Confirm the authenticated SSE client strategy and session renewal. The Firebase bearer header and resumed sequence are required. Map English fixture summaries to a localization strategy.
- **Source ingestion.** Define visibility of per-Run SEARCH artifacts, failed Source reason details and the stale-citation behavior after a Source is removed or expires.
- **UI policy.** Confirm the Make row-menu deletion placement and decide where to expose full Run history. Establish explicit Demo behavior for replay creation, Interview controls and plan editing/cancellation. Retain the Demo read-only boundary.
- **Publish and export.** The approved pipeline publishes automatically after verification. The docs provide neither a manual Publish endpoint nor PDF export transport. Design the workflow around the supported Markdown export and published state.
