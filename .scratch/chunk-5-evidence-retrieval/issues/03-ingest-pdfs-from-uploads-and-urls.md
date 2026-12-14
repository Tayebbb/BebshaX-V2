# 03: Ingest PDFs from uploads and URLs

**What to build:** A Study owner can upload a text-bearing PDF or attach a direct PDF URL and see the extracted evidence available through the existing Source API. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [02: Ingest HTML and text URLs](02-ingest-html-and-text-urls.md)

**Status:** resolved

- [x] Exercise PDF upload and direct PDF URL intake through the authenticated API and worker. Identical PDF bytes in different Studies produce matching extracted text and offsets through either intake path.
- [x] Retain the original byte digest and applicable origin. Verify chunk ordinals, exact Unicode offsets, and the chunk length cap. Publish complete chunks and `READY` together.
- [x] A PDF that cannot be read or has no extractable text reaches `FAILED` with a safe error and no searchable chunks. Terminal upload outcomes remove staged bytes.
- [x] Preserve the upload size limit and apply the separate URL fetch policy and response limit to URLs.

## Comments

Verified the authenticated upload and URL paths through the ingestion worker, PostgreSQL, and the Source Chunk API. Identical PDF bytes across two Studies yielded identical English and Bangla text, including an emoji, at exact Unicode offsets. Malformed and text-free PDFs failed safely. The PDF above the 5 MiB URL cap was still accepted as an upload, and the upload API rejected a PDF above its 10 MiB cap. The focused intake suite passed all 18 tests.
