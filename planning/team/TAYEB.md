# Tayeb — Frontend, UX, Visualization, Video & Business Validation

**You own:** `apps/web/**` (including `src/i18n/`), the accessibility gates, demo polish, the submission video and `docs/business/`.
**Tasks (09 §1):** SUB-02, BIZ-01, FE-01…FE-08, FE-10, FE-11, FE-12, DM-02. That is about 91 h. FE-09 (persona interview chat) is an unscheduled stretch task.

**Fixed dates:** **14 Dec 23:59 BD** video (≤ 181 s on YouTube) for the submission; 22 Dec freeze; 26 Dec Congress Day.

## What you build

The product surface judges will see (04 §3), in this order:
1. Shell and mocks.
2. Auth.
3. Studies.
4. **Live run view** (F3).
5. Plan approval.
6. **Brief view** (F1).
7. States and accessibility.
8. **Bangla i18n** (FE-12, ADR-013): en/bn catalog, Bangla font, switcher.
9. P1: list-only evidence explorer, robustness view (F2).

Alongside, and first in time:
- **SUB-02 video by 14 Dec** (08 §7). Show only what runs. Caption designs as "design — in development" and mock-data screens as "prototype (mock data)". Sazid signs off before upload.
- **BIZ-01:** 5–8 real conversations with Bangladeshi founders/SME owners (consented, anonymised notes, no invented quotes), pricing hypothesis, 03 §9 content and pitch slides. Pantha reviews.

## Inputs (contracts, read-only for you)

- `contracts/openapi.yaml` (Pantha, C-01). Generate the types with openapi-typescript; **never hand-write API types**.
- `contracts/events.schema.json`, `contracts/agent/*.schema.json`, `contracts/fixtures/*.jsonl` (Samprity, C-02). The golden event streams drive your MSW mocks and component tests.
- Error envelope, pagination, run states and event types: 06 §3–§5.

You are a **required reviewer** on every contract PR (ADR-012). Push back if a contract doesn't support the UI.

## Rules you must enforce in the UI

| Rule | What the UI must do |
|---|---|
| BR-1 | Every synthetic element (persona, response, statistic, interview turn) shows a "Simulation — not real customers" badge |
| BR-12 | A REPLAY badge is persistent on every screen of a replay run |
| BR-11 | A `degraded` badge appears when the provider fell back (including LOCAL/Ollama on the venue laptop) |
| BR-15 | A proxy banner ("Bengali-speaking India — proxy for Bangladesh") appears whenever `persona_pack=bn_in_proxy` |
| ADR-013 | Every safety label comes from the i18n catalog in both en and bn, never from model text |
| BR-4 | Synthetic statistics show N, interval, seed and robustness verdict. Never write "% of market". |
| SSE | Resume from `Last-Event-ID`; ignore unknown event types; render unknown enum values as neutral (06 §7) |
| Model reasoning | Never render private model reasoning. Events are already summaries. |
| Model text | Render model text as sanitized Markdown only (07 §6 XSS) |

## Outputs and acceptance

Acceptance criteria are per task in 09 §1. The key gates are:
- **14 Dec:** the video is uploaded and every shown feature runs or is captioned (BR-16).
- The app runs entirely on mocks by ~14 Dec.
- **~16 Dec (IC-2):** the FAKE run renders against staging.
- **~18 Dec (M2):** the Bangla study renders end to end with the proxy banner.
- axe reports 0 serious or critical issues, and the layout works at 360 px in en and bn (NFR-6/7).

## Do not touch

- `services/**`, `contracts/**` (propose changes via PR to the owner), `infra/**`, `e2e/**`.
- Sazid owns the E2E harness. You supply UI scenarios and stable `data-testid`s.

## Integration partners

| Partner | Topic |
|---|---|
| Pantha | REST API, errors, auth (FE-02/03); reviewer of BIZ-01 |
| Samprity | Events, plan schema, brief and claim structures (FE-04/05/06/10) |
| Sazid | Staging URL, Firebase config, Playwright selectors, demo script (DM-01), video sign-off and dossier (SUB-01) |

## First three tasks

1. FE-01: build against the C-01/C-02 drafts. Start with the fixtures as soon as C-02 lands.
2. SUB-02: video by 14 Dec, using FE-01 mock screens (captioned) and the architecture.
3. FE-04 run view, then FE-06 brief view and FE-12 i18n.
