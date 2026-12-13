# 06: Follow and resume a Run’s event stream

**What to build:** An authorized client can watch a Run move through planning, reconnect during a quiet period, and resume from the last event it received. A terminal recording drains and closes cleanly. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [01: Start a FAKE Run and get a Research Plan](01-start-a-fake-run-and-get-a-research-plan.md)

**Status:** resolved

- [x] The authenticated SSE endpoint serves saved and newly committed C-02 events in sequence using `id`, `event`, and `data` fields. Another Workspace’s Run returns `404` before cursor validation.
- [x] Use `Last-Event-ID` ahead of `after_seq` and resume strictly after the cursor. Start at zero when neither is supplied. Reject malformed, wrong-Run, and ahead-of-tail cursors with `400` before opening the stream. Document the responses in OpenAPI.
- [x] While events commit during catch-up, a disconnected client can reconnect and receive all remaining events without gaps or duplicates. Emit a `: hb` comment every 15 seconds during quiet periods and release stream resources on disconnect.
- [x] Deliver the final event before closing. A reconnect from the final event closes promptly. Verify with a terminal recording fixture so this slice can land independently of FAKE approval and cancellation.

## Comments

Resolved on integration branch `pantha/chunk-4` (commit `6a7ea241cc42a79696644eb5cb5399446d24de2f`). Unit tests (453 passed) and contract checks (`contracts/validate.py`) passed; PostgreSQL integration tests and Docker-based checks require Docker/Postgres in CI.
