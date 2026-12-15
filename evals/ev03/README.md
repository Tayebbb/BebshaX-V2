# EV-03 architecture ablation: B0 vs Full (LIVE, 14 Dec)

**Status: automated arms measured; fabricated-claim audit (human) pending; A1 and Full−Critic not run.**
Raw report: [2026-12-14-ca44b88-ev03-LIVE.json](../reports/2026-12-14-ca44b88-ev03-LIVE.json).
Re-run: `python evals/ev03/run_ev03.py --mode LIVE` from `services/core` with the LIVE env (see ai04/status.md).

## Setup
- Studies G1–G8 (English), seed 42, one run per arm per study, no degraded runs.
- Models: gpt-4o-2024-08-06 (reasoning tier), gpt-4o-mini (fast tier), via the configured LIVE routes.
- Sources: the same three fixture chunks for both arms (FakeTools corpus; product retrieval is not wired into runs yet).
- **Full** = the graph workflow (policy → plan → approve → panel → evidence → stats → critic → synthesizer).
- **B0** = one reasoning-tier call: "act as 24 customers … answer these questions … write a brief with citations".
  It gets the same study, sources and the Full run's approved questions, so both arms answer the same questions.
- Paired percentile bootstrap over the 8 studies, B = 2000, seed 7. Δ = Full − B0.

## Results

| Metric | Full (mean) | B0 (mean) | Δ Full − B0 | 95% CI | CI excludes 0 |
|---|---|---|---|---|---|
| Run success | 8/8 published | 8/8 parsed | 0 | [0, 0] | no |
| Panel completeness (persona × scenario answered) | 1.00 | 0.75 | +0.25 | [0.06, 0.44] | **yes** |
| Panel diversity (normalised entropy, closed questions) | 0.181 | 0.541 | **−0.36** | [−0.49, −0.23] | **yes** |
| Citation structural validity (evidence claims citing provided chunks) | 1.00 (n=2) | 1.00 | 0 | n = 2 studies | no |
| Wall-clock | 75.7 s | 26.6 s | +49.1 s | [40.8, 58.6] | yes |
| Model calls | 208 | 1 | +207 | [192, 222] | yes |
| Tokens | 219k | 4.2k | +215k | [199k, 231k] | yes |

## Decision rule (08 §5, §2 diversity row) applied
- **Diversity: Full is less diverse than B0, and the CI excludes 0.** Under 08 §2 the S2 diversity claim
  ("the graph panel is more diverse than a single prompt") is **dropped from the pitch**. This matches the AI-06
  observation that personas give near-identical closed answers. Caveat: entropy measures spread, not realism;
  B0's spread comes from one model inventing all 24 customers at once and may be artificial.
- **Completeness: Full answers every persona × scenario; B0 skipped a whole scenario in 4 of 8 studies.**
  This is an advantage Full can claim (CI excludes 0).
- **Citation validity:** no difference can be claimed. Full produced evidence claims in only 2 studies because the
  fixture sources are about lunch delivery and Full declines to cite irrelevant chunks; B0 cited those same lunch
  chunks for unrelated studies (e.g. skincare G3/G6), which is structurally valid but likely fabricated support.
  Only the human audit can score that.
- **Cost:** Full is ~50× the tokens and ~3× the wall-clock of B0.

## Still open
- Fabricated-claim rate: human audit of 10 claims per study per arm (08 §5). Not done; must not be estimated.
- A1 (single agent + tools) and Full − Critic arms.
- Repeat runs (one seed each here) and real retrieval instead of fixture sources.
- Reviewer sign-off (Pantha per roadmap).

## A1 and Full − Critic arms (built 15 Dec, FAKE only)

- **A1 single agent** ([a1.py](a1.py)): one model in one tool-calling loop over the same tools (select personas,
  up to 6 searches, answer the panel itself, compute stats, finish with claims). No Critic, no Guard step, max 10 turns.
- **Full − Critic**: the full workflow with the eval-only switch `Deps.ablation_no_critic`. The verifier checks
  nothing and never replans; every claim is marked `ABLATED`. The product's run worker never sets this switch.
  Unit tests: `services/core/tests/unit/agents/test_ablation_no_critic.py`.
- Run: `python evals/ev03/run_ev03.py --mode FAKE|LIVE --only G1,...,G8 --arms B0,A1,Full-Critic`.
- **FAKE smoke run (G1, G4)**: all four arms complete
  ([report](../reports/2026-12-15-419205d-ev03-B0-A1-Full-Critic-FAKE.json)). FAKE answers are templated, so these
  numbers only prove the arms run; they are **not results**. In FAKE mode citation validity is the same for Full and
  Full − Critic (0.75), because the fake publish gate stores every claim either way; only the human fabricated-claim
  audit can measure what the Critic removes.
- **Not run LIVE**: 16 runs (A1 and Full − Critic × G1–G8), estimated $10–15, on hold until there is budget.
