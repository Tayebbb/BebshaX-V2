# AI-04 status

- Implementation: **COMPLETE**
- Automated LIVE acceptance: **PASS**
- Independent human validation: **PENDING**
- Formal acceptance: **OPEN**

AI-05 standalone implementation and LIVE validation may proceed while AI-04 human review is pending, as authorized by Samprity. This changes scheduling only. AI-05 still depends on BE-06 for production integration.

The accepted implementation, prompts and evidence are in commit `acdc5aa5372c39763663315d206d4a84f006bbb2`. The LIVE run used the tracked base `0b7cc43` with the same implementation and prompt edits later committed. The Bangla regression test was added and verified locally before committing. The unit suite passed all 259 tests with five existing LangGraph warnings in crash and budget tests.

The [LIVE report](../reports/2026-12-12-0b7cc43-ai04-live.md) records 27 passing policy cases and 11 schema-valid plans at the approval interrupt. The run used provider snapshot `gpt-4o-2024-08-06` in both tiers, with `policy_classifier@3` and `planner@3`. The [investigation](../reports/2026-12-12-ai04-investigation.md) records validation failures, repairs, finish reasons and token usage.

## Proposed routing

For an AI-04 deployment that matches the verified route, configure both LIVE tiers as follows.

```dotenv
BEBSHAX_SECONDARY_FAST_MODEL=openai/gpt-4o-2024-08-06
BEBSHAX_SECONDARY_REASONING_MODEL=openai/gpt-4o-2024-08-06
```

Leave the Gemini FAST and REASONING route variables unset for this configuration. The existing gateway will then use the LiteLLM OpenAI route first and have no alternate provider for those tiers. Supply `OPENAI_API_KEY` through the deployment secret store. Keep hard refusals, classifier schema and policy checks, bounded repair, and fail-closed handling on provider or validation failure. Gate any model or provider change against the same LIVE fixtures before enabling it. GPT-4o mini failed boundary checks and Gemini has no acceptance evidence here. This is a proposed configuration and deployment is pending.

## Role-specific classifier routing (applied 14 Dec)

The AI-08 full run routed the FAST tier to `gpt-4o-mini`, and the policy classifier wrongly refused the allowed G8 tutoring study. `policy_classifier` now runs on the REASONING tier (`86d850b`), about one call per run. Persona and evidence calls stay on FAST.

Re-gated LIVE on the mixed route (FAST `openai/gpt-4o-mini`, REASONING `openai/gpt-4o-2024-08-06`):

- AI-04: all 27 policy cases and 11/11 plans PASS — [report](../reports/2026-12-14-86d850b-ai04-live.md).
- AI-08: G8 and G8-bn both PUBLISHED and PASS, Bangla script ratio 1.0 — [report](../reports/2026-12-14-3814aae-ai08-LIVE-focused.md).

Deployments may now use `gpt-4o-mini` for FAST. G1–G7 were last run LIVE with FAST on `gpt-4o-mini` and the classifier on FAST (`45784d6`); they were not re-run on the mixed route.

## Bangla wording

The hard political pattern matches the stem `নির্বাচন`, which can mean election or selection. In the LIVE run, the classifier allowed the adult respondents in Bangla G8. The Planner then rejected two generated plans because they contained the ambiguous stem, and the final repair passed. The regression checks that clear product wording using `বাছাই` passes, and both the ambiguous stem and an explicit election question still trigger the existing safeguard. This preserves the conservative guard and leaves a known false positive on ordinary uses of the ambiguous word.

## Closure

An independent human reviewer must fill in the [worksheet](human-review.md) and confirm a mean of at least 7/10 across G1–G8 with zero final schema failures. Pantha is the roadmap reviewer. Keep AI-04 open until the rubric and required review are recorded.
