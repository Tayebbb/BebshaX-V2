# BebshaX V2

A decision-stress-testing platform for founders and product teams that combines uploaded evidence with synthetic persona panels to produce citation-verified decision briefs.

## Language

**Workspace**:
An isolated boundary that owns a set of **Studies**, either personal and writable or a shared read-only demo space.
_Avoid_: Account, tenant, project, org

**Study**:
A founder decision question paired with market context, language, **Persona Pack** choice, one to three **Scenarios**, and supporting **Sources**.
_Avoid_: Project, survey, research, experiment

**Study Snapshot**:
The fixed record of a **Study**’s decision inputs, **Scenarios**, and ready **Sources** when a **Run** began. A pinned **Source** is available to the **Run** only while the **Source** still exists.

**Scenario**:
A concrete option or variant within a **Study** against which a **Panel Member** evaluates the decision question.
_Avoid_: Variant, arm, treatment, option

**Source**:
An external URL, uploaded document, or search artifact attached to a **Study** as primary evidence. A **Source** is ready when its **Source Chunks** are searchable.
_Avoid_: Document, attachment, file, reference

**Source Chunk**:
An indexed text span extracted from a **Source** with exact character offsets used for **Citation** verification.
_Avoid_: Snippet, passage, fragment, segment

**Run**:
A single execution of a **Study** in `LIVE`, `LOCAL`, or `FAKE` mode, or a **Replay** of a prior execution.
_Avoid_: Job, execution, workflow, session

**Active Run**:
A **Run** in `PLANNING`, `AWAITING_APPROVAL`, `QUEUED`, `RUNNING`, or `VERIFYING`. A **Workspace** can have at most one **Active Run**.

**Replay**:
A new **Run** in `REPLAY` mode that plays back the complete recording of a prior `LIVE`, `LOCAL`, or `FAKE` **Run** that reached a terminal outcome. Its recording can include a failure or cancellation.

**Research Plan**:
The editable set of hypotheses, **Panel** size and facet criteria, questions, evidence queries, and sensitivity checks proposed for a **Run** before user approval.
_Avoid_: Outline, protocol, blueprint

**Persona Pack**:
An attributed, versioned collection of demographic persona records selected for a **Study**. A **Run** uses a pinned version to draw its **Panel Members**.
_Avoid_: Dataset, cohort, audience

**Panel Member**:
A specific persona record selected from a **Persona Pack** for one **Run**, carrying field-level **Provenance** labels.
_Avoid_: Respondent, participant, agent, user

**Provenance**:
The origin classification of a persona attribute or claim: `OBSERVED` from source data, `INFERRED` by analysis, or `SYNTHETIC` from simulation.
_Avoid_: Source type, origin, pedigree

**Panel Response**:
A single **Panel Member**'s structured answers to a **Research Plan**'s questions under one **Scenario** and one robustness **Variant**.
_Avoid_: Survey answer, submission, reply

**Variant**:
A controlled perturbation of a panel prompt (`BASE`, `PARAPHRASE`, `REORDER`, or `ALT_MODEL`) used to test whether findings hold under rephrasing or reordering.
_Avoid_: Scenario, version, mutation

**Claim**:
An atomic assertion (`EVIDENCE`, `SYNTHETIC`, or `ASSUMPTION`) produced during a **Run**, assigned a support status and optional robustness verdict.
_Avoid_: Finding, insight, bullet, statement

**Citation**:
A link from a **Claim** to a **Source Chunk**, panel statistic, or **Panel Response**. A **Citation** can become unresolved if its target is removed after publication.
_Avoid_: Footnote, link, proof

**Brief**:
The immutable, citation-verified report published at the end of a successful **Run**, accompanied by a validation plan and simulation disclosures.
_Avoid_: Report, summary, memo, output

**Publish Gate**:
The deterministic check that withholds or downgrades unsupported **Claims** before a **Brief** can be published.
_Avoid_: Verifier, guardrail, filter

**Interview**:
A follow-up simulated conversation with a single **Panel Member** from a published **Run**, producing `SYNTHETIC` **Interview Turns**.
_Avoid_: Chat, follow-up, Q&A
