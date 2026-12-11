# Source conflicts

| Conflict | Resolution |
| --- | --- |
| The guideline specifies an Alarm stamp. The [Claim draft schema](../contracts/agent/claim_draft.schema.json) and [glossary](../GLOSSARY.md) define three Claim kinds. | Present Alarm as a UI stamp for limitations, contradictions and verification failures, linked to the corresponding provenance. Retain the three backend kinds. A persisted Alarm kind would require contract review. |
| The [fixture README](../contracts/README.md) prescribes “prototype (mock data)”. The [guideline](../design/GUIDELINE.md) prescribes “Prototype data”. | Use the guideline's “Prototype data” for in-product mock screens. |
| The [frontend proposal](../planning/04_SYSTEM_ARCHITECTURE.md) lists additions beyond the stack and approved extras in [AGENTS.override.md](../AGENTS.override.md). | Use the guideline stack and record any additional heavy dependency with its rationale before adoption. This phase adds documentation only. |
| [Contracts and Data](../planning/06_CONTRACTS_AND_DATA.md) describes bare UUIDv7 resource IDs. [ADR 0001](../docs/adr/0001-prefixed-resource-ids.md) requires type-prefixed IDs compatible with the checked-in schemas. | Follow ADR 0001 across API and persistence. The separate HTTP idempotency key follows the API proposal. |
