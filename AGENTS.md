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

## Work distribution and progress

Before starting any task, read [planning/11_24H_EXECUTION_AND_WORK_DISTRIBUTION.md](planning/11_24H_EXECUTION_AND_WORK_DISTRIBUTION.md): it says who owns each task, what is done, what is left and the rules for updating it. After each milestone, update its task row (section B) and add a dated entry with the commit SHA and evidence to its progress log (section G).
