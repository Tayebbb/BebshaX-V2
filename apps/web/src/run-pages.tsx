import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { resourceId, type Run } from './api/contract'
import { isRunActive, canStartReplacement, useRunProgress } from './api/progress'
import { useRunActions } from './api/run-actions'
import { useGetBrief, useListClaims } from './api/hooks'
import { apiError } from './api/errors'
import { useI18n } from './hooks'
import { useOnline } from './session/network'
import { useSession } from './session/context'
import { RequestFailure, RequireWorkspaceWrite } from './components/integration'
import { Button, Chip } from './components/ui'

type Surface = 'progress' | 'plan' | 'evidence' | 'brief'
const runIdSchema = resourceId('run')
const studyIdSchema = resourceId('std')
const absent = () => apiError('NOT_FOUND', 'Resource unavailable.')

export function RunPage({ surface = 'progress' }: { surface?: Surface }) {
  const params = useParams()
  const parsed = runIdSchema.safeParse(params.runId)
  if (!parsed.success) return <RequestFailure error={absent()} />
  const study = surface === 'plan' ? studyIdSchema.safeParse(params.id) : undefined
  if (study && !study.success) return <RequestFailure error={absent()} />
  return <RunScreen key={`${parsed.data}/${surface}`} id={parsed.data} studyId={study?.data} surface={surface} />
}

function RunScreen({ id, studyId, surface }: { id: Run['id']; studyId?: string; surface: Surface }) {
  const { t, language } = useI18n()
  const [replay, setReplay] = useState(false)
  const { view, snapshot, streamError, streaming, retry } = useRunProgress(id, { replay })
  const actions = useRunActions()
  const navigate = useNavigate()
  const session = useSession()
  const online = useOnline()
  if (snapshot.error) return <RequestFailure error={snapshot.error} retry={retry} />
  if (!view || !snapshot.data) return <p role="status">{t('run.loading')}</p>
  if (studyId && snapshot.data.study_id !== studyId) return <RequestFailure error={absent()} />
  const run = view.run
  const record = snapshot.data
  const path = `/runs/${run.id}`
  const planPath = `/studies/${run.study_id}/plan/${run.id}`
  const busy = actions.pending || (!online && session.mode === 'live')
  const number = new Intl.NumberFormat(language)
  const date = new Intl.DateTimeFormat(language, { timeStyle: 'medium' })
  return <article className="space-y-6">
    <header className="space-y-3 border-b border-border pb-5">
      <div className="flex flex-wrap items-center gap-2">
        <Chip tone={run.mode === 'REPLAY' ? 'synthetic' : 'assumption'}>{t(`mode.${run.mode}`)}</Chip>
        {run.degraded && <Chip tone="alarm">{t('run.degraded')}</Chip>}
        {!session.canWrite(record.workspace_id) && <Chip tone="assumption">{t('auth.readOnly')}</Chip>}
      </div>
      <h1 className="font-display text-36 font-bold tracking-[-0.04em]">
        {surface === 'plan' ? t('run.review') : surface === 'brief' ? t('run.brief') : surface === 'evidence' ? t('run.evidence') : t('app.runs')}
      </h1>
      <p role="status" className="text-14 font-semibold">{t(`status.${run.status}`)}</p>
    </header>
    {streamError && <RequestFailure error={streamError} retry={retry} retryLabel="action.reconnect" />}
    {actions.error && <RequestFailure error={actions.error} retry={actions.error.code === 'VERSION_CONFLICT' ? () => void snapshot.refetch() : undefined} />}
    {surface === 'evidence' ? <RunEvidence id={id} /> : surface === 'brief' ? <RunBrief id={id} /> : <>
      <div className="flex flex-wrap gap-2">
        {surface === 'progress' && run.status === 'AWAITING_APPROVAL' && <Link className="inline-flex min-h-11 items-center rounded-6 border border-border px-4 text-14 font-semibold" to={planPath}>{t('run.review')}</Link>}
        {run.status === 'PUBLISHED' && <Link className="inline-flex min-h-11 items-center rounded-6 border border-border px-4 text-14 font-semibold" to={`${path}/brief`}>{t('run.brief')}</Link>}
        {record.mode === 'REPLAY' && <Button variant="secondary" disabled={replay} onClick={() => setReplay(true)}>{t('run.recording')}</Button>}
        <RequireWorkspaceWrite workspaceId={record.workspace_id} fallback={false}>
          {surface === 'plan' && record.status === 'AWAITING_APPROVAL' && run.status === 'AWAITING_APPROVAL' && record.plan &&
            <Button disabled={busy || record.cancel_requested} onClick={async () => {
              if (record.plan && await actions.approve(record, record.plan)) navigate(path)
            }}>{t('run.approve')}</Button>}
          {isRunActive(record) && isRunActive(run) && record.mode !== 'REPLAY' && <Button variant="secondary" disabled={busy || record.cancel_requested}
            onClick={() => void actions.cancel(record)}>{t(record.cancel_requested ? 'run.cancelling' : 'run.cancel')}</Button>}
          {canStartReplacement(record) && <Button variant="secondary" disabled={busy} onClick={async () => {
            const replacement = await actions.start({ id: record.study_id, workspace_id: record.workspace_id })
            if (replacement) navigate(`/studies/${replacement.study_id}/plan/${replacement.id}`)
          }}>{t('run.retry')}</Button>}
          {!isRunActive(record) && record.status !== 'OTHER' && record.mode !== 'REPLAY' && <Button variant="secondary" disabled={busy} onClick={async () => {
            const copy = await actions.replay(record)
            if (copy) navigate(`/runs/${copy.id}`)
          }}>{t('run.replay')}</Button>}
        </RequireWorkspaceWrite>
      </div>
      {surface === 'plan' && record.plan && <section className="space-y-2 border-y border-border py-4">
        <p className="text-14">{record.plan.hypotheses.map(item => item.text).join(' ')}</p>
        <ol className="list-inside list-decimal space-y-1 text-14">{record.plan.questions.map(item => <li key={item.id}>{item.text}</li>)}</ol>
      </section>}
      <dl className="flex flex-wrap gap-6 text-14">
        <div><dt className="text-ink-2">{t('run.budget')}</dt><dd className="font-mono">{number.format(run.usage.used_calls)} / {number.format(run.budget.max_calls)}</dd></div>
        {view.panel && <div><dt className="text-ink-2">{t('run.panel')}</dt><dd className="font-mono">{number.format(view.panel.completed)} / {number.format(view.panel.total)}</dd></div>}
      </dl>
      <section className="max-w-720 space-y-3">
        <h2 className="font-display text-22 font-semibold">{t('run.timeline')}</h2>
        {!view.events.length && <p className="text-14 text-ink-2">{t(streaming ? 'run.waiting' : 'run.noEvents')}</p>}
        <ol className="divide-y divide-border">{view.events.slice().reverse().map(event => <li key={event.id} className="flex flex-wrap items-center justify-between gap-3 py-2 text-12">
          <span>{t(`event.${event.type}`)}</span><time dateTime={event.ts}>{date.format(new Date(event.ts))}</time>
        </li>)}</ol>
      </section>
    </>}
  </article>
}

function RunEvidence({ id }: { id: Run['id'] }) {
  const { t } = useI18n()
  const [cursor, setCursor] = useState<string>()
  const query = useListClaims({ path: { id }, query: { cursor } })
  if (query.error) return <RequestFailure error={query.error} retry={() => void query.refetch()} />
  if (!query.data) return <p role="status">{t('run.loading')}</p>
  const labels = { EVIDENCE: 'claim.evidence', SYNTHETIC: 'claim.synthetic', ASSUMPTION: 'claim.assumption', OTHER: 'run.other' } as const
  const next = query.data.next_cursor
  return <section className="space-y-3">
    {!query.data.items.length && <p>{t('run.emptyEvidence')}</p>}
    <ul className="max-w-720 divide-y divide-border">{query.data.items.map(claim => <li key={claim.id} className="flex flex-wrap items-start gap-2 py-3 text-14">
      <Chip tone={claim.support === 'UNSUPPORTED' || claim.support === 'CONTRADICTED' ? 'alarm' : 'assumption'}>{t(labels[claim.type])}</Chip>
      <p>{claim.text}</p>
    </li>)}</ul>
    {next && <Button variant="secondary" onClick={() => setCursor(next)}>{t('studies.loadMore')}</Button>}
  </section>
}

function RunBrief({ id }: { id: Run['id'] }) {
  const { t } = useI18n()
  const query = useGetBrief({ path: { id } })
  if (query.error) return <RequestFailure error={query.error} retry={() => void query.refetch()} />
  if (!query.data) return <p role="status">{t('run.loading')}</p>
  return <section className="max-w-720 space-y-4">
    <p className="border-y border-border py-3 text-14 text-ink-2">{query.data.disclaimer}</p>
    {query.data.sections.map((section, index) => <p key={index} className="text-16">{section.text}</p>)}
  </section>
}
