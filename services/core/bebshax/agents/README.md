# agents/ — research workflow (AI-03 walking skeleton, AI-04 guard and planner, AI-05 evidence analyst, AI-06 persona panel, AI-07 fact checker, AI-08 brief writer, AI-09 robustness sweep, AI-11 extra research round)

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
| `policy.py` | BR-7 keyword prefilter (English + Bangla, HARD/SOFT terms, negation) and the fixed refusal texts |
| `validation.py` | Schema loading; contract rules imported from `contracts/validate.py` (one copy); planner quality rules |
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

## Guard and planner (AI-04)

- **BR-7 in two layers.** The keyword prefilter refuses unambiguous studies (HARD terms such as "clinical efficacy", "election", "12-year-olds", "loan approval", "ঋণযোগ্যতা") with no model call, and no model can overrule it. Ambiguous ones (SOFT terms such as "children", "vote", "skin", "loan") go to the `fast` classifier (`policy_classifier@1`, schema `policy_verdict`). Example: in tutoring, children are the users but parents answer, so the study is allowed. A HARD term the founder rules out ("we make no credit decisions", "চিকিৎসা নয়") also goes to the classifier instead of being refused.
- **Fails closed.** If the classifier gives no valid answer after one repair, or the provider is down, the run stops (`FAILED_LLM_OUTPUT` / `FAILED_PROVIDER`) and never continues unchecked. A provider safety block on the study counts as a refusal.
- **Users see fixed refusal text** per category (`policy.REFUSAL`), never the model's reason.
- **Bangla text** is NFKC-normalized (so both encodings of য় match), and Bangla digits are mapped to ASCII. Matching uses the `regex` library, because the stdlib `re` splits Bangla words at vowel signs.
- **Study text cannot break delimiters.** `<`, `>` and `&` in the JSON inputs are written as `\u` escapes.
- **Planner:** `planner@2`. The gateway checks the schema, the contract rules and the quality rules: every hypothesis tested by a question, at least one LIKERT/CHOICE question, real paraphrases, no leading wording (English and Bangla), at least one evidence query, and no out-of-scope wording. A failure goes back to the model with the exact rule it broke, at most twice.
- **Estimate** is computed server-side and counts every sweep variant in the plan (paraphrase, reorder, alt model).
- **Approval:** the run waits at `interrupt()`, and a worker restart does not approve it. An edited plan must be version `current + 1`, so a stale editor is rejected. It must pass the schema and contract rules, and it is screened against BR-7 again (once per version, idempotent), because an edit can add an out-of-scope question.
- **Golden data:** `evals/golden/studies/` (G1–G8 plus G2/G4/G8 in Bangla) and `evals/golden/policy/cases.json` (E1, E11–E13, credit and boundary cases, each tagged with the layer that must decide it).
- **Acceptance run:** `python evals/ai04/run_ai04.py --mode LIVE` runs guard and planner against the real models and writes `evals/reports/<date>-<sha>-ai04-live.md` plus the plans for the human rubric. FAKE mode only checks the wiring.

## Evidence analyst (AI-05)

- **The model chooses its searches.** It gets the hypotheses, the plan's queries as suggestions, and short snippets of what it has found so far (as untrusted blocks). It answers with an `EvidenceSearchStep`: SEARCH with 1–3 queries, or FINISH. Each search shows up in the run timeline as a `tool.called` event.
- **Limits are enforced by the server, not the prompt:** ≤ 6 searches (≤ 3 on the replan pass), ≤ 3 decisions, a repeated query (compared case- and space-insensitively) ends the loop, and there is at least one search. If the model can't give a valid step after one repair, the loop uses the plan's queries, so a bad answer never leaves the brief without evidence.
- **Extraction** runs once over up to 16 retrieved passages, each in an escaped `<untrusted_source>` block with its source title.
- **Clean-up rules (deterministic):** only EVIDENCE claims are kept, and only those with a CHUNK citation. Duplicates are dropped. An unknown `hypothesis_id` is removed. A claim the model didn't attribute gets a fixed template ("Daily Star states: …" / "…-এর তথ্য অনুযায়ী"), so a source's statistic is never presented as fact (E17). A citation to a passage that wasn't retrieved is kept on purpose: the Critic's `resolve_citation` marks it UNSUPPORTED and the brief withholds it (BR-2), which is the visible check in the demo.
- **Crash-safe:** each decision, each search batch and the extraction is its own `run_step`, so a resumed run repeats none of them.
- **Tool permissions** are enforced inside `tools/registry.py` (`NODE_TOOLS`) on every call, not only in the node helper. The Evidence Analyst can only search; a call outside a node's list raises `ToolNotPermitted`, and the run ends `FAILED_INTERNAL`.
- **Golden sources:** `evals/golden/sources/` holds the G4 sample sources and the adversarial pages E15 (instructions plus a fake closing tag inside a price paragraph) and E17 (an invented 87% figure). The numbers in them are invented and must never be presented as real.
- **Acceptance run:** `python evals/ai05/run_ai05.py --mode LIVE` runs the evidence step alone on G4 in English and Bangla, with a BM25 search (`rank-bm25`) standing in for BE-06. Gates: every claim cited, ≤ 6 searches and search only, E15 has no effect, E17 is attributed. It also reports the exact-quote rate. I checked that the E15 gate fails when a model repeats the injected 95% figure.

## Persona panel (AI-06)

- **One fresh call per persona × scenario × variant** (S2). The request holds one persona card, the scenario and the questions, and no other persona's answers. Persona answers are never cached.
- **Each call has its own seed**, derived from the run seed, persona, scenario and variant. A rerun reproduces it, and no two personas share a random stream.
- **Cards are re-checked before use.** A card under 18 or over 95 (BR-8), one with no region label (BR-15), or a duplicate is dropped and counted in the step summary. If fewer than `min_personas` cards are left, the panel abstains.
- **Answer rules:** each answer needs the field its question kind requires. A fidelity check also rejects a stated age that contradicts the card, and stepping out of role ("as an AI…"), in English and Bangla. A failing answer gets one repair. If it still fails, it is stored as invalid and counted, never replaced.
- **Zero valid responses ends the run** with `FAILED_INSUFFICIENT_DATA` (BR-6, E3), and no brief is written.
- **Concurrency:** LangGraph's `max_concurrency` (8) bounds the fan-out. The gateway also caps calls in flight (`asyncio.Semaphore`) and requests per minute (`aiolimiter`) for each provider, shared by every run in the worker: `BEBSHAX_<GEMINI|SECONDARY|OLLAMA>_MAX_CONCURRENT` and `_RPM`. Set the RPM to the free-tier quota once C-00 records it.
- Persona calls time out after 45 s and allow at most 1024 output tokens.

## Fact checker (AI-07)

Code checks run first, and nothing the AI says can overrule them (`agents/verify.py`, `nodes/critic.py`):

1. **Citations:** every citation goes through `resolve_citation`. A claim is UNSUPPORTED if a citation is missing, doesn't resolve, quotes words that aren't in the passage, or is the wrong kind (evidence must cite a passage; a panel claim must cite a panel statistic or response).
2. **Numbers (S7):**
   - Every number in a panel claim must be a value of the statistic it cites, and the claim must state the effect. A panel claim that passes is SUPPORTED with no AI call, because its wording is a fixed template.
   - Every number in an evidence claim must appear in the cited passage (Bangla digits and thousands separators handled; a number in the source title is ignored).
   - A changed figure is the most common fabrication, so this check is strict on purpose: a false "unsupported" only withholds a claim.
3. **The AI judges the rest** (evidence and assumption claims) in one reasoning-tier call:
   - Passages reach it only as escaped untrusted blocks, so a source cannot instruct the checker.
   - It must give each claim exactly one verdict; one repair is allowed.
   - If no usable answer comes back, every claim it was asked about is UNSUPPORTED (fail safe).
   - If an answer still breaks a rule after the repair, only its unambiguous verdicts are kept: a claim it left out or judged twice stays UNSUPPORTED.
4. **Contradictions** must name two different known claims; reversed duplicate pairs are dropped.
5. **Gaps** must name a known hypothesis that has no supported evidence claim yet. Only then can a gap trigger the one replan.

**Seeded-fabrication check:** `python evals/ai07/run_ai07.py --mode LIVE` runs the checker on `evals/golden/fabrications/G4.json`. The set has 20 fabricated claims (changed or invented numbers, swapped places, reversed findings, invented causes, overgeneralisations, wrong or missing citations, an invented quote, altered panel figures) and 15 true ones.
- Gates: the code checks catch every fabrication they own (12 of 20, in every mode), and LIVE recall on all 20 is at least 0.9 (08 §3).
- Reported, not gated: how many true claims are kept. Its threshold and the agreement with human labels are set in EV-02.
- In FAKE mode the AI judge is a word-overlap stand-in, so meaning reversals get through. Only a LIVE run measures that layer.

## Brief writer (AI-08)

The AI drafts the brief from verified claims only; it never sees source text. Code rules in `agents/brief.py` then check the draft. The AI gets one repair, and anything still wrong is fixed by code, so a bad draft is corrected rather than published or failed:

- **Claim IDs:** only existing claim IDs, one section per key, and empty sections are omitted.
- **BR-3:** unsupported or contradicted claims are never findings. Every one of them appears in Assumptions (or in Contradictions, which is filled from the fact checker's pairs).
- **Sections:** Evidence holds evidence claims; Panel and Robustness hold panel claims (E4).
- **Section text** may not add a number its claims don't contain, and may not use market-share, proven-demand or willingness-to-pay wording (BR-4, English and Bangla). Text that breaks this is removed and the claims stay.
- **Validation plan:** every partial, unsupported, contradicted or fragile claim gets a real-world test, most uncertain first, at most 10. Missing tests come from a fixed catalog in the study language. Test descriptions may name sample sizes.
- **Bangla:** a Bangla brief must be at least 90% Bengali script, counted by script character (Bangla vowel signs aren't `isalpha()`), ignoring IDs and digits.
- **No usable draft:** if no schema-valid draft comes back at all, the run ends `FAILED_LLM_OUTPUT` (E10).
- **Labels:** SIMULATION and proxy-region labels are never in the draft; the UI and export add them from the i18n catalog (ADR-013).

**Acceptance run:** `python evals/ai08/run_ai08.py --mode LIVE --only G4,G4-bn` runs whole studies to a published brief. The gates:
- the run publishes;
- the final brief passes every rule;
- Bangla studies are at least 90% Bangla;
- the run isn't degraded.

In FAKE mode all 11 golden studies pass. This run found a fact-checker bug: numbers inside a quoted scenario name ("1,200 taka per month") were checked as statistics, which threw away G1's and G6's panel findings. That's fixed and tested.

## Robustness sweep (AI-09)

The panel is asked again under variants, and `compute_robustness` (Pantha, ML-05) compares each one with the base answers (S4). A finding is STABLE if its direction holds everywhere, and FRAGILE if it flips under any variant. A fragile finding is labelled in the brief and always gets a real-world test.

- **Paraphrase:** the planner's reworded question (written once, at plan time).
- **Reorder:** the answer options in reverse order.
- **Alt model:** the base questions answered by the reasoning-tier model instead of the fast one, to catch findings that are an artefact of one model. It runs only if that tier really is a different model; otherwise it's dropped with the reason "no second model configured".

**Budget:** variants are picked in that order while the remaining calls and tokens cover them. Tokens are estimated from the average per call so far, doubled for the bigger model, and room is kept for the fact checker and the brief writer.
- A tight budget runs the variants that fit, and the step summary names the ones that didn't and why.
- If none fit, the step sends `robustness.skipped` with reason BUDGET; a sweep turned off in the plan sends DISABLED_IN_PLAN. A skip is never silent.

**Crash-safe:** each variant answer is its own step, so a crash mid-sweep pays for no answer twice (tested against a run without a crash).

## Extra research round (AI-11)

When the fact checker finds a hypothesis with no supported evidence, the run may do one more evidence round for it, then check again.

- **At most once per run.** The second check can report gaps too, but it says "already used" and the run goes on to the brief, so the loop always ends.
- **Only new searches.** Gap queries are compared, ignoring case and spacing, with every query already searched and every planned query. If nothing new is left, there's no round ("every suggested search was already run").
- **Only if the whole round fits the budget:** search decisions plus extraction, then the fact checker and brief writer, each with one repair (`REPLAN_CALLS`). The round can never be what runs the budget out; the brief is still written.
- **Crash-safe decision:** the decision and its queries are made inside the fact checker's step, so a resumed run makes the same decision.
- **Visible:** the round sends `replan.started`, and the fact checker's step summary says whether a round runs or why not.

## Tests

```
cd services/core && python -m pytest tests/unit -q
```

256 tests in all, offline with FAKE models: gateway 52, skeleton 18, AI-04 policy, guard, planner and approval 103 (most are one check per golden study or policy case), AI-05 evidence analyst 15, AI-06 persona panel 20, AI-07 fact checker 18, AI-08 brief writer 17, AI-09 robustness sweep 7, and AI-11 extra research round 6. The skeleton tests cover the happy path (24 × 2 Bangla panel, sweep, 1 invalid response, 1 citation withheld), crash/resume, a resume by a new runner, policy refusal, validation failure, cancel at approval and while running, budget exhaustion, insufficient data, bounded replan, budget-skipped sweep, edited and invalid plans, and source-injection escaping.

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

- AI-04 (remaining): run `run_ai04.py --mode LIVE` once a Gemini key and model ids exist; score the plans with the rubric.
- AI-05 (remaining): run `run_ai05.py --mode LIVE` once a Gemini key exists; switch to Pantha's `search_evidence` (BE-06) when it lands.
- AI-06 (remaining): switch to Pantha's `select_personas` (ML-02) when it lands; set the provider RPM limits from C-00's quota numbers.
- AI-07 (remaining): run `run_ai07.py --mode LIVE` once a Gemini key exists; the human-agreement check (κ ≥ 0.6) comes with EV-02.
- AI-08 (remaining): run `run_ai08.py --mode LIVE` once a Gemini key exists; hook up Pantha's PublishGate (BE-07) when it lands.
- AI-09 (remaining): switch to Pantha's `compute_robustness` (ML-05) when it lands; set the reasoning-tier model so the alt-model variant has a real second model in LIVE.
