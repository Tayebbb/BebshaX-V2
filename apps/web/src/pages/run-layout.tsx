import type { ReactNode } from 'react'
import { useState } from 'react'
import { LockKeyhole } from 'lucide-react'
import { NavLink, Outlet, useParams } from 'react-router-dom'
import type { Run } from '../api/contract'
import { useGetStudy } from '../api/hooks'
import { useRunProgress } from '../api/progress'
import { JourneyTracker, NextStepBar, RunLifecycleBadge, journeyStageFor } from '../components/core'
import { RequestFailure } from '../components/integration'
import { Chip } from '../components/ui'
import { useI18n } from '../hooks'
import { useSession } from '../session/context'
import { StudyHeader, StudyPrimaryLink, studyLink } from './study-layout'
import { missing, runIdSchema, useRunRecord, type RunContext } from './run-context'
import { PageSkeleton, RouteSkeleton } from './route-skeleton'

export function RunRoute() {
  const { runId } = useParams()
  const id = runIdSchema.safeParse(runId)
  if (!id.success) return <RequestFailure error={missing()} />
  // The brief is asked for as soon as the address is known, in the runtime,
  // so the request travels while this route's chunks are still on the wire.
  return <RunContent key={id.data} id={id.data} />
}

function RunContent({ id }: { id: Run['id'] }) {
  const { t } = useI18n()
  const { canWrite } = useSession()
  const [replay, setReplay] = useState(false)
  const progress = useRunProgress(id, { replay })
  if (progress.snapshot.error) return <RequestFailure error={progress.snapshot.error} retry={progress.retry} />
  const record = progress.snapshot.data
  if (!record || !progress.view) return <RouteSkeleton />
  const path = `/runs/${id}`
  const nav = [[path, 'research.overview'], [`${path}/brief`, 'research.brief'], [`${path}/evidence`, 'research.evidence']] as const
  const context: RunContext = { ...progress, record, view: progress.view, replay, play: () => setReplay(true) }
  return <div className="min-w-0 space-y-5">
    <nav aria-label={t('app.runs')} className="flex flex-wrap gap-2 border-b border-border pb-3">
      {nav.map(([href, label]) => <NavLink key={href} to={href} end className={({ isActive }) =>
        `${studyLink} ${isActive ? 'run-current bg-surface-2' : 'text-ink-2'}`}>{t(label)}</NavLink>)}
    </nav>
    {!canWrite(record.workspace_id) && <aside className="flex items-start gap-2 border-b border-border pb-3 text-14 text-ink-2">
      <LockKeyhole size={16} strokeWidth={1.5} className="mt-0.5 shrink-0" aria-hidden="true" />
      <p>{t('research.readonly')}</p>
    </aside>}
    {progress.streamError && <RequestFailure error={progress.streamError} retry={progress.retry} retryLabel="action.reconnect" />}
    <Outlet context={context} />
  </div>
}

export function RunTitle({ surface, action }: { surface: 'overview' | 'brief' | 'evidence' | 'persona'; action?: ReactNode }) {
  const { t, language } = useI18n()
  const { record, view } = useRunRecord()
  const study = useGetStudy({ path: { id: record.study_id } })
  const status = surface === 'overview' ? view.run.status : record.status
  return <header className="space-y-3">
    <div className="flex flex-wrap items-center gap-2" role="status">
      <RunLifecycleBadge status={status} />
      <Chip tone={record.mode === 'REPLAY' ? 'synthetic' : 'assumption'}>{t(`mode.${record.mode}`)}</Chip>
      {view.run.degraded && <Chip tone="alarm">{t('run.degraded')}</Chip>}
      <bdi className="break-all font-mono text-12 text-ink-2">{record.id}</bdi>
    </div>
    <StudyHeader title={t(`research.${surface}`)} description={t(`research.${surface}Help`)} action={action} />
    <div className="grid grid-cols-[minmax(0,1fr)_auto] items-start gap-2 text-14 text-ink-2">
      {study.data && <p lang={study.data.lang} className="col-start-1 row-start-1 break-words">{study.data.title}</p>}
      <p className="col-start-2 row-start-1">{t('research.seed')} <bdi className="font-mono tabular-nums text-ink">{new Intl.NumberFormat(language, { useGrouping: false }).format(record.seed)}</bdi></p>
    </div>
  </header>
}

export function RunLoading() {
  return <PageSkeleton layout="document" bodyOnly />
}

export function PublishedLink() {
  const { record } = useRunRecord()
  const { t } = useI18n()
  return <StudyPrimaryLink to={`/runs/${record.id}/brief`}>{t('research.openBrief')}</StudyPrimaryLink>
}

/**
 * RunJourney is the pair every decision screen shows: the JourneyTracker across
 * the top, and the NextStepBar pinned at the bottom naming the one action that
 * moves the decision forward. The stage comes from the Run record, so all four
 * Run surfaces read the same.
 */
export function RunJourney({ action }: { action?: ReactNode }) {
  const { record } = useRunRecord()
  const stage = journeyStageFor(record.status)
  const kind = record.status === 'PUBLISHED' ? 'complete' : stage
  return <>
    <JourneyTracker current={stage} />
    <NextStepBar kind={kind} action={action} className="next-step-bar--pinned" />
  </>
}
