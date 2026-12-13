# 06: Follow and resume a Run’s event stream

**What to build:** An authorized client can watch a Run move through planning, reconnect during a quiet period, and resume from the last event it received. A terminal recording drains and closes cleanly. See the [Chunk 4 spec](../spec.md).

**Blocked by:** [01: Start a FAKE Run and get a Research Plan](01-start-a-fake-run-and-get-a-research-plan.md)

**Status:** ready-for-agent

- [ ] The authenticated SSE endpoint serves saved and newly committed C-02 events in sequence using `id`, `event`, and `data` fields. Another Workspace’s Run returns `404` before cursor validation.
- [ ] Use `Last-Event-ID` ahead of `after_seq` and resume strictly after the cursor. Start at zero when neither is supplied. Reject malformed, wrong-Run, and ahead-of-tail cursors with `400` before opening the stream. Document the responses in OpenAPI.
- [ ] While events commit during catch-up, a disconnected client can reconnect and receive all remaining events without gaps or duplicates. Emit a `: hb` comment every 15 seconds during quiet periods and release stream resources on disconnect.
- [ ] Deliver the final event before closing. A reconnect from the final event closes promptly. Verify with a terminal recording fixture so this slice can land independently of FAKE approval and cancellation.

