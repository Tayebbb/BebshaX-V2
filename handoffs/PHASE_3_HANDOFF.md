# Phase 3 handoff: Contract and API layer
Status: COMPLETE

## What was built (files and folders, one line each)

- `apps/web/src/api/contract/` contains Zod schemas, inferred types, the operation registry and a streaming read model.
- `apps/web/scripts/generate-agent-contracts.py` translates the existing C-02 event, agent and tool schemas into checked-in Zod modules.
- `apps/web/scripts/generate-openapi.ts` emits the client contract at `docs-analysis/openapi.yaml` for all 29 HTTP method/path pairs.
- `apps/web/src/api/interfaces.ts` exposes AuthApi, StudiesApi, EvidenceApi, PlansApi, RunsApi, PersonasApi, BriefsApi, AboutApi and OperationsApi.
- `apps/web/src/api/http-adapter.ts` implements the interfaces with authenticated JSON, multipart, Markdown and resumable SSE.
- `apps/web/src/api/mock-adapter.ts` and `apps/web/src/api/mock/` implement the same interfaces over `mocks/seed.ts`.
- `apps/web/src/api/client.ts`, `config.ts` and `apps/web/.env.example` configure adapter selection.
- `apps/web/src/api/hooks.ts` and `provider.tsx` expose the TanStack Query integration.
- `apps/web/src/api/mock-adapter.test.ts` and `http-adapter.test.ts` verify mock flows, HTTP requests, SSE and the golden event fixtures.

## Key decisions and why

- Shared endpoint metadata drives request validation and OpenAPI generation. Zod request schemas are reusable by Phase 4 forms.
- Approval is a Run subresource. Use the snapshot for plan review and `approveRun` for approval. The simulation spends its panel budget afterward and automatically publishes after verification.
- Content written in either language stays in that Study's language. EN and Bangla fixtures are authored separately. Use the UI catalog for controls, errors and disclosure labels.
- Mock roles and state are local to the client instance. In live mode the application supplies Firebase token retrieval, which the HTTP adapter calls on every request or reconnect.

## Assumptions added (also logged in ASSUMPTIONS.md)

- A-005 covers Study locale, pack, update times, nested Scenarios, list summaries, filter and sort values, and cursor defaults.
- A-006 covers Source multipart fields, async metadata, local TXT/MD ingestion, dedupe and missing Citation targets.
- A-007 covers Study version headers including DELETE, Run versions and approval, cancellation/replay eligibility, budget, usage and node states.
- A-008 covers Persona Pack metadata, Panel Member lookup by filter, interval shapes, combined stats/robustness and pre-availability reads.
- A-009 covers Claim filters, resolved Citation targets, Brief validation and contradiction payloads, pre-publication 404 and two additional ID prefixes.
- A-010 covers Interview bounds, roles and output, authenticated About, public probes, Demo ownership and mock identity.
- A-011 covers worker, model and idempotency table shapes and storage-only projections.
- A-012 covers SSE cursor precedence, terminal 204, replay speed and reference remapping.
- A-013 covers explicit env selection, service root and token provider at app bootstrap.
- A-014 covers in-memory lifecycle and synthetic artifacts, bounded policy fixture, forced terminal failures and pairwise mock deltas.
- A-015 covers additive read enums and uninterpretable SSE payloads. A-004 still keeps the public methodology static.

## Deviations from GUIDELINE.md, docs or Figma (and why)

- The checkout has no root `CLAUDE.md`. Followed the supplied handoff protocol, `AGENTS.md` and `AGENTS.override.md`.
- The generated OpenAPI is the frontend contract. Backend transport details to confirm are recorded in `docs-analysis/ASSUMPTIONS.md` and `CONFLICTS.md`.
- The mock never fetches a remote Source or extracts PDF text. The interface and HTTP adapter accept both, and the mock surfaces their asynchronous failure. TXT and MD uploads have a working bounded local ingestion path.

## Changes to earlier work

- Extended the existing assumption and conflict records with Phase 3 decisions. Phase 1 and 2 handoffs and source specifications are preserved.
- Added approved Zod, TanStack Query and Vitest dependencies to `apps/web`. Phase 2 screens, routes, and styling are unchanged.

## How to run and verify (exact commands, routes, env vars)

- From the repo root, run `python contracts/validate.py` and `python apps/web/scripts/generate-agent-contracts.py`.
- From `apps/web`, run `npm ci`, `npm run typecheck`, `npm test`, `npm run lint`, `npm run build` and `npm run contract:openapi -- --check`.
- From the repo root, validate OpenAPI with `uvx --from openapi-spec-validator openapi-spec-validator docs-analysis/openapi.yaml`.
- From `apps/web`, copy `.env.example` to `.env.local`. For mock use `VITE_API_MODE=mock` and an empty base URL. For live use `VITE_API_MODE=live` and `VITE_API_BASE_URL` set to the service root before `/v1`.
- The Phase 2 foundation still runs with `npm run dev -- --host 127.0.0.1`. The IDs below are ready for Phase 4 route wiring.

## Known issues and open questions for the human

- The service root and Firebase token provider were unavailable for deployed-backend verification. The live adapter was verified with injected HTTP and SSE responses. Confirm the provisional wire details before live rollout.
- Firebase sign-in and sign-out, route guards, query provider mounting, and the `Prototype data` label are UI integration work. Phase 3 supplies `createApiClient`, its returned `mode`, and `ApiProvider`.
- A stale Citation target is returned as null. Existing published records remain immutable. Backend retention behavior still needs confirmation.
- P1 Interview write operations are wired. The documented API has no read/restore endpoint for persisted conversations, and PDF Brief export has no documented endpoint.

## What the next phase must know (APIs, names, conventions, gotchas)

Use one stable client instance from `createApiClient({ getToken, mock: { getRole } })`. Supply a stable QueryClient and a principal/access-specific `scope` to `ApiProvider`. Rotate the scope on sign-in, sign-out or access changes so cache entries cannot cross sessions. Remove the previous user's cache entries on logout. Mock defaults to Founder if a role getter is omitted. Use `dispose()` when the client instance is retired. Use `ApiError.code` and field details for translated errors. Preserve an idempotency UUID across retries of the same action. Version conflicts call for a fresh read.

**Query signatures.** `Req<K>` below is `ApiRequest<K>`. `Query<K>` is `UseQueryResult<ApiResponse<K>, Error>`. `Opts` is `ApiQueryOptions` with `enabled?` and `refetchInterval?`. Request types use `path`, `query?`, `body` and `headers` only when the operation defines them.

| Hook signature | Query key suffix |
| --- | --- |
| `useGetMe(options?: Opts): Query<'getMe'>` | `['auth', 'me']` |
| `useListStudies(request: Req<'listStudies'>, options?: Opts): Query<'listStudies'>` | `['workspaces', request.path.ws, 'studies', request.query ?? {}]` |
| `useGetStudy(request: Req<'getStudy'>, options?: Opts): Query<'getStudy'>` | `['studies', request.path.id]` |
| `useListSources(request: Req<'listSources'>, options?: Opts): Query<'listSources'>` | `['studies', request.path.id, 'sources', request.query ?? {}]` |
| `useGetSourceChunk(request: Req<'getSourceChunk'>, options?: Opts): Query<'getSourceChunk'>` | `['sources', request.path.id, 'chunks', request.path.chunk_id]` |
| `useListRuns(request: Req<'listRuns'>, options?: Opts): Query<'listRuns'>` | `['studies', request.path.id, 'runs', request.query ?? {}]` |
| `useGetRun(request: Req<'getRun'>, options?: Opts): Query<'getRun'>` | `['runs', request.path.id, 'snapshot']` |
| `useGetBrief(request: Req<'getBrief'>, options?: Opts): Query<'getBrief'>` | `['runs', request.path.id, 'brief']` |
| `useGetBriefMarkdown(request: Req<'getBriefMarkdown'>, options?: Opts): Query<'getBriefMarkdown'>` | `['runs', request.path.id, 'brief', 'markdown']` |
| `useListClaims(request: Req<'listClaims'>, options?: Opts): Query<'listClaims'>` | `['runs', request.path.id, 'claims', request.query ?? {}]` |
| `useGetClaim(request: Req<'getClaim'>, options?: Opts): Query<'getClaim'>` | `['claims', request.path.id]` |
| `useListPanel(request: Req<'listPanel'>, options?: Opts): Query<'listPanel'>` | `['runs', request.path.id, 'panel', 'members', request.query ?? {}]` |
| `useGetPanelStats(request: Req<'getPanelStats'>, options?: Opts): Query<'getPanelStats'>` | `['runs', request.path.id, 'panel', 'stats']` |
| `useListPanelResponses(request: Req<'listPanelResponses'>, options?: Opts): Query<'listPanelResponses'>` | `['runs', request.path.id, 'panel', 'responses', request.query ?? {}]` |
| `useGetAbout(request: Req<'getAbout'>, options?: Opts): Query<'getAbout'>` | `['about', request.query?.lang ?? 'en']` |
| `useGetHealth(options?: Opts): Query<'getHealth'>` | `['ops', 'health']` |
| `useGetReadiness(options?: Opts): Query<'getReadiness'>` | `['ops', 'readiness']` |
| `useStreamRunEvents(request: Req<'streamRunEvents'>, options?: { enabled?: boolean }): UseQueryResult<ClientRunEvent[], Error>` | `['runs', id, 'events', request.query ?? {}, request.headers ?? {}]` |

**Mutation signatures.** `Mutation<K>` is `UseMutationResult<ApiResponse<K>, Error, Req<K>, unknown>`. Pass the request to `mutate` or `mutateAsync`.

- `useCreateStudy(): Mutation<'createStudy'>`
- `usePatchStudy(): Mutation<'patchStudy'>`
- `useDeleteStudy(): Mutation<'deleteStudy'>`
- `useCreateSource(): Mutation<'createSource'>`
- `useDeleteSource(): Mutation<'deleteSource'>`
- `useCreateRun(): Mutation<'createRun'>`
- `useApproveRun(): Mutation<'approveRun'>`
- `useCancelRun(): Mutation<'cancelRun'>`
- `useReplayRun(): Mutation<'replayRun'>`
- `useCreateInterview(): Mutation<'createInterview'>`
- `useCreateInterviewTurn(): Mutation<'createInterviewTurn'>`

Every query key begins with `['bebshax', scope]`. Filters, sort and cursor form part of the list key. Study writes invalidate affected workspace lists and Study keys. Source writes invalidate the Study Source lists, and deletion also invalidates cached chunks and Claim details. Run writes invalidate the snapshot, the Study's Run list and its Workspace Study lists. Interview writes return new records and have no read cache to invalidate. Idempotent requests retry temporary errors with bounded exponential backoff honoring Retry-After. Non-idempotent writes perform a single attempt.

Load a snapshot first and capture its initial `last_seq` once per mounted live timeline. Subscribe using that value as `after_seq`; use zero for a replay recording. Pass `enabled: false` until the snapshot is ready and skip live subscription for a snapshot already known to be terminal. The stream resumes from the last applied sequence and deduplicates frames. Use `knownRunEvent(event)` to access discriminated payloads and ignore unknown types or payload shapes. Status/plan/publish/stat events invalidate the matching reads.

**Stable route IDs.**

| Workspace | Study | Run | Route state |
| --- | --- | --- | --- |
| `ws_Personal` | `std_PersonalEN` | `run_PersonalEN` | English published, writable Workspace |
| `ws_Demo` | `std_DemoEN` | `run_DemoEN` | English published with evidence, synthetic stats, a contradiction and a gap |
| `ws_Demo` | `std_DemoBN` | `run_DemoBN` | Bangla published with the same artifact coverage |
| `ws_Demo` | `std_DemoBN` | `run_DemoReplayBN` | Bangla recorded replay |
| `ws_Demo` | `std_DemoBudget` | `run_DemoBudget` | Bangla budget exhausted with degraded indicator |
| `ws_Demo` | `std_DemoPlanBN` | `run_DemoPlanBN` | Bangla plan awaiting approval in a read-only Workspace |

All published seeds and the replay expose `per_Prototype01` through `per_Prototype08` under that Run. Fixture Source and Chunk IDs share the Study suffix, for example `src_DemoBN` and `chk_DemoBN`. To exercise approval and cancellation as Founder, create a fresh Run with `std_PersonalEN`, then use the returned ID in `/studies/std_PersonalEN/plan/:runId` or `/runs/:runId`. Judges can read `ws_Demo`. Visitors can access the public routes and liveness endpoints.

## Verification results (build/lint/typecheck/tests, screenshots path)

- Build, lint and typecheck passed. Vitest passed 14 tests across the mock and HTTP suites, including all 153 golden v1 events.
- The Python fixture validator passed, and OpenAPI generation and the 29-operation contract validated.
- Screenshots were outside the scope of this API-only phase.
