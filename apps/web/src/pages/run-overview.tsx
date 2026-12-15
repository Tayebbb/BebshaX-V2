import { ReactFlow, ReactFlowProvider, Position, Handle, MarkerType, type Node as FlowNode, type NodeProps } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { Activity, ArrowUpRight, CircleCheck, CircleDot, CircleX, Clock3 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { NodeSchema, type Node, type Run } from '../api/contract'
import { useListPanel } from '../api/hooks'
import { canStartReplacement, isRunActive } from '../api/progress'
import { useRunActions } from '../api/run-actions'
import { Dialog, TextSkeleton } from '../components/core'
import { RequestFailure } from '../components/integration'
import { Button } from '../components/ui'
import { useI18n } from '../hooks'
import { useSession } from '../session/context'
import { useOnline } from '../session/network'
import { runCard, useRunRecord } from './run-context'
import { PublishedLink, RunJourney, RunTitle } from './run-layout'
import { StudyPrimaryLink, studyInput } from './study-layout'

const stages = ['planner', 'evidence_analyst', 'select_panel', 'panel_fanout', 'stats', 'critic', 'publish_gate'] as const
const positions = [[0, 0], [180, 0], [360, 0], [360, 82], [180, 82], [0, 82], [0, 164]]
const sides = [
  [Position.Right, Position.Left], [Position.Right, Position.Left], [Position.Bottom, Position.Left],
  [Position.Left, Position.Top], [Position.Left, Position.Right], [Position.Bottom, Position.Right], [Position.Bottom, Position.Top],
]
const edges = stages.slice(1).map((target, index) => ({
  id: target, source: stages[index], target, type: 'smoothstep',
  markerEnd: { type: MarkerType.ArrowClosed, color: 'var(--ink-2)' },
}))
// React Flow only paints nodes it can measure, so every node carries its own box size.
const NODE_WIDTH = 150
const NODE_HEIGHT = 55
type Stage = NonNullable<Run['node_states'][Node]>
type GraphNode = FlowNode<{ name: Node; state: Stage; source: Position; target: Position }, 'stage'>
const icons = { PENDING: Clock3, RUNNING: Activity, COMPLETED: CircleCheck, FAILED: CircleX, OTHER: CircleDot } as const
const tones = { PENDING: 'text-ink-2', RUNNING: 'text-ink', COMPLETED: 'text-evidence', FAILED: 'text-alarm', OTHER: 'text-ink-2' } as const

function StageLabel({ name, state }: { name: Node; state: Stage }) {
  const { t } = useI18n()
  const Icon = icons[state]
  return <div className="flex items-start gap-2 text-14">
    <Icon size={16} className={`mt-0.5 shrink-0 ${tones[state]}`} aria-hidden="true" />
    <div><p className="font-semibold">{t(`research.node.${name}`)}</p><p className={`text-12 ${tones[state]}`}>{t(`research.nodeStatus.${state}`)}</p></div>
  </div>
}
function StageBox({ data }: NodeProps<GraphNode>) {
  return <div className="run-flow-node">
    {data.name !== 'planner' && <Handle type="target" position={data.target} />}
    <StageLabel {...data} />
    {data.name !== 'publish_gate' && <Handle type="source" position={data.source} />}
  </div>
}
const nodeTypes = { stage: StageBox }

function RunGraph({ run }: { run: Run }) {
  const { t } = useI18n()
  const nodes: GraphNode[] = useMemo(() => stages.map((name, index) => {
    const [x, y] = positions[index]
    const [source, target] = sides[index]
    return {
      id: name, position: { x, y },
      width: NODE_WIDTH, height: NODE_HEIGHT,
      initialWidth: NODE_WIDTH, initialHeight: NODE_HEIGHT,
      data: { name, state: run.node_states[name] ?? 'PENDING', source, target }, type: 'stage',
    }
  }), [run.node_states])
  return <section className={`${runCard} space-y-3`}>
    <h2 className="text-22 font-semibold">{t('research.workflow')}</h2>
    <p className="text-14 text-ink-2">{t('research.workflowHelp')}</p>
    <ol className="divide-y divide-border sm:sr-only">{stages.map(name =>
      <li className="py-2" key={name}><StageLabel name={name} state={run.node_states[name] ?? 'PENDING'} /></li>)}</ol>
    <div aria-hidden="true" inert className="study-graph hidden h-[252px] sm:block">
      <ReactFlowProvider>
        <ReactFlow nodes={nodes} edges={edges} nodeTypes={nodeTypes} fitView fitViewOptions={{ padding: 0.12, maxZoom: 1 }}
          onInit={(instance) => instance.fitView({ padding: 0.12, maxZoom: 1 })}
          nodesDraggable={false} nodesConnectable={false} nodesFocusable={false} edgesFocusable={false} elementsSelectable={false}
          panOnDrag={false} zoomOnScroll={false} zoomOnPinch={false} zoomOnDoubleClick={false} />
      </ReactFlowProvider>
    </div>
  </section>
}

export function RunOverview() {
  const { t } = useI18n()
  const { record, view, streaming, play, replay } = useRunRecord()
  const { run, panel } = view
  const { canWrite, mode } = useSession()
  const online = useOnline()
  const actions = useRunActions()
  const navigate = useNavigate()
  const writable = canWrite(record.workspace_id)
  const active = isRunActive(record) && isRunActive(run)
  const busy = actions.pending || (mode === 'live' && !online)
  const waiting = record.status === 'AWAITING_APPROVAL'
  const published = record.status === 'PUBLISHED'
  const terminal = !isRunActive(record) && !published && record.status !== 'OTHER'
  const path = `/runs/${record.id}`
  return <article className="space-y-6">
    <RunTitle surface="overview" />
    <PlainStepper run={run} />
    <RunJourney action={published ? <PublishedLink /> : waiting
      ? <StudyPrimaryLink to={`/studies/${record.study_id}/plan/${record.id}`}>{t('run.review')}</StudyPrimaryLink>
      : <StudyPrimaryLink to={`/runs/${record.id}/brief`}>{t('research.openBrief')}</StudyPrimaryLink>} />
    <section className={`${runCard} flex flex-wrap items-start justify-between gap-3`} aria-label={t('research.publication')}>
      <div className="space-y-1">
        <h2 className="text-18 font-semibold">{t(published ? 'research.published' : 'research.publication')}</h2>
        <p className="max-w-720 text-14 text-ink-2">{t(published ? 'research.decisionSupport' : terminal ? 'research.noPublication'
          : waiting || record.status === 'PLANNING' ? 'research.awaitPublication' : 'research.publishing')}</p>
        {record.replayed_from_run_id && <Link className="inline-flex min-h-11 items-center gap-2 break-all font-mono text-12 underline" to={`/runs/${record.replayed_from_run_id}`}>
          {record.replayed_from_run_id}<ArrowUpRight size={14} aria-hidden="true" /></Link>}
      </div>
      {record.mode === 'REPLAY' && <Button variant="secondary" disabled={replay} onClick={play}>{t('run.recording')}</Button>}
      {writable && !isRunActive(record) && record.status !== 'OTHER' && record.mode !== 'REPLAY' &&
        <Button variant="secondary" disabled={busy} onClick={async () => {
          const copy = await actions.replay(record)
          if (copy) void navigate(`/runs/${copy.id}`)
        }}>{t('run.replay')}</Button>}
    </section>
    {terminal && <section className={`${runCard} space-y-3`} aria-label={t('research.failure')}>
      <h2 className="text-18 font-semibold text-alarm">{t(`status.${record.status}`)}</h2>
      {record.failure && <p className="flex flex-wrap gap-2 break-all text-14 text-ink-2">
        <bdi className="font-mono">{record.failure.code}</bdi>
        {record.failure.node && <span>{t(`research.node.${record.failure.node}`)}</span>}
      </p>}
      {writable && canStartReplacement(record) && <Button variant="secondary" disabled={busy} onClick={async () => {
        const next = await actions.start({ id: record.study_id, workspace_id: record.workspace_id })
        if (next) void navigate(`/studies/${next.study_id}/plan/${next.id}`)
      }}>{t('run.retry')}</Button>}
    </section>}
    {writable && active && record.mode !== 'REPLAY' && <div>
      {record.cancel_requested ? <p role="status">{t('run.cancelling')}</p> : <Dialog title={t('run.cancel')} description={t('research.cancelHelp')}
        trigger={<Button variant="secondary" disabled={busy}>{t('run.cancel')}</Button>}>
        <div className="space-y-3">{actions.error && <RequestFailure error={actions.error} />}
          <Button variant="secondary" disabled={busy} onClick={() => void actions.cancel(record)}>{t('run.cancel')}</Button></div>
      </Dialog>}
    </div>}
    {actions.error && <RequestFailure error={actions.error} />}
    <div className="grid items-start gap-4 min-[1100px]:grid-cols-[minmax(0,1fr)_minmax(232px,0.43fr)]">
      <div className="min-w-0 space-y-4"><RunGraph run={run} /><Timeline /></div>
      <aside className="min-w-0 space-y-4"><RunMetrics run={run} panel={panel} /><PanelRoster path={path} /></aside>
    </div>
    {active && record.mode !== 'REPLAY' && <p className="flex items-center gap-2 text-12 text-ink-2" role="status">
      <Activity size={14} aria-hidden="true" />{t(streaming ? 'research.resume' : 'run.waiting')}</p>}
  </article>
}

function RunMetrics({ run, panel }: { run: Run; panel?: { completed: number; total: number } }) {
  const { t, language } = useI18n()
  const fmt = new Intl.NumberFormat(language, { maximumFractionDigits: 1 })
  return <section className={`${runCard} space-y-4`}>
    <h2 className="text-22 font-semibold">{t('research.budget')}</h2>
    {([
      ['research.calls', run.usage.used_calls, run.budget.max_calls],
      ['research.tokens', run.usage.used_tokens, run.budget.max_tokens],
      ...(run.usage.wall_s != null && run.budget.max_wall_s != null
        ? [['research.seconds', run.usage.wall_s, run.budget.max_wall_s] as const] : []),
      ...(panel && panel.total > 0 ? [['research.panelProgress', panel.completed, panel.total] as const] : []),
    ] as const).map(([label, value, max]) => <div key={label} className="space-y-1">
      <div className="flex flex-wrap justify-between gap-1 text-12"><span className="text-ink-2">{t(label)}</span>
        <span className="font-mono">{fmt.format(value)} / {fmt.format(max)}</span></div>
      <progress className="run-meter block w-full" aria-label={t(label)} max={max} value={Math.min(value, max)} />
    </div>)}
  </section>
}

function Timeline() {
  const { t, language } = useI18n()
  const { view, streaming } = useRunRecord()
  const [node, setNode] = useState<Node>()
  const date = new Intl.DateTimeFormat(language, { timeStyle: 'medium' })
  const events = view.events.filter(event => !node || event.node === node).slice().reverse()
  return <section className={`${runCard} space-y-4`}>
    <div className="flex flex-wrap items-center justify-between gap-3">
      <h2 className="text-22 font-semibold">{t('research.timeline')}</h2>
      <select className={`${studyInput} max-w-48`} aria-label={t('research.eventFilter')} value={node ?? ''} onChange={event => setNode(NodeSchema.safeParse(event.target.value).data)}>
        <option value="">{t('research.eventsAll')}</option>
        {NodeSchema.options.map(name => <option key={name} value={name}>{t(`research.node.${name}`)}</option>)}
      </select>
    </div>
    {!events.length && <p className="text-14 text-ink-2">{t(node ? 'research.none' : streaming ? 'run.waiting' : 'run.noEvents')}</p>}
    <ol className="max-h-96 divide-y divide-border overflow-auto" tabIndex={events.length ? 0 : undefined} aria-label={t('research.timeline')}>
      {events.map(event => <li className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1 py-2 pr-2 text-14" key={event.id}>
        <span>{t(`event.${event.type}`)}{event.node && <span className="text-ink-2"> · {t(`research.node.${event.node}`)}</span>}</span>
        <time className="font-mono text-12 text-ink-2" dateTime={event.ts}>{date.format(new Date(event.ts))}</time>
      </li>)}
    </ol>
  </section>
}
function PanelRoster({ path }: { path: string }) {
  const { t } = useI18n()
  const { record } = useRunRecord()
  const [cursor, setCursor] = useState<string>()
  const query = useListPanel({ path: { id: record.id }, query: { limit: 6, cursor } })
  return <section className={`${runCard} space-y-3`}>
    <h2 className="text-22 font-semibold">{t('research.panelPeople')}</h2>
    <p className="text-12 text-ink-2">{t('research.simulation')}</p>
    {query.error ? <RequestFailure error={query.error} retry={() => void query.refetch()} /> : !query.data ? <TextSkeleton lines={3} />
      : query.data.items.length ? <ul className="divide-y divide-border">
        {query.data.items.map(member => <li key={member.persona_id}>
          <Link className="flex min-h-11 items-center justify-between gap-1 break-all font-mono text-12 hover:underline" to={`${path}/personas/${member.persona_id}`}>
            {member.persona_id}<ArrowUpRight size={14} className="shrink-0" aria-hidden="true" /></Link></li>)}
      </ul> : <p className="text-14 text-ink-2">{t('research.panelNone')}</p>}
    <div className="flex flex-wrap gap-2">
      {cursor && <Button variant="ghost" onClick={() => setCursor(undefined)}>{t('study.firstPage')}</Button>}
      {query.data?.next_cursor && <Button variant="secondary" onClick={() => setCursor(query.data?.next_cursor ?? undefined)}>{t('studies.loadMore')}</Button>}
    </div>
  </section>
}

/**
 * PlainStepper names the four stages a founder cares about — queued,
 * simulating customers, checking sources, writing the brief — rather than the
 * internal node names. It says plainly that the page can be left.
 */
const plainStages = [
  { key: 'queued', node: 'planner', labelKey: 'research.plain.queued' },
  { key: 'panel', node: 'select_panel', labelKey: 'research.plain.panel' },
  { key: 'sources', node: 'evidence_analyst', labelKey: 'research.plain.sources' },
  { key: 'brief', node: 'publish_gate', labelKey: 'research.plain.brief' },
] as const

function PlainStepper({ run }: { run: Run }) {
  const { t } = useI18n()
  const order = stages as readonly Node[]
  const indexOf = (node: Node) => order.indexOf(node)
  const reached = Math.max(...plainStages.map(stage => indexOf(stage.node)))
  const failed = Object.values(run.node_states).includes('FAILED')
  return <section className={`${runCard} space-y-4`} aria-label={t('research.plain.stepper')} data-plain-stepper="true">
    <h2 className="text-18 font-semibold">{t('research.plain.stepper')}</h2>
    <ol className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {plainStages.map(stage => {
        const state = run.node_states[stage.node] ?? 'PENDING'
        const done = indexOf(stage.node) < reached || state === 'COMPLETED'
        const current = indexOf(stage.node) === reached && state !== 'COMPLETED'
        const label = state === 'FAILED' ? t('research.plain.failed')
          : done ? t('research.plain.done')
          : current ? t('research.plain.working')
          : t('research.plain.waiting')
        return <li key={stage.key} className={`flex items-start gap-2 text-14 ${current ? 'font-semibold' : ''}`}>
          <span aria-hidden="true" className={`mt-1 h-2 w-2 shrink-0 rounded-full ${done ? 'bg-evidence' : state === 'FAILED' ? 'bg-alarm' : 'bg-ink-3'}`} />
          <span className="space-y-1">
            <span className="block">{t(stage.labelKey)}</span>
            <span className="block text-12 text-ink-2">{label}</span>
          </span>
        </li>
      })}
    </ol>
    {failed
      ? <p className="text-14 font-semibold text-alarm" role="status">{t('research.plain.failed')}</p>
      : <p className="text-14 text-ink-2" role="status">{t('research.plain.canLeave')}</p>}
  </section>
}
