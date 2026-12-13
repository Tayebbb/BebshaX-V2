# Usability test

Five tasks a first-time visitor has to complete, with the number of clicks each
one needs. The counts are measured, not estimated: `apps/web/scripts/probe-usability.py`
drives a real browser through each task at 1440px and 390px and writes the raw
runs to `docs-analysis/usability-runs.json`.

The rule is three clicks. A task that needs more than three clicks is a defect
in the navigation, not a defect in the visitor.

## How to reproduce

```
$env:BEBSHAX_QA_BASE='http://127.0.0.1:5173'
python apps/web/scripts/probe-usability.py
```

The script exits non-zero if any task fails or any task needs more than three
clicks, so it works as a gate.

## Results

| # | Task | Desktop 1440px | Mobile 390px |
|---|---|---|---|
| 1 | Start the seeded sample decision | 1 click | 1 click |
| 2 | Find the decision brief | 2 clicks | 2 clicks |
| 3 | Understand what the Synthetic label means | 2 clicks | 2 clicks |
| 4 | Switch the interface to Bangla | 1 click | 1 click |
| 5 | Start a new decision | 1 click | 1 click |

No task exceeds three clicks at either width. No task failed.

## The tasks in detail

### 1. Start the seeded sample decision — 1 click

The landing page's primary action is "Try a sample decision". One click opens
the seeded sample's decision brief, and a signed-out visitor is asked to sign
in before continuing. Nothing about the sample is hidden behind a sign-up.

### 2. Find the decision brief — 2 clicks

Click "Try a sample decision" on the landing page, then "Decision brief" in
the run navigation. The brief is two clicks from the landing page at both
widths, which satisfies the requirement that the sample is reachable within
two clicks.

### 3. Understand what the Synthetic label means — 2 clicks

Click "Try a sample decision", then "Decision brief". The brief shows the
Synthetic label on each Claim Stamp, and the sources ledger states in plain
language that the panel results are simulated and that the regional proxy
data does not represent Bangladesh's population. A visitor sees the label
before they see the number it qualifies.

### 4. Switch the interface to Bangla — 1 click

The header's language toggle switches between English and Bangla in place. The
page does not reload, and the choice is remembered.

### 5. Start a new decision — 1 click

The "New decision" action is in the desktop rail, in the mobile bottom tab
bar, and on the Today screen. One click opens the four-step wizard with its
first question already on screen.

## Fixes made because of this test

The tasks were measured after the Stage 4 and Stage 5 fixes. Two of those
fixes came directly from what this test exposed:

- The sample decision was reachable only after a sign-in round trip. The
  landing page now links to the seeded sample directly, so task 1 and task 2
  each lost a step.
- The pinned next-step bar on the decision brief, the sources ledger and the
  simulated customer carried no action at all. It was a block of text pinned
  over the content, which meant the natural next step had to be found
  elsewhere in the page. Each surface now carries one action: "Open sources"
  on the brief, "Read decision brief" on the sources ledger and on the
  simulated customer.
- The decision search and filter row sat on the Today screen, where it
  duplicated the Decisions screen. Removing it from Today did not change any
  click count: the counts above were re-measured after the change and are the
  ones the script reports now.

## Known limits

- The test measures clicks, not comprehension. Task 3 confirms that the
  Synthetic label and its explanation are reachable and visible, not that a
  visitor understands what simulated data means.
- The tasks were run in English. A parallel Bangla run of the whole script was
  not part of this pass; the Bangla interface is covered by the bilingual
  screenshot matrix in `qa-shots-landing.py` and by the i18n key check, which
  confirms both language tables carry the same 744 keys.
