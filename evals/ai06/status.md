# AI-06 status

- Implementation: **COMPLETE within the Persona Respondent and standalone evaluator scope**
- Standalone automated acceptance: **LIVE PASS and FAKE PASS**
- Production integration: **OPEN**, pending ML-02 selection, production proxy pack, persona provenance, regional proxy labels, and selector-to-panel wiring
- Human validation: **PENDING**, via the EV-02 persona fidelity audit
- Roadmap review: **PENDING**, Pantha
- Formal acceptance: **OPEN**

The [LIVE report](../reports/2026-12-12-fc88ddc-ai06-live.md) and [FAKE report](../reports/2026-12-12-fc88ddc-ai06-fake.md) tested commit `fc88ddcb54f2cebcaa43a56b576c5c18c7bfecab`. The LIVE run used the configured OpenAI fast-tier route, `openai/gpt-4o-mini`, with `persona_respondent@2`. No model substitution or prompt change was needed.

Schema validation and panel answer rules previously had independent repair paths. The regression reproduced three attempts for one response. The panel now passes its existing answer and fidelity checks into the gateway, which allows one repair for either failure. The test verifies two attempts and an invalid stored response when the repair still fails.

All 262 application unit tests passed, including AI-04 and AI-05 tests and offline fault tests for E3, budget exhaustion, cancellation, and crash recovery. The new refusal and timeout tests verify that the provider failure is recorded and the missing logical response is never padded. These faults terminate the existing application flow after its configured handling. Seven LangGraph coroutine warnings appeared during injected faults and recovery tests.

The standalone panel was valid structurally and showed limited diversity on closed questions. The two Likert questions were uniform, and all paired personas switched their payment choice to match the scenario. Open responses had no exact or near-duplicate pairs within either scenario by the report's lexical measure. These are diagnostic observations about model output. Production pack fidelity and independent human review are still pending.

**Open diagnostics for AI-09 and EV-03.** Both scenarios produced identical Likert distributions for Q1 and Q3 (24/24 at 4 and 24/24 at 5, respectively). All 24 paired personas switched Q2 to the payment option named in their scenario. Check whether these patterns persist under paraphrase, option reordering and alternate-model perturbations in AI-09, and compare with the B0 control in EV-03. These measurements describe only the synthetic panel.

AI-07 standalone work can use the existing [seeded fabrication runner](../ai07/run_ai07.py) with the configured reasoning route. Its LIVE recall gate is at least 90% across 20 seeded fabrications, alongside the deterministic checks. Production citation resolution, ML-04 statistics, and EV-02 human agreement remain separate dependencies.
