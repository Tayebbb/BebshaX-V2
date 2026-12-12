# AI-07 status

- Implementation: **COMPLETE within the Critic and standalone evaluation scope**
- Standalone automated acceptance: **LIVE PASS and FAKE deterministic PASS**
- Production integration: **OPEN**, pending BE-06 retrieval, BE-07 citation resolution and PublishGate, and ML-04 statistics
- Human validation: **PENDING**, including EV-02 human agreement with κ ≥ 0.6
- Roadmap review: **PENDING**, Pantha
- Formal acceptance: **OPEN**

## Gate and investigation

The original G4 fixture has 20 fabricated and 15 legitimate claims. A detected fabrication ends UNSUPPORTED or CONTRADICTED. PARTIAL does not count as detected. The mandatory LIVE threshold is 18 of 20, and the original deterministic-layer checks must pass. The fixture was preserved.

The first uninstrumented run reached 20/20. The instrumented baseline on `critic@2` reached 17/20 at `fd10eed31db94b561f83ce878c692af66697f161`. It missed F08 (swapped places, PARTIAL), F12 (invented cause, PARTIAL), and F14 (wrong passage, SUPPORTED), with zero false positives. The focused regression passed with `critic@3`, but its 35-item repeat still scored 17/20. F08 was caught, F12 and F14 were still missed, and F17 was newly missed when the reason restated the source's finding while claiming that it agreed with the reversed statement.

Those failures followed successful fixture citation resolution and occurred in entailment. They show partial credit for a fabricated detail, evidence used across claims, and a missed comparison reversal. Neither a schema failure nor a retrieval failure explains the recorded final verdicts. The verifier now groups each claim with its own escaped cited passages in the request, and the prompt asks for a direct comparison of decisive details. A regression checks the request's grouping and isolation. The targeted LIVE regression exercises all four missed items and four legitimate controls, independently of the full gate. The shared contracts, deterministic verifier, and one-repair limit are preserved.

## Boundaries

The supplemental controls cover explicit incorrect attribution, a correctly attributed control, a simulated finding presented as external evidence, a correctly typed panel claim, and opposing cited evidence. The seeded recall denominator excludes these items. The resolver provides passage text via fixtures. The current tool contract does not provide source identity metadata, so success on the paired attribution controls is narrower than production source-identity verification.

The AI-06 uniform Likert answers and scenario-driven payment choices remain [open diagnostics for AI-09 and EV-03](../ai06/status.md). No AI-06 implementation change was made.

## Final verification

The [full LIVE report](../reports/2026-12-12-689c48c-ai07-LIVE.md) tested `689c48cce255bb1e85b09c718fde9c0239167736` with the configured OpenAI reasoning route, provider snapshot `gpt-4o-2024-08-06`, and `critic@4`. It caught 20/20 fabrications and retained all 15 legitimate claims. All 12 deterministic cases matched their expected layer. The separately scored attribution pair was 2/2 and all five supplemental verdicts matched their expected disposition.

All 263 application unit tests passed, including fail-closed handling of unusable verifier output. Seven LangGraph warnings appeared during existing injected fault and recovery tests. The LIVE supplemental run also emitted a LiteLLM logging worker warning when switching event loops. Both runs completed with valid final verifier output.

AI-08 readiness started with the [existing FAKE brief suite](../reports/2026-12-12-689c48c-ai08-FAKE.md), which published all 11 fixture study variants through the stand-in. The next stage is standalone LIVE brief validation. Production publication remains dependent on Pantha’s BE-07 gate.
