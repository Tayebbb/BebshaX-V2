# 03: Ingest PDFs from uploads and URLs

**What to build:** A Study owner can upload a text-bearing PDF or attach a direct PDF URL and see the extracted evidence available through the existing Source API. See the [Chunk 5 spec](../spec.md).

**Blocked by:** [02: Ingest HTML and text URLs](02-ingest-html-and-text-urls.md)

**Status:** ready-for-agent

- [ ] Exercise PDF upload and direct PDF URL intake through the authenticated API and worker. Identical PDF bytes in different Studies produce matching extracted text and offsets through either intake path.
- [ ] Retain the original byte digest and applicable origin. Verify chunk ordinals, exact Unicode offsets, and the chunk length cap. Publish complete chunks and `READY` together.
- [ ] A PDF that cannot be read or has no extractable text reaches `FAILED` with a safe error and no searchable chunks. Terminal upload outcomes remove staged bytes.
- [ ] Preserve the upload size limit and apply the separate URL fetch policy and response limit to URLs.
