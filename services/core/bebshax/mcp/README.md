# bebshax.mcp: read-only MCP server (AI-13, ADR-007; AX-AI-03, AX-AI-05)

The server exposes eight tools. All of them are read-only and annotated `readOnlyHint`. None of them accepts Cypher, SQL or a workspace id.

| Tool | Module | What it returns |
|---|---|---|
| `search_evidence(run_id, query, k, source_ids)` | `server.py` | Passages from the Sources pinned to the Run, through BE-06 `PostgresEvidenceSearch`. The text is untrusted source content. |
| `get_brief(run_id)` | `server.py` | The published Brief, with each claim's label, verification result and citation pointers |
| `select_personas(run_id, facets, size, min_personas, seed, query_text)` | `server.py` | A preview of a persona selection. It does not change the Run. This tool uses the fixture selector (`pack_id` `bn_in_proxy@fake`) until ML-02 lands. |
| `get_genome_neighbors(run_id, start_label, start_id, hops ≤ 2, limit ≤ 30)` | `genome.py` | The Customer Genome neighbourhood of a node (default: the Run), through `GraphStore.neighbors`, inside the Run's workspace. `start_label` is one of the fixed graph labels. |
| `get_segment_hypotheses(run_id, limit ≤ 50)` | `genome.py` | The Run's synthetic panel segment (persona pack, proxy region, persona count) and its projected hypotheses (`UNVALIDATED`). The tool returns `projected: false` when the Run is not in the graph yet. |
| `get_research_snapshot(run_id, max_stats ≤ 500)` | `analytics.py` | The Run's pinned lakehouse snapshot, through `lakehouse.reads.snapshot`. It contains the statistics with n and intervals, the robustness verdicts, and the seed, mode and cost summary. |
| `compare_studies(study_id, left_run_id, right_run_id, max_stats ≤ 500)` | `analytics.py` | A statistic-by-statistic comparison of two Runs of one Study (`lakehouse.reads.compare`), plus the Study's snapshot history |
| `check_claim_support(run_id, claim_id)` | `verify.py` | AX-AI-05 verification. It returns one published claim's type, support and robustness, and resolves every citation. A CHUNK citation resolves to the exact cited span of the Postgres `SourceChunk` text. A PANEL_STAT or RESPONSE citation resolves to its synthetic id. |

`check_claim_support` is not an alias of `get_brief`. `get_brief` lists pointers for the whole Brief. `check_claim_support` follows one claim's pointers to the cited text so that a client can check the claim against its source. A claim that the publish gate withheld returns `Not found.`, the same as an id that does not exist. A withheld claim is UNSUPPORTED or CONTRADICTED and is not an ASSUMPTION. A claim of a Run without a Brief and a claim asked of the wrong Run also return `Not found.`

## Auth and scoping

Callers authenticate with the same credentials as the REST API. The caller sends a Firebase ID token, and the server verifies it with the API's `FirebaseTokenVerifier`. It then resolves the Run with the API's workspace authorization query (`scope.py`). `compare_studies` resolves the Study and checks that each Run belongs to that Study. A missing id and an id in another Workspace both return `Not found.` (EV-07). The workspace in each call comes from that resolution, not from the arguments. Every graph and lakehouse read is filtered by that workspace.

`search_evidence` and `select_personas` go through the shared `ToolRegistry` as node `mcp` and are validated against `contracts/agent/tools.schema.json`. The extension tools are typed and bounded by their MCP input schemas. They run fixed, parameterised reads in `graph.store`, `lakehouse.reads` and, for segment hypotheses, one fixed Cypher query in `genome.py`.

## Optional services

| Service | Enabled by | When it is missing or failing |
|---|---|---|
| Customer Genome graph (Neo4j) | `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD` | The Genome tools return "… is unavailable: the Customer Genome graph is not configured" or "… is unavailable right now". |
| Research lakehouse (Delta + DuckDB) | `BEBSHAX_LAKEHOUSE_ROOT`, a local path or `gs://` URI | The analytics tools return the same kind of "unavailable" error. |

In both cases, the other tools keep working. Errors never include driver or storage details.

## Run it

```sh
# stdio, for MCP Inspector or a local agent
DATABASE_URL=... FIREBASE_PROJECT_ID=... BEBSHAX_MCP_TOKEN=<Firebase ID token> python -m bebshax.mcp

# streamable HTTP at http://127.0.0.1:8765/mcp. Each request sends Authorization: Bearer <token>
DATABASE_URL=... FIREBASE_PROJECT_ID=... BEBSHAX_MCP_ALLOWED_HOSTS=api.example.com python -m bebshax.mcp --http

# add NEO4J_URI/NEO4J_USER/NEO4J_PASSWORD and BEBSHAX_LAKEHOUSE_ROOT to enable the Genome and analytics tools
```

To serve `/mcp` from the main API process, Pantha would mount `bebshax.mcp.app.http_app()` in the API app and run its lifespan alongside the API's. That change is in `api/`. Until then, the HTTP server runs as its own process. The server has been run and tested locally only. It is not deployed.

## Tests

`tests/integration/test_mcp_server.py` covers the core tools:

- the owner gets search hits, the Brief and a persona preview;
- a caller from another Workspace gets `Not found.` from all three tools;
- a call without a token is refused;
- an out-of-contract argument is rejected;
- the stdio token path applies the same checks.

`tests/integration/test_mcp_extended.py` covers the extension tools. It runs against real Postgres and real Neo4j, and it skips without `NEO4J_URI`. It also uses a real Delta lakehouse, filled from real FAKE workflow runs.

- An MCP client over streamable HTTP discovers all eight tools, and all of them are read-only.
- The owner gets each tool's data, including the cited span text.
- Out-of-range `hops` and unknown labels are rejected.
- A stranger gets `Not found.` from every extension tool.
- Withheld, missing and wrong-run claims return `Not found.`, and the error never includes the withheld claim's text.
- A switched-off or failing graph or lakehouse returns "unavailable" while `get_brief` and `check_claim_support` keep working.
