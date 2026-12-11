# BebshaX data and API

## Data and provenance

| Record | Role |
| --- | --- |
| Workspace | Access boundary for Studies and their derived records. |
| Study, Scenario, Source | Decision question and context, one to three options, and supporting material. A Source Chunk preserves exact offsets for citation verification. |
| Run, Research Plan | A single execution of a Study and its editable, versioned plan. Record the Run mode and seed for provenance and reproducibility. |
| Persona Pack, Panel Member, Panel Response | A pinned and attributed pack, its selected synthetic Panel Members, and their answers for a Scenario and robustness Variant. Preserve provenance and distinguish the Bengali-speaking India proxy pack from Bangladesh population data. |
| Claim, Citation, Brief | A typed assertion with a support verdict, a reference to a Source Chunk or synthetic panel artifact, and the immutable report published after verification. |

Use the type-prefixed resource identifiers defined by [ADR 0001](adr/0001-prefixed-resource-ids.md). Persisted Claim kinds are `EVIDENCE`, `SYNTHETIC` and `ASSUMPTION`. The guideline's **Alarm** stamp displays a documented limitation, contradiction or verification failure and links to its provenance. See the [conflict record](../docs-analysis/CONFLICTS.md) for the contract boundary.

## HTTP and events

The HTTP interface is planned under `/v1`. The endpoint inventory and request shapes are in [Contracts and Data](../planning/06_CONTRACTS_AND_DATA.md). The checked-in [event schema](../contracts/events.schema.json) and [agent schemas](../contracts/agent/) are available for integration today.

- Use cursor pagination for lists. Send a Firebase ID token on authenticated requests. Apply Workspace authorization to resource lookups and use the structured error `code` for client messages.
- Require `Idempotency-Key` on Run creation, approval, cancellation and replay. Send the reviewed `plan_version` with approval and use the Study version through `If-Match` for edits. Handle a stale write by refreshing the current record.
- Load the Run snapshot from `GET /v1/runs/{id}`. Subscribe to `GET /v1/runs/{id}/events` after the snapshot's `last_seq`, apply events in `seq` order, deduplicate by event ID, and resume after the last applied event using `Last-Event-ID` or `after_seq`. Clients tolerate unknown event types within the same schema version.
- The regular lifecycle is `PLANNING → AWAITING_APPROVAL → QUEUED → RUNNING → VERIFYING → PUBLISHED`. Cancellation, budget exhaustion and failures have distinct terminal states. Published content is available through `GET /v1/runs/{id}/brief`.

## Mock and replay disclosure

Mock and live adapters share feature-facing interfaces. Mock data comes from the same deterministic fixture set across the supported flows. Mock screens display **Prototype data**. Show the replay indicator for replayed Runs and the degraded indicator when the Run reports degraded execution. The synthetic label and the method disclosure apply wherever panel outcomes appear.
