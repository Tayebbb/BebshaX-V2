# Source Ingestion Handoff (BE-03 -> BE-06)

This document records the durable handoff contract between Source intake (`BE-03`) and asynchronous ingestion processing (`BE-06`).

## 1. Durable Request, File Staging & Idempotency Key

- `POST /v1/studies/{id}/sources` accepts either an `application/json` URL submission or a `multipart/form-data` file upload (`.pdf`, `.txt`, `.md`) up to and including `10,485,760` bytes (10 MiB, returning `413 PAYLOAD_TOO_LARGE` when exceeded and `422 VALIDATION_FAILED` for unsupported types or invalid fields).
- In one database transaction before returning `202`, the endpoint commits:
  1. The `PENDING` `source` row (with `bytes` and SHA-256 `content_hash` populated for `FILE` uploads),
  2. For `FILE` uploads, the raw bytes and media type in `source_staged_upload` (private PostgreSQL staging table keyed by `source_id` and scoped to `workspace_id`), and
  3. A `PENDING` `source_ingestion_request` row.
- Both `source_ingestion_request` and `source_staged_upload` live in the application schema (not the INF-05 `jobs` table) and reference `source(workspace_id, id)` with `ON DELETE CASCADE`, so `DELETE /v1/sources/{id}` and `DELETE /v1/studies/{id}` automatically remove undispatched requests and staged bytes.
- Duplicate upload bytes within the same Study are rejected with `422 VALIDATION_FAILED` via the `(study_id, content_hash)` unique constraint (`uq_source_study_id_content_hash`), leaving no staged bytes or ingestion request. Identical bytes may be attached to different Studies, and removing a terminal `FAILED` Source frees the constraint so the same bytes can be uploaded again.
- Each request carries a stable per-Source idempotency key: `source-ingest:<source_id>`, and `job_kind = "source.ingest"`.
- BE-06 forwards `PENDING` requests to `JobQueue.enqueue(..., idempotency_key=req.idempotency_key)` and marks the request `DISPATCHED`.

## 2. Worker Existence Checks & Deletion Races

- A dispatched `source.ingest` job must recheck scoped `Source` existence (`workspace_id`, `id`) before fetching/extracting and again before persisting `SourceChunk`s or updating `Source.status`.
- If the `Source` (or parent `Study`) was deleted while the job was queued or running, the worker must exit cleanly without writing chunks or resurrecting state.

## 3. Staging Cleanup, Policy & Duplicate Failures

- For `FILE` Sources, BE-06 reads staged bytes from `source_staged_upload` (keyed by `(workspace_id, source_id)`), retains staged bytes across processing retries, and deletes the `source_staged_upload` row once processing reaches a terminal `READY` or `FAILED` state. The BE-06 30-day retention job also cleans up any remaining staged bytes for expired Sources.
- BE-06 owns URL fetch-policy enforcement (SSRF, private IP ranges, `robots.txt`), content hashing, extraction, chunking, and indexing.
- If a URL is blocked by fetch policy or if fetched bytes match an existing `Source.content_hash` in the same `Study`, BE-06 transitions the newly created `Source` to `status = "FAILED"` with a safe `error_message` and leaves any existing `Source` intact.

## 4. Worker Job-Kind Prerequisite (Activation Gate)

- `bebshax.obs.health.create_app()` currently starts `JobWorker(queue=queue, handlers=default_handlers())` with `kinds=None`.
- When `kinds=None`, `JobWorker.run_once()` claims **any** queued job and immediately marks unknown `kind`s as permanently failed (`retryable=False`).
- Therefore, `SOURCE_INGESTION_ENABLED` defaults to `false` (returning `503 UNAVAILABLE` with no writes). Before enabling `SOURCE_INGESTION_ENABLED=true` or dispatching `source.ingest` jobs in shared environments, coordinate with Sazid to ensure all active workers either register the `source.ingest` handler or restrict `kinds` to supported job kinds.
