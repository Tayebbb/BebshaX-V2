import { ChevronRight, Play, Trash2 } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { type StudySummary, type Workspace } from '../api/contract'
import { useDeleteStudy, useStudyPages, RECENT_DECISION_LIMIT } from '../api/hooks'
import { useRunActions } from '../api/run-actions'
import { Dialog, JourneyTracker, RunLifecycleBadge, StudyListSkeleton, journeyStageFor, useToast } from '../components/core'
import { RequestFailure } from '../components/integration'
import { Button, Chip } from '../components/ui'
import { useI18n } from '../hooks'
import { useSession } from '../session/context'
import { useStartDecision } from './start-decision'
import { useOnline } from '../session/network'
import { SampleDecisionLink } from '../components/app-nav'
import { StudyHeader, StudyPermission, studyInput, studyLink } from './study-layout'

/**
 * THE APP, Today: with no decisions the page offers one big "Start your first
 * decision" plus "Try a sample". With decisions it shows a "Continue" card for
 * the latest one, carrying its JourneyTracker, and at most three recent
 * decisions underneath.
 */

const active = new Set(['PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'])
const RECENT_LIMIT = RECENT_DECISION_LIMIT

/**
 * The decision wizard is behind a button, so its chunk is not fetched until
 * the reader asks for it. The page behind the dialog is the largest contentful
 * paint on this route, and the wizard was on the critical path because it was
 * imported eagerly.
 */
const DecisionWizard = lazy(() =>
  import('../components/decision-wizard').then(m => ({ default: m.DecisionWizard })),
)

/**
 * The wizard's frame is loaded on demand.
 *
 * The frame carries the dialog library, which is about forty kilobytes, and
 * it is behind a button. The screen behind the dialog is the largest
 * contentful paint on this route, and it was paying for the dialog library
 * before it could paint.
 */
const WizardDialog = lazy(() =>
  import('../components/core/wizard').then(m => ({ default: m.WizardDialog })),
)

export function StudiesPage() {
  const { t } = useI18n()
  const session = useSession()
  const workspace = session.workspace
  const [wizardOpen, setWizardOpen] = useState(false)
  if (!workspace) return null
  const writable = session.canWrite(workspace.id)
  return <section className="space-y-6">
    <StudyHeader title={t('today.title')} description={t('today.subtitle')}
      action={writable && <Button variant="primary" className="gap-2" onClick={() => setWizardOpen(true)}>
        {t('action.newStudy')}<ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />
      </Button>} />
    {!writable && <StudyPermission />}
    <WorkspaceStudies key={workspace.id} workspace={workspace} writable={writable} />
    {writable && wizardOpen && <NewDecisionWizard open onOpenChange={setWizardOpen} workspaceId={workspace.id} />}
  </section>
}

/**
 * NewDecisionWizard is the modal form of the New decision flow. It runs the same
 * DecisionWizard as /studies/new, so the two entry points never drift apart.
 */
export function NewDecisionWizard({ open, onOpenChange, workspaceId }: {
  open: boolean
  onOpenChange: (open: boolean) => void
  workspaceId: Workspace['id']
}) {
  const { t } = useI18n()
  const [step, setStep] = useState(1)
  const decision = useStartDecision()
  return <WizardDialog
    open={open}
    onOpenChange={next => {
      onOpenChange(next)
      if (!next) setStep(1)
    }}
    title={t('wizard.title')}
  >
    <Suspense fallback={null}>
      <DecisionWizard
        step={step}
        onStepChange={setStep}
        onClose={() => onOpenChange(false)}
        onSubmit={draft => void decision.start(draft, workspaceId)}
        submitting={decision.working}
      />
    </Suspense>
    {decision.error != null && <RequestFailure error={decision.error} />}
  </WizardDialog>
}

function WorkspaceStudies({ workspace, writable }: { workspace: Workspace; writable: boolean }) {
  const { t } = useI18n()
  const session = useSession()
  const query = useStudyPages(workspace.id, { sort: 'updated_at', limit: RECENT_LIMIT })
  const decisions = query.data?.pages.flatMap(page => page.items) ?? []
  const latest = decisions[0]
  return <>
    {query.isPending && <StudyListSkeleton />}
    {query.error != null && <RequestFailure error={query.error} retry={() => void (query.isFetchNextPageError ? query.fetchNextPage() : query.refetch())} />}
    {!query.isPending && query.error == null && decisions.length === 0 && <TodayEmpty writable={writable} workspaceId={workspace.id} />}
    {!!decisions.length && <div className="space-y-6">
      {latest && <ContinueCard study={latest} />}
      {decisions.length > 1 && <section className="space-y-3" aria-label={t('today.recent.title')}>
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="space-y-1">
            <h2 className="text-20 font-semibold">{t('today.recent.title')}</h2>
            <p className="text-14 text-ink-2">{t('today.recent.help')}</p>
          </div>
        </div>
        <ul className="study-card divide-y divide-border overflow-hidden rounded-[14px] border border-border bg-surface" aria-label={t('today.recent.title')}>
          {decisions.slice(1).map(study => <StudyRow key={study.id} study={study} writable={writable} />)}
        </ul>
      </section>}
    </div>}
    <div className="flex flex-wrap items-center justify-between gap-3">
      <label className="flex items-center gap-3 text-14 text-ink-2">
        {t('auth.workspace')}
        <select className={`${studyInput} w-auto max-w-52`} aria-label={t('auth.workspace')} value={workspace.id} onChange={event => {
          const next = session.me?.workspaces.find(item => item.id === event.target.value)
          if (next) session.selectWorkspace(next.id)
        }}>
          {session.me?.workspaces.map(item => <option key={item.id} value={item.id}>
            {session.mode === 'mock' ? t(item.kind === 'PERSONAL' ? 'workspace.mock.personal' : 'workspace.mock.demo') : item.name}
          </option>)}
        </select>
      </label>
      {decisions.length > 0 && <Link className={studyLink} to="/decisions">{t('decisions.viewAll')}</Link>}
    </div>
  </>
}

function TodayEmpty({ writable, workspaceId }: { writable: boolean; workspaceId: Workspace['id'] }) {
  const { t } = useI18n()
  const { mode } = useSession()
  const [wizardOpen, setWizardOpen] = useState(false)
  return <div className="study-card space-y-5 p-6 sm:p-8">
    <div className="space-y-2">
      <h2 className="text-24 font-semibold">{t('today.empty.title')}</h2>
      <p className="max-w-[52ch] text-16 text-ink-2">{t('today.empty.help')}</p>
    </div>
    <div className="flex flex-wrap items-center gap-3">
      {writable && <Button variant="primary" className="gap-2" onClick={() => setWizardOpen(true)}>
        {t('today.empty.title')}<ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />
      </Button>}
      {mode === 'mock' && <SampleDecisionLink className={studyLink}>{t('today.sample.label')}</SampleDecisionLink>}
    </div>
    {mode === 'mock' && <p className="text-12 text-ink-2">{t('today.sample.help')}</p>}
    {writable && <NewDecisionWizard open={wizardOpen} onOpenChange={setWizardOpen} workspaceId={workspaceId} />}
  </div>
}

function ContinueCard({ study }: { study: StudySummary }) {
  const { t, language } = useI18n()
  const latest = study.latest_run
  const editing = `/studies/${study.id}/edit`
  const planning = latest?.status === 'AWAITING_APPROVAL' || latest?.status === 'PLANNING'
  const destination = latest ? (planning ? `/studies/${study.id}/plan/${latest.id}` : `/runs/${latest.id}`) : editing
  return <section className="study-card space-y-4 p-5 sm:p-6" aria-label={t('today.continue.title')}>
    <div className="space-y-1">
      <h2 className="text-20 font-semibold">{t('today.continue.title')}</h2>
      <p className="text-14 text-ink-2">{t('today.continue.help')}</p>
    </div>
    <div className="space-y-2">
      <h3 lang={study.lang} className="break-words text-18 font-semibold">
        <Link className="inline-flex items-center gap-2 hover:underline" to={destination}>{study.title}<ChevronRight size={16} className="shrink-0" aria-hidden="true" /></Link>
      </h3>
      <p lang={study.lang} className="break-words text-14 text-ink-2">{study.decision_question}</p>
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-12 text-ink-2">
        <span>{t(`study.${study.lang}`)}</span>
        <time dateTime={study.updated_at}>{new Intl.DateTimeFormat(language, { dateStyle: 'medium' }).format(new Date(study.updated_at))}</time>
      </div>
    </div>
    {latest && <JourneyTracker current={journeyStageFor(latest.status)} className="max-w-[34rem] pt-1" />}
    <div className="flex flex-wrap items-center gap-2">
      {latest && <><RunLifecycleBadge status={latest.status} /><Chip>{t(`mode.${latest.mode}`)}</Chip></>}
      <Link className={studyLink} to={destination}><Play size={15} aria-hidden="true" />{t('today.continue.title')}</Link>
    </div>
  </section>
}

function StudyRow({ study, writable }: { study: StudySummary; writable: boolean }) {
  const { t, language } = useI18n()
  const { mode } = useSession()
  const { toast } = useToast()
  const online = useOnline()
  const navigate = useNavigate()
  const actions = useRunActions()
  const remove = useDeleteStudy()
  const latest = study.latest_run
  const locked = actions.pending || remove.isPending || (mode === 'live' && !online)
  const canStartOrDelete = writable && !(latest && active.has(latest.status))
  const editing = `/studies/${study.id}/edit`
  const planning = latest?.status === 'AWAITING_APPROVAL' || latest?.status === 'PLANNING'
  const destination = latest ? (planning ? `/studies/${study.id}/plan/${latest.id}` : `/runs/${latest.id}`) : editing
  return <li className="grid gap-4 p-4 sm:p-5 lg:grid-cols-[minmax(0,1fr)_minmax(175px,0.32fr)_auto]">
    <div className="min-w-0 space-y-2">
      <h3 lang={study.lang} className="break-words text-18 font-semibold">
        <Link className="inline-flex items-center gap-2 hover:underline" to={destination}>{study.title}<ChevronRight size={16} className="shrink-0" aria-hidden="true" /></Link>
      </h3>
      <p lang={study.lang} className="break-words text-14 text-ink-2">{study.decision_question}</p>
      <div className="flex flex-wrap gap-x-3 gap-y-1 text-12 text-ink-2">
        <span>{t(`study.${study.lang}`)}</span>
        <time dateTime={study.updated_at}>{new Intl.DateTimeFormat(language, { dateStyle: 'medium' }).format(new Date(study.updated_at))}</time>
      </div>
      {latest && <JourneyTracker current={journeyStageFor(latest.status)} className="max-w-[26rem] pt-1" />}
    </div>
    <div className="flex flex-wrap content-start items-center gap-2 lg:mt-1">
      {latest ? <><RunLifecycleBadge status={latest.status} /><Chip>{t(`mode.${latest.mode}`)}</Chip>
        {latest.degraded && <Chip tone="alarm">{t('run.degraded')}</Chip>}</> : <span className="text-14 text-ink-2">{t('study.noRun')}</span>}
    </div>
    <div className="flex flex-wrap items-start gap-2">
      {destination !== editing && <Link className={studyLink} to={editing}>{t(writable ? 'study.edit' : 'study.view')}</Link>}
      {canStartOrDelete && <Button variant="secondary" disabled={locked} onClick={async () => {
          const run = await actions.start(study)
          if (run) void navigate(`/studies/${study.id}/plan/${run.id}`)
        }}>{t('studies.startRun')}</Button>}
      {canStartOrDelete && <Dialog title={t('study.delete')} description={t('study.deleteHelp')}
        trigger={<Button variant="secondary" className="w-11 px-0" disabled={locked} aria-label={`${t('study.delete')} · ${study.title}`}>
          <Trash2 size={16} aria-hidden="true" />
        </Button>}>
        <div className="space-y-3">
          <p className="break-words font-semibold">{study.title}</p>
          {remove.error != null && <RequestFailure error={remove.error} />}
          <Button variant="secondary" className="text-alarm" disabled={locked} onClick={() => remove.mutate(
            { path: { id: study.id }, headers: { 'If-Match': study.version } },
            { onSuccess: () => toast({ tone: 'success', title: t('study.deleted') }) },
          )}>{t('study.delete')}</Button>
        </div>
      </Dialog>}
    </div>
    {actions.error && <div className="lg:col-span-3"><RequestFailure error={actions.error} /></div>}
  </li>
}
