# 02: Ingest HTML and text URLs

**What to build:** A Study owner can attach an ordinary HTML page or a direct text URL and see it become a searchable Source or reach `FAILED` with a safe error. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [01: Ingest a text upload](01-ingest-a-text-upload.md)

**Status:** resolved

- [x] The authenticated URL Source API accepts a valid submission as `PENDING`. The worker extracts readable text, retains origin and the fetched-byte SHA-256 digest, and publishes exact-offset Source Chunks and `READY` together.
- [x] Fetches follow the documented HTTP(S), destination, redirect, robots, media type, timeout, and response-size policy. Verify the ingestion checks relevant to E16 with controlled fixtures. Check that instructions in documents stay inert and that policy refusals emit `SOURCE_FETCH_BLOCKED`.
- [x] A permanent policy block, unsupported response, or unreadable page reaches `FAILED` with a safe error and no searchable chunks.
- [x] A fetched response whose bytes match an existing Source in the Study fails as a duplicate and leaves the existing Source usable. Verify a match against an uploaded Source and confirm identical bytes can be attached to different Studies.

## Comments

Verified through the authenticated Source API, worker, PostgreSQL full-text index, and chunk endpoint using controlled DNS and streaming HTTP fixtures. Policy refusal emits `SOURCE_FETCH_BLOCKED` with a Source ID and reason. Both HTML and uploaded text stayed inert during extraction.

The fixtures keep synthetic instructions in extracted HTML and uploaded text and observe only the explicitly submitted URL and its robots request. Separate robots and media-type cases verify policy refusals and their safe audit reason. The full E16 acceptance case requires exercising the durable Evidence Analyst Run once production evidence retrieval is wired into that flow.
