# agents/ — research workflow (AI-03 walking skeleton)

Owner: Samprity. Spec: planning/05 §1–§3, 04 §5, 06 §5. Built on the AI-01 verdict (LangGraph 1.x, `thread_id = run_id`).

```
guard → planner → await_approval (interrupt)
      → evidence_analyst → evidence_done ─┐
      → select_panel → respond × N (Send) → panel_done ─┴→ stats
      → robustness_start → respond × variants (Send) → robustness_done   (if enabled and affordable)
      → critic → replan (once at most) → evidence_analyst → critic
      → synthesizer → publish → END
```

| File | What |
|---|---|
| `graph.py` | Builds the StateGraph |
| `runner.py` | `ResearchRunner.start / approve / resume / cancel_at_approval`, which the job worker calls; maps every failure to a terminal status plus `run.failed` / `run.cancelled` |
| `runtime.py` | `Deps` (injected via the LangGraph runtime context, never checkpointed) and `step()`: run each `step_key` once, check cancellation first, emit node events once |
| `state.py` | Graph state: ids, counters and small objects only |
| `nodes/` | One module per node group |
| `prompts/*.md` | Versioned prompts (`id: planner@1`); the id lands on every `model_call` |
| `validation.py` | Schema loading plus the cross-field rules from `contracts/README.md` |
| `ports.py` | Interfaces to other people's modules, with in-memory stand-ins for tests |
| `fake_llm.py` | Deterministic FAKE answers for the five LLM roles |
| `../tools/registry.py` | Typed tool registry: schema-checked in/out, scope injection, timeouts, tool events |
| `../tools/fakes.py` | FAKE tool implementations until Pantha's land |

## Rules the skeleton already enforces

- **Idempotency by `step_key`.** A completed step returns its stored output instead of running again. Each persona call is its own step (`panel:{variant}:{persona}:{scenario}`). Test: crash mid fan-out, resume in a new runner, and the run makes exactly the same model calls as one that never crashed.
- **Events exactly once.** Every event carries a dedupe key, so the re-executed approval node and resumed steps do not repeat them. Every test validates the stream against `events.schema.json` plus the gapless/terminal rules in `contracts/validate.py`.
- **Cancel** is checked before every step. At approval, `cancel_at_approval()` resumes the run with a cancel decision.
- **Panel responses** live in the DataStore, not only in graph state. An answer that breaks the question rules gets one repair, then is stored invalid and counted, never padded.
- **Untrusted sources** go to the Evidence Analyst in escaped `<untrusted_source>` blocks, so a source cannot close its block. The Synthesizer never sees source text.
- **Critic:** deterministic citation resolution first, and the LLM cannot upgrade an UNSUPPORTED claim. If the LLM output is unusable, claims stay UNSUPPORTED.
- **SYNTHETIC claims** come from DELTA statistics by template, so their numbers are exactly the stats (S7). Safety labels are not generated here.
- **Budget:** the robustness sweep is skipped with a `robustness.skipped` event when it would not fit. Running out mid-run ends `BUDGET_EXCEEDED` with partial data kept.
- **Bounded replan:** at most once, with ≤ 3 extra queries.

## Tests

```
cd services/core && python -m pytest tests/unit -q
```

18 skeleton tests (70 with the gateway), all offline with FAKE models. They cover the happy path (24 × 2 Bangla panel, sweep, 1 invalid response, 1 citation withheld), crash/resume, a resume by a new runner, policy refusal, validation failure, cancel at approval and while running, budget exhaustion, insufficient data, bounded replan, budget-skipped sweep, edited and invalid plans, and source-injection escaping.

One full run was also checked against real Postgres 16 with `AsyncPostgresSaver`: started in one runner, approved in a fresh one, PUBLISHED, and the stream is schema-valid.

## Stand-ins to replace (not my code to write)

| Port / fake | Real implementation |
|---|---|
| `MemoryStore.transition`, `cancel_requested` | Run state machine (Pantha, BE-04) |
| `MemoryStore.emit` | `run_event` writer with seq assignment (Pantha, BE-05) |
| `MemoryStore.get_step` / `put_step` | `run_step` table (Pantha, data/) |
| `MemoryStore` responses, stats, claims | `panel_response`, `panel_stat`, `claim` tables (Pantha) |
| `FakePublishGate` | PublishGate (Pantha, BE-07) |
| `tools/fakes.py` | ML-02, ML-04, ML-05, BE-06, BE-07 (Pantha) |
| Running inside a leased job, staging deploy | Job runner INF-05, staging INF-06 (Sazid) |

AI-03's acceptance says "on staging". That needs Sazid's staging and job runner; everything on my side runs and is tested locally.

## Next (my tasks)

- AI-04: BR-7 classifier for ambiguous cases, a real planner prompt, plan editing with versions.
- AI-05: the model chooses its own searches (≤ 6).
- AI-06: real persona prompt and semaphore tuning.
- AI-07: exact SYNTHETIC number check, contradictions.
- AI-08: synthesizer prompt and Bangla output check.
- AI-09: ALT_MODEL variant.
