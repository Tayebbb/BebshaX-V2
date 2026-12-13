# Source Ingestion Handoff (BE-03 -> BE-06)

This document records the durable handoff contract between Source intake (`BE-03`) and asynchronous ingestion processing (`BE-06`).

## 1. Durable Request & Idempotency Key

- `POST /v1/studies/{id}/sources` commits the `PENDING` `source` row and a `PENDING` `source_ingestion_request` row in the same database transaction before returning `202`.
- `source_ingestion_request` lives in the application schema (not the INF-05 `jobs` table) and cascades on `source(workspace_id, id)` deletion, so `DELETE /v1/sources/{id}` and `DELETE /v1/studies/{id}` automatically remove undispatched requests.
- Each request carries a stable per-Source idempotency key: `source-ingest:<source_id>`, and `job_kind = "source.ingest"`.
- BE-06 forwards `PENDING` requests to `JobQueue.enqueue(..., idempotency_key=req.idempotency_key)` and marks the request `DISPATCHED`.

## 2. Worker Existence Checks & Deletion Races

- A dispatched `source.ingest` job must recheck scoped `Source` existence (`workspace_id`, `id`) before fetching/extracting and again before persisting `SourceChunk`s or updating `Source.status`.
- If the `Source` (or parent `Study`) was deleted while the job was queued or running, the worker must exit cleanly without writing chunks or resurrecting state.

## 3. Asynchronous Policy & Duplicate Failures

- BE-06 owns URL fetch-policy enforcement (SSRF, private IP ranges, `robots.txt`), content hashing, extraction, chunking, and indexing.
- If a URL is blocked by fetch policy or if fetched bytes match an existing `Source.content_hash` in the same `Study`, BE-06 transitions the newly created `Source` to `status = "FAILED"` with a safe `error_message` and leaves any existing `Source` intact.

## 4. Worker Job-Kind Prerequisite (Activation Gate)

- `bebshax.obs.health.create_app()` currently starts `JobWorker(queue=queue, handlers=default_handlers())` with `kinds=None`.
- When `kinds=None`, `JobWorker.run_once()` claims **any** queued job and immediately marks unknown `kind`s as permanently failed (`retryable=False`).
- Therefore, `SOURCE_INGESTION_ENABLED` defaults to `false` (returning `503 UNAVAILABLE` with no writes). Before enabling `SOURCE_INGESTION_ENABLED=true` or dispatching `source.ingest` jobs in shared environments, coordinate with Sazid to ensure all active workers either register the `source.ingest` handler or restrict `kinds` to supported job kinds.
