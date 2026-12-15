# Chunk 2 · Database foundation

**BE-01 · P0**
Pantha owns BE-01. Sazid reviews it.

Deliver the PostgreSQL application schema, a reversible Alembic baseline, and a Workspace-scoped async repository. The baseline unblocks authentication, Study and Run persistence, and full-text evidence retrieval. C-01 and INF-04 are present on `pantha/chunk-2`. The vector revision targets `gemini-embedding-2` with a 768-dimensional output. [Implementation tracker](../../planning/team/PANTHA_IMPLEMENTATION_TRACKER.md#2-database-foundation) · [Roadmap](../../planning/09_TASKS_AND_ROADMAP.md#1-task-table)

## Deliverables

1. SQLAlchemy models and migration configuration under `services/core/bebshax/data/`. Use the existing psycopg 3 driver and `DATABASE_URL`, including the plain `postgresql://` URL that the queue already consumes. Keep models grouped by the data they own and follow the repository’s file-size guidance.
2. A reversible `0001_baseline` revision for the application tables and full-text index. Document how to upgrade, inspect the database’s current revision against the migration head, and downgrade a disposable database. Alembic runs as an explicit command. The current `/readyz` behavior continues until Sazid coordinates an application schema deployment gate.
3. A Workspace-scoped async repository with caller-owned transactions and tests that exercise the public interface.
4. A separate vector revision for `gemini-embedding-2`. Enable `vector` and add the nullable `source_chunk.embedding vector(768)` column and a cosine HNSW index. Bake the dimension into the revision so the same migration produces the same schema on fresh and existing databases. The baseline may merge independently. BE-01 remains open until the vector revision also lands.

## Schema and ownership

Use [Contracts and Data §2](../../planning/06_CONTRACTS_AND_DATA.md#2-entities-constraints-and-indexes) for the entity list and baseline constraints. Use the merged [OpenAPI](../../contracts/openapi.yaml) and [C-02 schemas](../../contracts/README.md) for contract facts where planning summaries differ. Include timezone-aware `created_at` on every application table and use server-generated type-prefixed sortable string IDs for application resources. Preserve the documented composite keys for records without resource IDs. The client-provided API idempotency key is a UUID. [ID ADR](../../docs/adr/0001-prefixed-resource-ids.md)

| Area | Baseline requirements |
|---|---|
| Identity and Workspaces | Create `user` and `workspace`. Store unique `firebase_uid` and the user’s display name. Require a valid owner for `PERSONAL` and enforce at most one personal Workspace per owner. Allow ownerless `DEMO` Workspaces. BE-02 provisions personal Workspaces, authenticates users, and enforces DEMO read-only access. INF-09 seeds shared demo content. |
| Studies and Scenarios | Create `study` and `scenario`. Store Study language, selected Persona Pack identifier, version, and update time. Use `en` and `usa` as the contract defaults. Derive `has_runs` and `active_run_id` from Runs. Enforce Scenario positions 1–3, unique positions, and case-insensitive unique labels within a Study. BE-03 validates that every user-facing Study has at least one Scenario and applies edit rules transactionally. BE-03 edits and BE-04 Run creation must coordinate on the Study row before checking edit eligibility or capturing the snapshot. |
| Sources and Chunks | Create `source` and `source_chunk`. Persist Source failure details and enforce per-Study uniqueness for available content hashes. Allow pending Sources without a hash. Keep Chunks unique by `(source_id, ordinal)`. Generate `tsv` from Chunk text using `simple` and add a GIN index. BE-06 uses the same text search configuration for queries. |
| Run records | Create `run`, `run_step`, `run_event`, and `api_idempotency`. Persist Run update time. Initialize `run.event_seq` to zero and keep `(run_id, seq)` as the event key. Persist the event fields required by C-02, including nullable `node`. Apply the Workspace-wide partial unique index to `PLANNING`, `AWAITING_APPROVAL`, `QUEUED`, `RUNNING`, and `VERIFYING` across all modes. BE-04 owns legal transitions, and BE-05 allocates event sequence numbers when it appends events. |
| Persona Packs and Panels | Create `persona_pack`, `panel_member`, `panel_response`, and `panel_stat`. A Study chooses `usa` or `bn_in_proxy` independently of pack provisioning. Keep distinct pack versions with unique `(slug, version)` and at most one active version per slug. Use a prefixed internal ID for the version row and expose its versioned identifier as `<slug>@<version>`, such as `usa@1`. Each Run pins the concrete version used, and its Panel Members retain the card and selection metadata. Persist `panel_stat.n` and allow a null Scenario for cross-scenario statistics. ML-01 and ML-06 build and provision pack content. |
| Claims and Briefs | Create `claim`, `citation`, `contradiction`, and `brief`. Preserve contract-backed fields such as Claim hypothesis ID and published Brief sections, validation plan, counts, disclaimer, attribution, and publication time. Enforce one Brief per Run. BE-07 owns verification, rendering, and publication-time immutability. |
| Model accounting | Create `model_call`. A Panel Response can have an optional same-Run Model Call reference. Expiring an accounting record must leave the Panel Response in place. A Model Call can be recorded before a graph step is complete. |

The baseline has 19 application tables. BE-08 owns `interview` and `interview_turn` if the stretch feature is scheduled. INF-05 owns `jobs` and `jobs_schema_migrations` through its SQL migration runner. Exclude both queue tables from application metadata and Alembic autogenerate. Leave queue job IDs, keys, and the nullable queue `run_id` independent of the application schema. [Queue migration runner](../../services/core/bebshax/jobs/migrate.py)

### Workspace and relationship integrity

- Store `workspace_id` on Workspace-owned records, including nested Study and Run records. Use composite foreign keys to enforce a matching Workspace wherever both child and parent carry it. Apply same-Study constraints to Scenario links and replay ancestry, and same-Run constraints to Panel Member links, contradiction Claims, and other Run-owned references. A Panel Stat’s nullable Scenario still requires a valid Run and Workspace.
- Keep PostgreSQL constraints for row checks, key uniqueness, and referential integrity. Match the contracts for lengths, ranges, and allowed values where the database owns those values. Use indexes that support documented lookups and the `(created_at DESC, id DESC)` order for cursor-paginated records. Feature services own whole-aggregate and lifecycle rules.
- Require a Workspace ID to construct a scoped repository. Every Workspace-owned read and mutation must match that Workspace in SQL, and inserts take their Workspace from the bound scope. Cover wrong-Workspace and mismatched-parent cases. Expose scoped operations with caller-owned transactions. Keep raw sessions, arbitrary SQL, and unbound table queries outside the public repository interface. BE-02 owns how the caller obtains an authorized Workspace and how HTTP errors are mapped.

### Run snapshots, idempotency, and Panel Responses

- Persist a Run’s immutable Study Snapshot. Include Study version, title, decision question, context, market, language, Persona Pack identifier, and ordered Scenario IDs, positions, labels, and descriptions. Store the concrete pack version on the Run. BE-04 captures both at Run creation. Resume and REPLAY retain the original inputs and pack version. REPLAY uses recorded artifacts and events. Source text remains under the Source lifecycle.
- Scope API idempotency uniqueness to `(workspace_id, key)`. Store endpoint, response status and body, expiry, and the owning Study. The Study reference must match the Workspace and cascade on Study deletion. Subsequent requests for a deleted resource follow the normal `404` path. BE-04 implements the 24-hour response replay and expiration behavior.
- Store one Panel Response with one `rsp_` ID per `(run_id, persona_id, scenario_id, variant)`. Keep the response’s answers in a JSONB array. Invalid responses may have an empty array so that failed attempts are counted. C-02 currently requires at least one answer in the schema referenced by the OpenAPI read endpoint. The endpoint and contract owners must reconcile that wire shape before serving empty invalid responses. [Panel worker](../../services/core/bebshax/agents/nodes/panel.py) · [Panel Response contract](../../contracts/agent/panel_response.schema.json)

### Source offsets, deletion, and Citations

- An ordinal is zero-based within its Source. Chunk offsets count Unicode code points in extracted Source text, with an inclusive start and exclusive end. Require nonnegative ordinals and offsets and `char_end > char_start`. BE-06 verifies that the stored Chunk text equals the extracted slice.
- Deleting a Source cascades to its Chunks. The API blocks Source deletion during an active Run. Deleting a Study cascades to its Scenarios, Sources and Chunks, Runs and their records, and stored API idempotency responses.
- Store a Citation’s target kind and ID, plus applicable offsets. Scope the Citation to its Claim and Run. The resolver checks a Chunk target within the Run’s Workspace and Study, and a Panel Stat or Panel Response target within its Run. Allow a missing polymorphic target so a Citation survives a Source purge. Resolve an evidence quote from the current Chunk without keeping a separate durable copy.
- Evidence Citations must resolve at publication. After Source deletion or retention purge, return `resolved: false` with no Chunk text or quote for the missing target. Preserve the original published Brief and Claims, including their published wording and support status, until the Study is deleted. [Citation ADR](../../docs/adr/0002-preserve-briefs-after-source-deletion.md)

## Acceptance

Use the existing disposable PostgreSQL integration entry point and keep the existing queue suite in the run. Record the commands and results in the PR. [Makefile](../../Makefile)

1. Against empty PostgreSQL, upgrade from `base` to `0001_baseline`, verify the database revision against the migration head, downgrade to `base`, and re-upgrade. Check all application tables, representative constraints and indexes, and ORM metadata agreement. Autogenerate should find no application drift.
2. Repeat with the queue SQL migrations and a sample job already present. Verify the sample job and queue migration records survive every step and that Alembic ignores both queue tables.
3. Prove scope through the repository interface and through PostgreSQL. Cover a cross-Workspace read and mutation, a mismatched Workspace write, and a Scenario reference across Studies in one Workspace. Show that callers can commit or roll back multiple scoped operations together.
4. Verify one personal Workspace per owner, the partial unique active-Run index across different Studies in one Workspace, and independent active versions for `usa` and `bn_in_proxy`. Check that a new Run starts with `event_seq = 0` and that invalid Panel Responses can be persisted.
5. Verify Study deletion cascades across the application graph, including idempotency rows. Verify Source deletion removes its Chunks while preserving the Citation target ID, Claim, and Brief. Exercise the later API response in BE-07.
6. Verify the stored search vector and GIN index, representative English and Bangla lookups with `simple`, and an offset fixture containing Bangla text. In the vector follow-up, test the revision from the baseline on a disposable database with existing Chunks and verify existing rows, the fixed dimension, index, and reversibility.
7. Obtain Sazid’s review and record CI and merge evidence in the implementation tracker. Coordinate later deployment and readiness wiring with Sazid.

## Follow-up ownership

BE-02 and BE-03 own authorization, provisioning, and Study and Source API behavior. BE-04 and BE-05 own the Run state machine, event writer, and replay. The plan specifies 30-day Run Event retention and leaves replay after event expiry unspecified. Settle the replay window with those owners before wiring event expiry. BE-06 owns Source extraction, retention execution, and retrieval. BE-07 owns the Publish Gate and Citation reads. BE-08 owns Interviews when scheduled.
