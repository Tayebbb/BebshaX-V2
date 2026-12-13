# Chunk 3 · Auth and Study APIs

**BE-02 and BE-03 · P0**

Pantha owns both tasks. Sazid reviews BE-02. Tayeb reviews BE-03 after BE-02. Use separate task PRs. BE-01 is merged on `main` and supplies the application schema, server-generated IDs, and Workspace-scoped repository. [Implementation tracker](../../planning/team/PANTHA_IMPLEMENTATION_TRACKER.md#3-auth-and-study-apis) · [Roadmap](../../planning/09_TASKS_AND_ROADMAP.md#1-task-table) · [BE-01 spec](../chunk-2-database-foundation/spec.md)

## BE-02 · Authentication and Workspaces

- Mount the authenticated `/v1` routes on the deployed Core FastAPI app. Keep the existing health routes public. Verify Firebase ID token signatures, issuer, audience, and expiry against trusted Firebase keys for the configured project. Use the verified Firebase UID as the identity key. A usable email claim is required. Return `401 UNAUTHENTICATED` for missing, expired, tampered, or otherwise invalid credentials, and `503 UNAVAILABLE` when the verifier cannot operate. Use the standard error envelope with a request ID. [Authentication policy](../../planning/07_ENGINEERING_AND_DEPLOYMENT.md#L139)
- `GET /v1/me` is the provisioning entry point. In one transaction, create or recover the User by Firebase UID and create or recover their one personal Workspace. Concurrent first requests return the same User and Workspace IDs. Refresh the stored email and display name on each successful call using verified claims. Use the email's local part when the display name is absent or blank, and fit the result to the contract length. Email changes preserve the User and Workspace IDs.
- Provision one ownerless DEMO Workspace per environment through an idempotent bootstrap step that preserves its ID on repeat runs. Return the personal Workspace and shared DEMO Workspace from `/v1/me` with the appropriate `read_only` values. INF-09 seeds Studies, Sources, and replay content into the shared Workspace.
- Accept a verified Firebase identity for DEMO reads, including a first-time visitor who has yet to call `/v1/me`. Other protected routes perform no provisioning. For personal Workspace access, bind the request to the caller's existing User and Workspace. Resolve direct resource IDs with authorization in the database query, then use the authorized Workspace for scoped repository operations. Match both the Workspace and the parent resource for nested lookups.
- Return `404 NOT_FOUND` with the same response shape for missing resources, foreign resources, and mismatched parent-child IDs. Return `403 READ_ONLY_WORKSPACE` for mutations of accessible DEMO resources. Apply those checks before resource-specific request validation, state checks, and side effects. Reuse these access rules for later authenticated routes. [Identity contract](../../contracts/openapi.yaml#L56) · [Workspace persistence](../../services/core/bebshax/data/models/studies.py)

## BE-03 · Studies and Scenarios

| Route | Behavior |
| --- | --- |
| `GET /v1/workspaces/{ws}/studies` | Return a page of Study summaries, including Scenario count and latest Run status. |
| `POST /v1/workspaces/{ws}/studies` | Create the Study and its one to three Scenarios atomically. Return `201`, version 1, and the matching `ETag`. |
| `GET /v1/studies/{id}` | Return the Study with ordered Scenarios, Run state, current version, and matching `ETag`. |
| `PATCH /v1/studies/{id}` | Apply an allowed edit atomically. Return `200`, the incremented version, and matching `ETag`. |
| `DELETE /v1/studies/{id}` | Cascade-delete the Study and its dependent records after checking version and Run state. Return `204`. |

### Validation and resource ownership

- Apply BR-5 and BR-9 and the OpenAPI request bounds. Strip HTML and trim user-facing plain-text input before measuring length and checking case-insensitive Scenario label uniqueness. Validate the cleaned decision question at 15–500 characters and require one to three Scenarios with nonempty labels and descriptions. Preserve Bangla text. Use `422 VALIDATION_FAILED` with field-level details for invalid input.
- Accept `lang` values `en` and `bn`, defaulting to `en`. Accept `persona_pack` values `usa` and `bn_in_proxy`, defaulting to `usa`. A Study can select either pack before its data is provisioned. Validate `market` against MarketFacets and reject an age minimum greater than the maximum.
- Ignore documented client-supplied resource IDs in bodies, including a top-level Study `id` and a nested Scenario `id`. Keep other undeclared request fields invalid. Generate the resource IDs on the server using the existing type prefixes. Derive ownership and parentage from the authorized route. BE-04 covers the Run body case from E6. [Business rules](../../planning/03_PRODUCT_SPEC.md#5-business-rules-canonical) · [Resource ID ADR](../../docs/adr/0001-prefixed-resource-ids.md)

### Edit and deletion rules

- `PATCH` and Study `DELETE` require the current version in `If-Match`. Accept a positive integer as a raw string or a properly quoted ETag. Return `422 VALIDATION_FAILED` for a missing or malformed header after access checks. For a well-formed request, compare the version before checking Run eligibility and return `409 VERSION_CONFLICT` if stale. Expose the `ETag` response header through browser CORS.
- Lock the Study row in the same transaction as the version and Run-state checks and the resulting write. BE-04 acquires the same row lock before creating a Run and capturing its Study Snapshot. Derive `has_runs` and `active_run_id` from Runs belonging to the target Study. An active Run on the target Study blocks every Study PATCH and Study deletion with `409 INVALID_STATE`.
- Once the Study has any Run, reject PATCH requests containing `lang`, `persona_pack`, or `scenarios` with `409 INVALID_STATE`, including requests that supply the existing values. Before any Run, a supplied Scenario list replaces the complete list with new server IDs and positions assigned from input order. A supplied `market` replaces the complete object. Omitted fields retain their values, and `context: null` clears the context. Reject an empty edit with `422 VALIDATION_FAILED`. A successful PATCH increments the version once, including an edit that supplies the existing value of an editable field.

### Pagination

Both Study and Source lists use database keyset pagination by `(created_at DESC, id DESC)`, including stable ordering when timestamps tie. Accept limits 1–100, defaulting to 20. Return `{items, next_cursor}` with an opaque cursor when another page exists and `null` at the end. Bind cursors to the collection and its Workspace or parent Study as applicable. Return `422 VALIDATION_FAILED` for invalid limits or malformed or mismatched cursors after access checks. [API conventions](../../planning/06_CONTRACTS_AND_DATA.md#3-api-conventions)

## BE-03 · Sources

| Route | Behavior |
| --- | --- |
| `POST /v1/studies/{id}/sources` | Accept a JSON URL submission or multipart file upload once ingestion is enabled. Return `202` with a persisted `PENDING` Source. |
| `GET /v1/studies/{id}/sources` | Return a page of the Study's Sources, including ingestion status and any safe failure reason. |
| `DELETE /v1/sources/{id}` | Remove the Source and its dependent evidence records. Return `204`, or `409 INVALID_STATE` while its parent Study has an active Run. |
| `GET /v1/sources/{id}/chunks/{chunk_id}` | Return the Chunk text and stored character offsets only when the Chunk belongs to the named Source in an accessible Workspace. |

### Intake and asynchronous handoff

1. Accept well-formed HTTP(S) URLs and multipart `.pdf`, `.txt`, and `.md` files up to 10 MiB (10,485,760 bytes). Enforce the file limit during intake and return `413 PAYLOAD_TOO_LARGE` when exceeded. Return `422 VALIDATION_FAILED` for malformed URLs, unsupported schemes or file types, and invalid fields. Apply the plain-text rules to the optional title and use a safe URL- or filename-derived title when omitted.
2. Store file bytes in a separate PostgreSQL staging table keyed by Source ID and scoped to its Workspace. The Source records the file size and content hash. Commit the Source, staged bytes when present, and a durable ingestion request in one transaction before returning `202`. Deletion cascades through staging and any outstanding request. The public Source representation exposes metadata according to OpenAPI.
3. Reject duplicate upload bytes within the same Study with `422 VALIDATION_FAILED`, using the existing per-Study content-hash constraint to handle concurrent submissions. The rejected request leaves no staged bytes or ingestion request. Identical files can be attached to different Studies. To retry identical bytes after a terminal upload failure, remove the failed Source and upload it again.
4. BE-06 forwards persisted requests to the existing queue using a stable per-Source idempotency key. A dispatched job must recheck scoped Source existence before processing and before persisting results, so deletion wins even if a job already started. BE-06 performs fetch policy checks, extraction, chunking, and indexing. A policy block or a duplicate discovered after fetching a URL moves the new Source to `FAILED` with a safe `error_message`. A duplicate leaves the existing Source intact. Retain staged bytes across processing retries and clear them when processing reaches a terminal result. The BE-06 retention job also removes remaining staged bytes for expired Sources.
5. Keep Source creation disabled in shared environments until BE-06 ingestion is deployed. An otherwise valid creation request returns `503 UNAVAILABLE` with no persisted Source while disabled. Source reads and deletion ship independently. Before dispatch is enabled, verify that active workers claim only registered job kinds or support the Source ingestion kind. Coordinate this rollout with Sazid. The existing default worker claims unknown kinds and marks them failed. [Queue enqueue](../../services/core/bebshax/jobs/queue.py#L85) · [Worker behavior](../../services/core/bebshax/jobs/worker.py#L131)

### Run and deletion boundaries

- Allow Source attachment to a Study with an active Run. Acceptance attaches it to the Study. BE-04 and BE-06 define whether and when that Run can use it.
- Source deletion checks the parent Study's active Run under the same Study row lock used for Study edits and Run creation. It removes the Source, its Chunks, staged bytes, and undispatched work. Preserve published Briefs, Claims, and Citation target IDs. BE-07 exposes the missing Citation target as unresolved.
- Study deletion removes the full dependent data graph, including staged uploads, Sources, Chunks, Runs, and their records. BE-03 covers explicit deletion and BE-06 owns automatic 30-day Source retention. [Source deletion ADR](../../docs/adr/0002-preserve-briefs-after-source-deletion.md) · [Retention policy](../../planning/06_CONTRACTS_AND_DATA.md#retention-nfr-8)

## Contract changes and delivery

- Review changes to the shared OpenAPI with Tayeb. Document ignored body ID fields in the relevant request schemas while retaining closed schemas for other fields. Document the Study PATCH field and lock semantics, positive-integer header grammar, required Study DELETE `If-Match`, and the applicable `422` validation cases.
- Update Source POST to describe durable acceptance, duplicate upload validation, fetch-policy failures reported asynchronously, and the `503 UNAVAILABLE` response. Use the existing error envelope. Add the applicable verifier availability response to authenticated operations and validation responses to Study and Source lists. Verify examples, lint, and frontend TypeScript and MSW generation with the existing contract tooling. [Shared OpenAPI](../../contracts/openapi.yaml) · [Contract checks](../../contracts/README.md)
- Add reversible application migrations for schema changes. Keep queue-owned tables under the INF-05 migration runner. Verify the normal deployed API entry point against a migrated database and coordinate Firebase configuration, DEMO bootstrap, and the Source activation sequence with Sazid. [Team handoff](../../planning/HANDOFF.md#working-rules-non-negotiable) · [Render blueprint](../../render.yaml)

## Acceptance

| Owner | Evidence required |
| --- | --- |
| BE-02 | Missing, expired, tampered, and wrong-project tokens return `401`. Verifier outage returns `503`. Repeat and concurrent first calls leave one User and one personal Workspace. Profile refresh preserves both IDs. Repeat DEMO bootstrap preserves one shared Workspace and its ID. |
| BE-02 and BE-03 | With two signed-in users, verify own-Workspace access, identical `404` responses for foreign and missing resources, and `404` for a Chunk paired with a sibling Source. Verify DEMO reads with a newly signed-in identity before `/v1/me`. DEMO create, patch, and delete attempts return `403 READ_ONLY_WORKSPACE` with no writes. |
| BE-03 | E1 rejects a title-only Study and a question that is too short after cleaning. The BE-03 portion of E5 rejects duplicate Scenario labels and invalid Scenario counts. E6 ignores Study and Scenario body IDs. E7 stores cleaned plain text, including a Bangla case. Plan panel-size and Run ID cases belong to the later Run APIs. |
| BE-03 | Exercise concurrent Study edits with one current version, create/read/update ETags, browser CORS exposure, and PATCH and DELETE with missing, malformed, and stale headers. Verify active, terminal, and absent Run states, atomic ordered Scenario replacement before a Run, and dependency cascades on Study deletion. |
| BE-03 | Exercise Study and Source pages with tied timestamps, different limits, invalid cursors, wrong-parent cursors, and final-page termination. |
| BE-03 | Exercise URL and file intake with a persisted request, the exact 10 MiB boundary, oversized uploads, bad types and URLs, duplicate and concurrent uploads, and rollback on a failed write. Verify `503` creates no records with intake disabled. Verify attachment remains available during an active Run when intake is enabled. |
| BE-03 with BE-06 handoff | Verify explicit Source and Study deletion clean up staging and outstanding work. Source deletion preserves published Briefs, Claims, and Citation IDs. BE-06 verifies dispatch retry, worker behavior after deletion, asynchronous policy failure, and automatic expiry. |

Run the relevant HTTP, PostgreSQL migration, repository, queue, and contract checks. Record the commands and outcomes in the task PRs and mark the tracker complete after review, CI, and merge. [Evaluation cases](../../planning/08_EVALUATION_AND_DEMO.md#L71)
