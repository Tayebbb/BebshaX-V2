## Codebase design

- **File size.** Aim for 300 lines or fewer per hand-written source file. When a new or substantially expanded file exceeds 300 lines, look for distinct responsibilities that can live in separate files. Keep cohesive code together when splitting would make it harder to follow.
- **Feature folders.** Place new backend and frontend code in the folder for the feature that owns it. Keep feature-specific helpers alongside their feature. Put shared infrastructure in shared folders and follow framework conventions for entry points. Move existing files as part of related work when the move makes the feature easier to find and change.

## Agent skills

### Issue tracker

Issues and specs are tracked as local markdown files under `.scratch/`. See `docs/agents/issue-tracker.md`.

### Triage labels

Default triage label vocabulary (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context layout (`GLOSSARY.md` and `docs/adr/` at the repo root). See `docs/agents/domain.md`.

### Rendered-content rule

Every signature component must have a rendered-content assertion, not only an axe check.
A component that paints an empty box still passes axe, focus and overflow checks, so
axe alone cannot prove the component rendered.

Covered today: Decision graph (app and landing), Claim Stamps, Persona response
tracker, Journey tracker, Next-step bar, Wizard shell.

- Assert visible markers with a `:visible` locator. A plain count is not enough:
  React Flow hides nodes it could not measure with `visibility:hidden`, and those
  nodes still exist in the DOM.
- Each component lists several selectors. Every one must reach the expected count, so
  a component that paints only part of itself cannot pass on the strength of its
  other markers.
- Assert the count that must be visible at each width. If a component is
  intentionally hidden below a breakpoint, record that width as a skip rather
  than lowering the expected count.
- Run `python apps/web/scripts/qa-graph.py` for the Decision graph at 768, 1200
  and 1440px, and `python apps/web/scripts/qa-browser.py` for the full audit.
- Look at the screenshots the checks write. A passing count does not prove the
  component looks right. The landing Decision graph once passed a 5/5 node count
  while rendering with transparent node backgrounds, because the React Flow theme
  variables were scoped to the app shell and the landing page sits outside it.

### React Flow graphs

Every node must declare its own `width` and `height`. React Flow only paints a node
it can measure, and it treats a node as measurable only when
`measured.width ?? width ?? initialWidth` (and the matching height) is set. Without
those numbers every node renders with `visibility:hidden` and the graph is an empty
box that still passes an axe audit.

Give the graph container a theme scope that includes the page it appears on. The
`--xy-*` React Flow variables are set for `:is(.study-root, .run-root) .study-graph`
and `.decision-graph`; a new graph outside those roots renders unstyled.

### Editing files in this repo

Files are stored with LF line endings. A file saved with CRLF endings makes every
editor write fail with "The edit base changed before commit", because the editor
reads the file normalised to LF and compares it against the CRLF bytes on disk.
Normalise the file to LF before editing it.

