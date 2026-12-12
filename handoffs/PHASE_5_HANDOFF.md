# Phase 5 handoff: Core components
Status: COMPLETE
## What was built (files and folders, one line each)
- `apps/web/src/components/core/claims.tsx` — claim stamps, citation viewer, interval display, prototype-data label, and Run lifecycle badges.
- `apps/web/src/components/core/controls.tsx` — accessible tabs, action/filter menus, and Zod-validated fields.
- `apps/web/src/components/core/feedback.tsx` — dialog, empty/error/success/permission states, skeletons, and toast provider.
- `apps/web/src/components/core/toast-context.ts` — typed toast context and `useToast` hook.
- `apps/web/src/components/core/index.ts` — public barrel exports for the core components.
- `apps/web/src/pages/component-gallery.tsx` — development-only gallery using the seeded demo Run through API hooks.
- `apps/web/src/App.tsx` — development-only `/_gallery` route and app-wide toast provider.
- `apps/web/src/components/integration.tsx` — reuses the shared error state and Phase 4 prototype-data label.
- `apps/web/src/integration-messages.ts` — English and Bangla component/gallery messages.
- `apps/web/package.json`, `apps/web/package-lock.json` — Radix dialog and tabs primitives.
- `docs-analysis/ASSUMPTIONS.md`, `docs-analysis/CONFLICTS.md` — recorded the Claim-origin schema mismatch and safe resolution.
- `handoffs/screens/phase5/` — 16 gallery screenshots: 320/768/1200/1920 widths in light/dark and English/Bangla.
## Key decisions and why
- Claim Stamp accepts the persisted `ClaimDetail` schema. Evidence, Synthetic, and Assumption are claim types; Alarm remains a UI stamp derived from unsupported/contradicted support or an explicit caller-supplied reason.
- Stamp details open a focus-managed dialog with the claim and resolved provenance. Null citation targets are disclosed with their target ID; no missing citation content is invented.
- Assumption origin is optional presentation metadata. The current Claim schema has no supplied/inferred field, so the component shows the origin only when provided and otherwise says the record does not distinguish it.
- Synthetic claims and responses disclose generated-persona provenance. Interval displays prioritize the range, show the confidence interval level and center estimate, and surface reversed bounds as an error.
- Dialog, tabs, and dropdown interactions use Radix primitives; form feedback uses the existing Zod dependency. Components use semantic tokens and typed EN/BN message keys.
## Assumptions added (also logged in ASSUMPTIONS.md)
- A-020: A caller may provide supplied/inferred origin as UI metadata; it is not inferred or persisted as part of the Claim. Logged in `docs-analysis/ASSUMPTIONS.md` and `docs-analysis/CONFLICTS.md`.
## Deviations from GUIDELINE.md, docs or Figma (and why)
- `codex-instructions.md` was absent; the repository `AGENTS.md` handoff protocol was followed.
- No UI/design deviations. The Impeccable detector flags Inter as overused, but the committed guideline explicitly requires self-hosted Inter, so it remains.
## Changes to earlier work
- `integration.tsx` now delegates `RequestFailure` to the shared `ErrorState` and renders `PrototypeDataLabel` for mock mode, keeping the Phase 4 integration indicator and shared components consistent.
## How to run and verify (exact commands, routes, env vars)
- From the repository root, start the dev gallery with `$env:VITE_API_MODE='mock'; npm --prefix apps/web run dev -- --host 127.0.0.1`.
- Open `http://127.0.0.1:5173/_gallery?role=founder&state=light-en`. Use `state=light-bn`, `dark-en`, or `dark-bn` for the other screenshot variants. The gallery route is omitted from production builds.
- Run `npm --prefix apps/web run typecheck`, `npm --prefix apps/web run lint`, `npm --prefix apps/web test`, and `npm --prefix apps/web run build`.
## Known issues and open questions for the human
- The current persisted Claim schema cannot establish whether an Assumption was supplied or inferred. Callers need an authoritative metadata source before passing `assumptionOrigin`.
- `impeccable audit` is not supported by the installed Impeccable engine; the screenshot command was used for visual verification. Keyboard behavior uses the Radix primitives and native form controls; an interactive browser test was interrupted by active user input and was not retried.
## What the next phase must know (APIs, names, conventions, gotchas)
- Import shared components from `apps/web/src/components/core` (relative path `../components/core` from a page). UI consumes API-facing props and does not import mocks or call `fetch`.
- `ClaimStamp` receives `ClaimDetail`, not a Claim list item. Pass `assumptionOrigin={{ kind: 'SUPPLIED' | 'INFERRED', detail }}` only when backed by authoritative context. Alarm reasons are presentation-only; the API still has only EVIDENCE/SYNTHETIC/ASSUMPTION claim types.
- `CitationViewer` accepts a `ResolvedCitation`. Its target may be `null`; preserve that unavailable state. `IntervalDisplay` accepts the contract `Interval`.
- `PrototypeDataLabel` reads Phase 4 `useSession()` and is visible only in mock mode. `ToastProvider` is already mounted by `App`; call `useToast().toast({ tone, title, message?, duration? })` within its tree.
- All visible component copy is in `integration-messages.ts`; add both languages before introducing new message keys.

### Component API quick reference

Import from `../components/core` in a page:

| Component | Props | Usage |
|---|---|---|
| `ClaimStamp` | `claim: ClaimDetail`, `assumptionOrigin?`, `alarmReason?`, `className?` | `<ClaimStamp claim={detail} assumptionOrigin={origin} />` |
| `CitationViewer` | `citation: ResolvedCitation`, `label?` | `<CitationViewer citation={citation} />` |
| `IntervalDisplay` | `interval: Interval`, `label?`, `className?` | `<IntervalDisplay interval={stat.value} label={t('core.citation.panelStat')} />` |
| `PrototypeDataLabel` | `className?` | `<PrototypeDataLabel />` |
| `RunLifecycleBadge` | `status: RunStatus \| 'OTHER'`, `className?` | `<RunLifecycleBadge status={run.status} />` |
| `Dialog` | `trigger: ReactElement`, `title`, `description?`, `children` | `<Dialog trigger={<Button>{t('core.gallery.dialogOpen')}</Button>} title={t('core.gallery.dialogTitle')}>{content}</Dialog>` |
| `Tabs` | `label`, `tabs: TabItem[]`, `defaultValue?`, `value?`, `onValueChange?` | `<Tabs label={label} tabs={[{ value: 'a', label, content }]} />` |
| `ActionMenu` | `label`, `items: ActionMenuItem[]`, `onAction(value)` | `<ActionMenu label={label} items={items} onAction={handleAction} />` |
| `FilterMenu` | `label`, `options: FilterOption[]`, `selectedValues`, `onSelectionChange(values)` | `<FilterMenu label={label} options={options} selectedValues={selected} onSelectionChange={setSelected} />` |
| `ValidatedField` | `label`, `value`, `onChange`, `schema: ZodType<string>`, `id?`, `description?`, `disabled?`, `required?`, `multiline?`, `rows?`, `validateOnMount?`, `formatIssue?`, `onValidationChange?` | `<ValidatedField label={label} value={value} onChange={setValue} schema={z.string().min(1)} />` |
| `EmptyState` | `title`, `description`, `action?`, `icon?`, `className?` | `<EmptyState title={title} description={description} action={action} />` |
| `ErrorState` | `error: unknown`, `retry?`, `retryLabel?: 'action.retry' \| 'action.reconnect'` | `<ErrorState error={error} retry={retry} />` |
| `SuccessState` | `message`, `className?` | `<SuccessState message={t('core.gallery.success')} />` |
| `PermissionState` | `title`, `description`, `action?`, `className?` | `<PermissionState title={title} description={description} />` |
| `Skeleton` | `className?` | `<Skeleton className="h-4 w-32" />` |
| `TextSkeleton` | `lines?`, `className?` | `<TextSkeleton lines={3} />` |
| `StudyListSkeleton` | none | `<StudyListSkeleton />` |
| `RunTimelineSkeleton` | none | `<RunTimelineSkeleton />` |
| `ToastProvider` | `children` | `<ToastProvider>{app}</ToastProvider>`; already mounted by `App`. |
| `useToast` | no arguments; returns `{ toast(input) }` | `const { toast } = useToast(); toast({ tone: 'success', title })` |

## Verification results (build/lint/typecheck/tests, screenshots path)
- `npm --prefix apps/web run build` — passed; Vite reports a >500 kB main-chunk advisory.
- `npm --prefix apps/web run lint` — passed.
- `npm --prefix apps/web run typecheck` — passed.
- `npm --prefix apps/web test` — passed, 20 tests across 3 files.
- Captured all 16 combinations of four widths and four language/theme states; visually reviewed representative mobile, tablet, desktop, and wide-screen captures across light/dark and English/Bangla. Screenshots are in `handoffs/screens/phase5/{light-en,light-bn,dark-en,dark-bn}/`.
- Contrast calculations for ink, secondary ink and all semantic claim colors on background, surface, surface-2 and 12% tint pairs have minima of 4.85:1 (light) and 6.17:1 (dark).
