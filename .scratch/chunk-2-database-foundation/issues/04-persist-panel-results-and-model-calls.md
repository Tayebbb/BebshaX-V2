# 04: Persist Panel results and Model Calls

**Status:** resolved

**Blocked by:** [03: Persist a Run and pin its inputs](03-persist-run-and-pin-inputs.md)

**What to build:** Persist a Run’s Panel Members, Panel Responses, Panel Stats, and Model Calls so downstream services can read the simulated results and trace them to the correct Run and Study. See the [BE-01 spec](../spec.md).

- [x] Extend `0001_baseline` and its models with Panel Members, Panel Responses, Panel Stats, and Model Calls. Persist the Panel Member’s card and selection metadata against the Run’s pinned Persona Pack version.
- [x] Store one Panel Response and `rsp_` ID per Run, Panel Member, Scenario, and Variant. Verify that an invalid response can persist with an empty answers array. Leave the OpenAPI representation of that case to the endpoint and contract owners.
- [x] Store the sample size on Panel Stats and allow a null Scenario for cross-scenario statistics. Verify that a same-Workspace Scenario from another Study and a Panel Member or Model Call from another Run are rejected.
- [x] Verify that a Model Call can be recorded before a Run Step completes and that removing an optional Model Call record preserves its Panel Response.
