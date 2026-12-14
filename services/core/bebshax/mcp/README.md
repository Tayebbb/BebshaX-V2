# bebshax.mcp: read-only MCP server (AI-13, ADR-007)

The server exposes three tools. All of them are read-only and annotated `readOnlyHint`.

| Tool | What it returns |
|---|---|
| `search_evidence(run_id, query, k, source_ids)` | Passages from the Sources pinned to the Run, through BE-06 `PostgresEvidenceSearch`. The text is untrusted source content. |
| `get_brief(run_id)` | The published Brief, with each claim's label, verification result and citation pointers |
| `select_personas(run_id, facets, size, min_personas, seed, query_text)` | A preview of a persona selection. It does not change the Run. This tool uses the fixture selector (`pack_id` `bn_in_proxy@fake`) until ML-02 lands. |

## Auth and scoping

Callers authenticate with the same credentials as the REST API. The caller sends a Firebase ID token, and the server verifies it with the API's `FirebaseTokenVerifier`. It then resolves the Run with the API's workspace authorization query. A missing Run and a Run in another Workspace both return `Not found.` (EV-07). The workspace and run in each call come from that resolution, not from the arguments. Tools go through the shared `ToolRegistry` as node `mcp`, which permits only `search_evidence` and `select_personas` and validates against `contracts/agent/tools.schema.json`.

## Run it

```sh
# stdio, for MCP Inspector or a local agent
DATABASE_URL=... FIREBASE_PROJECT_ID=... BEBSHAX_MCP_TOKEN=<Firebase ID token> python -m bebshax.mcp

# streamable HTTP at http://127.0.0.1:8765/mcp. Each request sends Authorization: Bearer <token>
DATABASE_URL=... FIREBASE_PROJECT_ID=... BEBSHAX_MCP_ALLOWED_HOSTS=api.example.com python -m bebshax.mcp --http
```

To serve `/mcp` from the main API process, Pantha would mount `bebshax.mcp.app.http_app()` in the API app and run its lifespan alongside the API's. That change is in `api/`. Until then, the HTTP server runs as its own process.

## Tests

`tests/integration/test_mcp_server.py` covers:

- the listing contains exactly three read-only tools;
- the owner gets search hits, the Brief and a persona preview;
- a caller from another Workspace gets `Not found.` from all three tools;
- a call without a token is refused;
- an out-of-contract argument is rejected;
- the stdio token path applies the same checks.
