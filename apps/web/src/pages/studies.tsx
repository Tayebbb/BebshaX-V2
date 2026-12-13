import { ChevronRight, Play, Search, Trash2 } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { RunStatusSchema, StudyListQuerySchema, type StudyListQuery, type StudySummary, type Workspace } from '../api/contract'
import { useDeleteStudy, useStudyPages } from '../api/hooks'
import { useRunActions } from '../api/run-actions'
import { Dialog, EmptyState, JourneyTracker, RunLifecycleBadge, StudyListSkeleton, journeyStageFor, useToast } from '../components/core'
import { WizardDialog } from '../components/core/wizard'
import { DecisionWizard } from '../components/decision-wizard'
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

const orders = { updated_at: 'study.updated', created_at: 'study.created', title: 'study.byTitle' } as const
const active = new Set(['PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'])
const RECENT_LIMIT = 3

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
    {writable && <NewDecisionWizard open={wizardOpen} onOpenChange={setWizardOpen} workspaceId={workspace.id} />}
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
    <DecisionWizard
      step={step}
      onStepChange={setStep}
      onClose={() => onOpenChange(false)}
      onSubmit={draft => void decision.start(draft, workspaceId)}
      submitting={decision.working}
    />
    {decision.error != null && <RequestFailure error={decision.error} />}
  </WizardDialog>
}

function WorkspaceStudies({ workspace, writable }: { workspace: Workspace; writable: boolean }) {
  const { t } = useI18n()
  const session = useSession()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<StudyListQuery['status']>()
  const [lang, setLang] = useState<StudyListQuery['lang']>()
  const [sort, setSort] = useState<NonNullable<StudyListQuery['sort']>>('updated_at')
  const term = useDeferredValue(search.trim())
  const query = useStudyPages(workspace.id, { search: term || undefined, status, lang, sort, limit: RECENT_LIMIT })
  const decisions = query.data?.pages.flatMap(page => page.items) ?? []
  const filtered = Boolean(term || status || lang)
  const latest = decisions[0]
  function clear() {
    setSearch('')
    setStatus(undefined)
    setLang(undefined)
  }
  return <>
    {query.isPending && <StudyListSkeleton />}
    {query.error != null && <RequestFailure error={query.error} retry={() => void (query.isFetchNextPageError ? query.fetchNextPage() : query.refetch())} />}
    {!query.isPending && query.error == null && decisions.length === 0 && !filtered && <TodayEmpty writable={writable} workspaceId={workspace.id} />}
    {!!decisions.length && <div className="space-y-6">
      {latest && <ContinueCard study={latest} />}
      {decisions.length > 1 && <section className="space-y-3" aria-label={t('today.recent.title')}>
        <div className="space-y-1">
          <h2 className="text-20 font-semibold">{t('today.recent.title')}</h2>
          <p className="text-14 text-ink-2">{t('today.recent.help')}</p>
        </div>
        <ul className="study-card divide-y divide-border overflow-hidden rounded-[14px] border border-border bg-surface" aria-label={t('today.recent.title')}>
          {decisions.slice(1).map(study => <StudyRow key={study.id} study={study} writable={writable} />)}
        </ul>
      </section>}
    </div>}
    <div role="group" aria-label={t('study.filters')} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[minmax(210px,2fr)_repeat(3,minmax(115px,1fr))]">
      <label className="space-y-1 text-12 font-semibold text-ink-2">
        {t('study.search')}
        <span className="relative block">
          <Search size={17} className="pointer-events-none absolute left-3 top-4" aria-hidden="true" />
          <input className={`${studyInput} pl-9`} type="search" maxLength={120} value={search}
            placeholder={t('study.searchHint')} onChange={event => setSearch(event.target.value)} />
        </span>
      </label>
      <label className="space-y-1 text-12 font-semibold text-ink-2">
        {t('run.status')}
        <select className={studyInput} aria-label={t('run.status')} value={status ?? ''} onChange={event => setStatus(RunStatusSchema.safeParse(event.target.value).data)}>
          <option value="">{t('study.allStatuses')}</option>
          {RunStatusSchema.options.map(value => <option key={value} value={value}>{t(`status.${value}`)}</option>)}
        </select>
      </label>
      <label className="space-y-1 text-12 font-semibold text-ink-2">
        {t('study.language')}
        <select className={studyInput} aria-label={t('study.language')} value={lang ?? ''} onChange={event => setLang(StudyListQuerySchema.shape.lang.safeParse(event.target.value).data)}>
          <option value="">{t('study.allLanguages')}</option>
          <option value="en">{t('study.en')}</option><option value="bn">{t('study.bn')}</option>
        </select>
      </label>
      <label className="space-y-1 text-12 font-semibold text-ink-2">
        {t('study.sort')}
        <select className={studyInput} aria-label={t('study.sort')} value={sort} onChange={event => setSort(StudyListQuerySchema.shape.sort.parse(event.target.value) ?? 'updated_at')}>
          {Object.entries(orders).map(([value, label]) => <option key={value} value={value}>{t(label)}</option>)}
        </select>
      </label>
    </div>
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
      {filtered && <Button variant="ghost" onClick={clear}>{t('study.clear')}</Button>}
    </div>
    {filtered && decisions.length === 0 && !query.isPending && <EmptyState title={t('study.noMatches')} description={t('study.noMatchesHelp')} />}
  </>
}

function TodayEmpty({ writable, workspaceId }: { writable: boolean; workspaceId: Workspace['id'] }) {
  const { t } = useI18n()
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
      <SampleDecisionLink className={studyLink}>{t('today.sample.label')}</SampleDecisionLink>
    </div>
    <p className="text-12 text-ink-2">{t('today.sample.help')}</p>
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
