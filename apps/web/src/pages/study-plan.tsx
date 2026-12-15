import { ReactFlow, ReactFlowProvider, Position, MarkerType, type Edge, type Node } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { ChevronDown } from 'lucide-react'
import { useMemo, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { ResearchPlanSchema, resourceId, type ResearchPlan, type Run, type Study } from '../api/contract'
import { apiError } from '../api/errors'
import { useRunProgress } from '../api/progress'
import { useRunActions } from '../api/run-actions'
import { Dialog, JourneyTracker, NextStepBar, RunLifecycleBadge, TextSkeleton, useToast } from '../components/core'
import { RequestFailure } from '../components/integration'
import { Button, Chip } from '../components/ui'
import { useI18n } from '../hooks'
import type { MessageKey } from '../i18n'
import { useSession } from '../session/context'
import { useOnline } from '../session/network'
import { PageSkeleton } from './route-skeleton'
import { StudyHeader, StudyPermission, StudyPrimaryButton, studyCard, studyGrid, studyInput, studyLink } from './study-layout'

const studyId = resourceId('std')
const runId = resourceId('run')
const notFound = () => apiError('NOT_FOUND', 'Study plan unavailable.')

export function StudyPlanPage() {
  const params = useParams()
  const study = studyId.safeParse(params.id)
  const run = runId.safeParse(params.runId)
  if (!study.success || !run.success) return <RequestFailure error={notFound()} />
  return <StudyPlan key={run.data} id={study.data} runId={run.data} />
}

function StudyPlan({ id, runId }: { id: Study['id']; runId: Run['id'] }) {
  const { t } = useI18n()
  const session = useSession()
  const actions = useRunActions()
  const { snapshot, view, streamError, retry } = useRunProgress(runId)
  if (snapshot.error) return <RequestFailure error={snapshot.error} retry={retry} />
  if (!snapshot.data || !view) return <PageSkeleton layout="plan" />
  const record = snapshot.data
  if (record.study_id !== id) return <RequestFailure error={notFound()} />
  const writable = session.canWrite(record.workspace_id)
  const { run } = view
  return <article className="space-y-6">
    <StudyHeader title={t('run.review')} description={t('study.planHelp')}
      action={<Link className={studyLink} to="/studies">{t('study.back')}</Link>} />
    <JourneyTracker current="approve" />
    <div className="flex flex-wrap items-center gap-2" role="status">
      <RunLifecycleBadge status={run.status} />
      <Chip>{t(`mode.${record.mode}`)}</Chip>
      {run.degraded && <Chip tone="alarm">{t('run.degraded')}</Chip>}
      <span className="break-all font-mono text-12 text-ink-2">{record.id}</span>
    </div>
    {!writable && <StudyPermission />}
    {streamError && <RequestFailure error={streamError} retry={retry} retryLabel="action.reconnect" />}
    {record.plan ? <PlanReview key={record.plan_version} record={record} status={run.status} plan={record.plan}
      writable={writable} actions={actions} refresh={async () => (await snapshot.refetch()).isSuccess} /> : <section className={`${studyCard} space-y-3`}>
      <p role="status">{t(run.status === 'PLANNING' ? 'study.planWaiting' : 'study.planUnavailable')}</p>
      {run.status === 'PLANNING' && <TextSkeleton lines={3} />}
      <Link className={studyLink} to={`/runs/${record.id}`}>{t('studies.openRun')}</Link>
    </section>}
    <NextStepBar kind="approve" action={<Link className={studyLink} to={`/runs/${record.id}`}>{t('studies.openRun')}</Link>} />
  </article>
}

function PlanReview({ record, plan, status, writable, refresh, actions }: {
  record: Run; plan: ResearchPlan; status: Run['status']; writable: boolean; refresh: () => Promise<boolean>
  actions: ReturnType<typeof useRunActions>
}) {
  const { t, language } = useI18n()
  const { toast } = useToast()
  const { mode } = useSession()
  const online = useOnline()
  const navigate = useNavigate()
  const [draft, setDraft] = useState(plan)
  const number = new Intl.NumberFormat(language)
  const edit = writable && record.status === 'AWAITING_APPROVAL' && status === 'AWAITING_APPROVAL' && !record.cancel_requested && record.mode !== 'REPLAY'
  const shown = edit ? draft : plan
  const changed = edit && JSON.stringify(draft) !== JSON.stringify(plan)
  const overBudget = plan.estimate.calls > record.budget.max_calls || plan.estimate.tokens > record.budget.max_tokens
  const validated = ResearchPlanSchema.safeParse({
    ...draft,
    hypotheses: draft.hypotheses.map(item => ({ ...item, text: item.text.trim() })),
    questions: draft.questions.map(item => ({ ...item, text: item.text.trim(), paraphrase: item.paraphrase.trim() })),
    evidence_queries: draft.evidence_queries.map(text => text.trim()),
    probes: draft.probes.map(item => ({ ...item, text: item.text.trim() })),
  })
  const approvalConflict = actions.error?.code === 'VERSION_CONFLICT'
  const locked = actions.pending || (!online && mode === 'live') || approvalConflict
  const runPath = `/runs/${record.id}`
  const facets = shown.panel_spec.facets
  const refreshApproval = async () => {
    if (await refresh()) actions.clearError()
  }

  function textField(id: string, text: string, label: string, update: (value: string) => void, min: number, max: number) {
    if (!edit) return <p className="whitespace-pre-wrap break-words text-14">{text}</p>
    return <textarea id={id} aria-label={label} rows={2} value={text} maxLength={max}
      aria-invalid={text.trim().length < min || undefined}
      onChange={event => update(event.target.value)} className={studyInput} />
  }

  return <div className={studyGrid}>
    <div className="min-w-0 space-y-4">
      <Section title={t('study.planHypotheses')} count={number.format(shown.hypotheses.length)} defaultOpen>
        <ol className="space-y-3">
          {shown.hypotheses.map((item, index) => <li className="space-y-1" key={item.id}>
            <span className="font-mono text-12 text-ink-2">{item.id}</span>
            {textField(item.id, item.text, `${t('study.planHypotheses')} ${item.id}`,
              text => setDraft(current => ({ ...current, hypotheses: replace(current.hypotheses, index, { ...item, text }) })), 5, 300)}
          </li>)}
        </ol>
      </Section>
      <Section title={t('study.planPanel')}>
        <dl className="grid grid-cols-2 gap-3 text-14">
          <div><dt className="text-ink-2">{t('study.planSize')}</dt><dd className="font-mono">{number.format(shown.panel_spec.size)}</dd></div>
          <div><dt className="text-ink-2">{t('study.planMinimum')}</dt><dd className="font-mono">{number.format(shown.panel_spec.min_personas)}</dd></div>
          {facets.region && <div><dt className="text-ink-2">{t('study.region')}</dt><dd className="break-words">{facets.region}</dd></div>}
          {facets.age_min != null && <div><dt className="text-ink-2">{t('study.ageMin')}</dt><dd className="font-mono">{number.format(facets.age_min)}</dd></div>}
          {facets.age_max != null && <div><dt className="text-ink-2">{t('study.ageMax')}</dt><dd className="font-mono">{number.format(facets.age_max)}</dd></div>}
          {!!facets.occupation_keywords?.length && <div className="col-span-2"><dt className="text-ink-2">{t('study.occupations')}</dt>
            <dd className="break-words">{new Intl.ListFormat(language).format(facets.occupation_keywords)}</dd></div>}
        </dl>
        {shown.panel_spec.query_text && <p className="break-words text-14 text-ink-2">{shown.panel_spec.query_text}</p>}
      </Section>
      <Section title={t('study.planQuestions')} count={number.format(shown.questions.length)}>
        <ol className="divide-y divide-border">
          {shown.questions.map((item, index) => <li className="space-y-2 py-3 first:pt-0 last:pb-0" key={item.id}>
            <div className="flex flex-wrap items-center gap-2"><span className="font-mono text-12 text-ink-2">{item.id}{item.hypothesis_id && ` · ${item.hypothesis_id}`}</span>
              <Chip>{t(`study.plan.${item.kind}`)}</Chip></div>
            {textField(item.id, item.text, `${t('study.planQuestions')} ${item.id}`, text =>
              setDraft(current => ({ ...current, questions: replace(current.questions, index, { ...item, text }) })), 5, 400)}
            {item.options && <ul className="list-inside list-disc text-14">{item.options.map(option => <li key={option}>{option}</li>)}</ul>}
            <p className="text-12 text-ink-2">{t('study.planParaphrase')}</p>
            {textField(`${item.id}-alternate`, item.paraphrase, `${t('study.planParaphrase')} ${item.id}`, paraphrase =>
              setDraft(current => ({ ...current, questions: replace(current.questions, index, { ...item, paraphrase }) })), 5, 400)}
          </li>)}
        </ol>
      </Section>
      <Section title={t('study.planQueries')} count={number.format(shown.evidence_queries.length)}>
        <ListOrEmpty items={shown.evidence_queries} render={(item, index) =>
          textField(`query-${index}`, item, `${t('study.planQueries')} ${number.format(index + 1)}`, text =>
            setDraft(current => ({ ...current, evidence_queries: replace(current.evidence_queries, index, text) })), 3, 300)} />
      </Section>
      <Section title={t('study.planProbes')} count={number.format(shown.probes.length)}>
        <ListOrEmpty items={shown.probes} render={(item, index) => <>
          <span className="font-mono text-12 text-ink-2">{item.id}{item.hypothesis_id && ` · ${item.hypothesis_id}`}</span>
          {textField(item.id, item.text, `${t('study.planProbes')} ${item.id}`, text =>
            setDraft(current => ({ ...current, probes: replace(current.probes, index, { ...item, text }) })), 5, 300)}
        </>} />
      </Section>
      <Section title={t('study.planSensitivity')}>
        <ListOrEmpty items={shown.sensitivity.enabled ? shown.sensitivity.variants : []}
          render={variant => t(`study.plan.${variant}`)} />
      </Section>
      {actions.error && <RequestFailure error={actions.error} retry={approvalConflict ? () => void refreshApproval() : undefined} />}
      {edit && !validated.success && <p role="status" className="text-14 text-alarm">{t('study.planInvalid')}</p>}
      {edit ? <div className="study-action-bar sticky bottom-0 z-10 flex flex-wrap gap-2 rounded-[14px] border border-border bg-surface p-3">
        <Dialog title={t('run.approve')} description={t('study.planApproveHelp')}
          trigger={<StudyPrimaryButton disabled={locked || !validated.success || overBudget}>{t('run.approve')}</StudyPrimaryButton>}>
          <div className="space-y-3">
            <Budget record={record} plan={plan} />
            {actions.error && <RequestFailure error={actions.error} retry={approvalConflict ? () => void refreshApproval() : undefined} />}
            <StudyPrimaryButton disabled={locked || !validated.success || overBudget} onClick={async () => {
              if (validated.success && await actions.approve(record, validated.data)) {
                toast({ tone: 'success', title: t('study.planApproved') })
                void navigate(runPath)
              }
            }}>{t('run.approve')}</StudyPrimaryButton>
          </div>
        </Dialog>
        <Dialog title={t('study.planReject')} description={t('study.planRejectHelp')}
          trigger={<Button variant="secondary" disabled={actions.pending || (!online && mode === 'live')}>{t('study.planReject')}</Button>}>
          {actions.error && <RequestFailure error={actions.error} />}
          <Button variant="secondary" disabled={actions.pending || (!online && mode === 'live')} onClick={async () => {
            if (await actions.cancel(record)) toast({ tone: 'success', title: t('run.cancelling') })
          }}>{t('study.planReject')}</Button>
        </Dialog>
        {changed && <Button variant="ghost" disabled={actions.pending} onClick={() => setDraft(plan)}>{t('study.planReset')}</Button>}
      </div> : <div className="flex flex-wrap items-center gap-3">
        <Link className={studyLink} to={runPath}>{t('studies.openRun')}</Link>
        {writable && <Link className={studyLink} to={`/studies/${record.study_id}/edit`}>{t('study.edit')}</Link>}
        {record.cancel_requested && status !== 'CANCELLED' && <span role="status" className="text-14 text-ink-2">{t('run.cancelling')}</span>}
        {status !== 'AWAITING_APPROVAL' && <p className="text-14 text-ink-2">{t('study.planClosed')}</p>}
      </div>}
    </div>
    <aside className="min-w-0 space-y-4 min-[1050px]:sticky min-[1050px]:top-24">
      <section className={`${studyCard} space-y-4`}>
        <h2 className="text-22 font-semibold">{t('study.planEstimate')}</h2>
        <p className="text-12 text-ink-2">{t('study.planVersion')} <span className="font-mono text-ink">{number.format(record.plan_version)}</span></p>
        <Budget record={record} plan={plan} />
        <p className="text-12 text-ink-2">{t(changed ? 'study.planDraftChanged' : 'study.planBudgetHelp')}</p>
        {overBudget && <p role="alert" className="text-14 font-semibold text-alarm">{t('study.planOverBudget')}</p>}
      </section>
      <PlanGraph />
    </aside>
  </div>
}

function replace<T>(items: T[], index: number, value: T) {
  return items.map((item, position) => position === index ? value : item)
}

function Section({ title, count, defaultOpen, children }: {
  title: string; count?: string; defaultOpen?: boolean; children: ReactNode
}) {
  return <details open={defaultOpen} className="study-card group rounded-[14px] border border-border bg-surface">
    <summary className="flex min-h-12 list-none cursor-pointer items-center justify-between gap-3 px-4 py-3 text-18 font-semibold sm:px-5">
      <span>{title}</span><span className="flex items-center gap-3 text-ink-2">
        {count != null && <span className="font-mono text-12">{count}</span>}
        <ChevronDown size={18} aria-hidden="true" className="group-open:rotate-180" />
      </span>
    </summary>
    <div className="space-y-3 border-t border-border p-4 sm:p-5">{children}</div>
  </details>
}

function ListOrEmpty<T>({ items, render }: { items: T[]; render: (item: T, index: number) => ReactNode }) {
  const { t } = useI18n()
  return items.length ? <ul className="space-y-3 text-14">{items.map((item, index) =>
    <li key={index} className="space-y-1 break-words">{render(item, index)}</li>)}</ul>
    : <p className="text-14 text-ink-2">{t('study.planNone')}</p>
}

function Budget({ record, plan }: { record: Run; plan: ResearchPlan }) {
  const { t, language } = useI18n()
  const number = new Intl.NumberFormat(language)
  const rows = [
    ['study.planCalls', plan.estimate.calls, record.budget.max_calls],
    ['study.planTokens', plan.estimate.tokens, record.budget.max_tokens],
    ...(record.budget.max_wall_s != null ? [['study.planTime', record.budget.max_wall_s, undefined] as const] : []),
  ] as const
  return <dl className="divide-y divide-border border-y border-border">
    {rows.map(([label, used, cap]) => <div key={label} className="flex flex-wrap items-baseline justify-between gap-x-2 gap-y-1 py-2">
      <dt className="text-14 text-ink-2">{t(label)}</dt>
      <dd className="break-all font-mono text-12">{number.format(used)}{cap != null && ` / ${number.format(cap)}`}</dd>
    </div>)}
  </dl>
}

const graph = [
  ['scenario', 'study.graphScenario'],
  ['evidence', 'study.graphEvidence'],
  ['panel', 'study.graphPanel'],
  ['brief', 'study.graphBrief'],
] as const satisfies ReadonlyArray<readonly [string, MessageKey]>
const edges: Edge[] = graph.slice(1).map(([target], index) => ({
  id: `${graph[index][0]}-${target}`, source: graph[index][0], target,
}))
// React Flow only paints nodes it can measure, so every node carries its own box size.
const NODE_WIDTH = 156
const NODE_HEIGHT = 41
function PlanGraph() {
  const { t } = useI18n()
  const nodes: Node[] = useMemo(() => graph.map(([id, label], index) => ({
    id, position: { x: 0, y: index * 60 }, data: { label: t(label) }, className: 'study-graph-node',
    width: NODE_WIDTH, height: NODE_HEIGHT, initialWidth: NODE_WIDTH, initialHeight: NODE_HEIGHT,
    sourcePosition: Position.Bottom, targetPosition: Position.Top, type: id === 'scenario' ? 'input' : id === 'brief' ? 'output' : 'default',
  })), [t])
  return <figure className={`${studyCard} space-y-2`}>
    <figcaption className="text-18 font-semibold">{t('study.planFlow')}</figcaption>
    <ol className="sr-only">{graph.map(([id, label]) => <li key={id}>{t(label)}</li>)}</ol>
    <div className="study-graph h-64 overflow-clip" aria-hidden="true" inert>
      <ReactFlowProvider>
        <ReactFlow nodes={nodes} edges={edges} fitView fitViewOptions={{ padding: 0.1, maxZoom: 1 }}
          onInit={(instance) => instance.fitView({ padding: 0.1, maxZoom: 1 })}
          defaultEdgeOptions={{ type: 'straight', markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--ink-2)' } }}
          nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} edgesFocusable={false}
          elementsSelectable={false} panOnDrag={false} zoomOnScroll={false} zoomOnDoubleClick={false} zoomOnPinch={false} />
      </ReactFlowProvider>
    </div>
  </figure>
}
