# AI-01 — LangGraph spike: verdict

**Verdict: GO.** Keep LangGraph 1.x + PostgresSaver (ADR-001). The asyncio fallback is not needed.
Owner: Samprity. Reviewer: Sazid.

## Tested setup

- langgraph 1.3.2, langgraph-checkpoint-postgres 3.3.0 (`AsyncPostgresSaver`), psycopg 3.3.10.
- Python 3.12. PostgreSQL 16.2, embedded via `pgserver` (no Docker on the test machine).
- Windows 11. psycopg async needs `WindowsSelectorEventLoopPolicy` on Windows. Linux (Cloud Run) does not.
- `thread_id = run_id`, `durability="sync"`, `max_concurrency=8`.
- Each step ran in its own OS process to stand in for a worker restart.

Reproduce with `pip install -r requirements.txt`, then `python run_spike.py`. It uses `DATABASE_URL` if set, otherwise starts an embedded Postgres. Exit 0 means every check passed.

## Graph

`plan → await_approval (interrupt) → Send × 24 → respond → join`

`responses` uses a list reducer (`operator.add`). Every node records an `attempt` row, which counts raw executions. Model calls go through a `run_step(run_id, step_key)` guard, as 04 §5 describes: a completed step returns its stored output instead of calling the model again. `model_call` rows are the side effect that must never repeat.

## Results

| Check | Result |
|---|---|
| `Send` fan-out over 24 items, merged by the reducer: 24 distinct results | PASS |
| `interrupt()` in process 1, `Command(resume=…)` in process 2 | PASS |
| `await_approval` re-executes from its start on resume (2 executions) | PASS (as documented) |
| The side effect before the interrupt is written once (idempotent insert) | PASS |
| Hard crash (`os._exit`) mid fan-out, a new process continues the run, and the graph finishes with 24 distinct results | PASS |
| No duplicated `model_call` for any step across the crash | PASS (25 calls = plan + 24) |
| Completed nodes before the crashed superstep (`plan`) are not re-run | PASS |

## Findings that change how we build

1. **Recovery granularity is the superstep, not the task.** After the crash, LangGraph re-executed every `respond` task that had started: 20 of 24, including the ones that had finished. Inspection right after the crash showed **0** per-task writes saved for the fan-out, although 14 tasks had completed. Without our own guard, a crash during a 48-call panel would re-spend every call.
   → **Rule:** every LLM node and every fan-out task goes through `run_step` keyed by `step_key` (e.g. `panel:BASE:{persona_id}:{scenario_id}`). This is mandatory, not optional. It also supports FR-12 and EV-06.
2. **In-flight steps are at-least-once.** A task killed between its model call and its `run_step` write will call the model again on resume. This is acceptable, because FR-12 counts duplicates only for *completed* steps. The `model_call` row and the `run_step` row should be written in one transaction where possible, so the gap is as small as it can be.
3. **Code before `interrupt()` runs twice.** In AwaitApproval, everything before `interrupt()` must be an idempotent write (insert … on conflict do nothing), or must move to the previous node.
4. **Persona results belong in our own table, not only in graph state.** 05 §1 already plans this (`responses_ref`, IDs only in state). The spike confirms it: our table survives a crash, while graph state is recovered only at the superstep level.
5. **Use `durability="sync"`** for runs, so a checkpoint is committed before the next superstep starts. `max_concurrency` bounds the fan-out. The panel semaphore from 05 §3 maps onto it.
6. With `max_concurrency=8`, a few tasks were already in flight when the crash trigger fired (15 calls, not 13). Concurrency limits apply per superstep, and budget checks must count in-flight calls.

## Not covered (follow-ups)

- Two workers resuming the same `thread_id` at once. Single ownership is the job lease's responsibility (Sazid, INF-05).
- A real job-queue lease, and cancel checks between supersteps. Both are in AI-03.
- Postgres on Linux/Cloud Run. Only Windows was tested; nothing found is platform-specific apart from the event-loop note.
- Checkpoint size and latency at a 60-persona panel with the robustness variants.
