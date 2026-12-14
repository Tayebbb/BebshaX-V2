# 05: Search a Run's pinned Sources with full-text search

**What to build:** The Evidence Analyst can call the real `search_evidence` tool and retrieve citable Source Chunks from Sources eligible for a persisted Run. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [01: Ingest a text upload](01-ingest-a-text-upload.md)

**Status:** resolved

- [x] Verify the registry call against a persisted Run and a Source produced through authenticated intake and ingestion. Use the existing PostgreSQL full-text index and query configuration.
- [x] Resolve Workspace and Run from trusted context. Before ranking or limiting results, intersect the Run's pinned Sources with surviving, unexpired `READY` Sources in its Study and any supplied `source_ids` filter.
- [x] Verify isolation across Workspaces and Studies, an empty or absent pinned set, a Source attached or made ready after Run creation, and pinned Sources that are deleted or expired.
- [x] Return schema-valid hits, exact chunk text and offsets, deterministic ordering, and the requested `k` within contract limits. Verify the real tool at the registry seam without storing hits in durable Run search steps.

## Comments

Verified the registry against PostgreSQL using authenticated uploads, the ingestion worker, and persisted Runs. The integration tests cover Workspace and Study isolation, Source eligibility and filtering, retention, exact Unicode offsets, and deterministic limits.
