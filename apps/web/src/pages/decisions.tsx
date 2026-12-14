import { ChevronRight, Search, Trash2 } from 'lucide-react'
import { useDeferredValue, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { RunStatusSchema, StudyListQuerySchema, type StudyListQuery, type StudySummary, type Workspace } from '../api/contract'
import { useDeleteStudy, useListStudies, useStudyPages } from '../api/hooks'
import { useRunActions } from '../api/run-actions'
import { Dialog, EmptyState, JourneyTracker, RunLifecycleBadge, StudyListSkeleton, journeyStageFor, useToast } from '../components/core'
import { RequestFailure } from '../components/integration'
import { Button, Chip } from '../components/ui'
import { useI18n } from '../hooks'
import { useSession } from '../session/context'
import { useOnline } from '../session/network'
import { StudyHeader, StudyPermission, studyInput, studyLink } from './study-layout'

/**
 * SIMPLICITY RULE 2 and the Decisions requirement: the Decisions screen is a
 * plain list of cards. The search field only appears once there is more than
 * eight decisions, so the common case stays scannable.
 */

const SEARCH_THRESHOLD = 8
const orders = { updated_at: 'study.updated', created_at: 'study.created', title: 'study.byTitle' } as const
const active = new Set(['PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'])

export function DecisionsPage() {
  const { t } = useI18n()
  const session = useSession()
  const workspace = session.workspace
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<StudyListQuery['status']>()
  const [lang, setLang] = useState<StudyListQuery['lang']>()
  const [sort, setSort] = useState<NonNullable<StudyListQuery['sort']>>('updated_at')
  const term = useDeferredValue(search.trim())
  // The hooks below must run on every render, so the workspace id needs a
  // valid placeholder while the session is still resolving.
  const workspaceId = workspace?.id ?? ('ws_pending' as Workspace['id'])
  // The search box appears only once the workspace holds more than eight
  // decisions. That count must come from the unfiltered list, otherwise
  // typing a term that matches few decisions would unmount the input and
  // strand the user mid-search.
  const count = useListStudies({ path: { ws: workspaceId }, query: { limit: SEARCH_THRESHOLD + 1 } })
  const showSearch = (count.data?.items.length ?? 0) > SEARCH_THRESHOLD
  const query = useStudyPages(workspaceId, { search: term || undefined, status, lang, sort, limit: 20 })
  if (!workspace) return null
  const writable = session.canWrite(workspace.id)
  const decisions = query.data?.pages.flatMap(page => page.items) ?? []
  const total = decisions.length
  const filtered = Boolean(term || status || lang)
  return <section className="space-y-6">
    <StudyHeader title={t('decisions.title')} description={t('decisions.subtitle')}
      action={writable && <Button variant="primary" className="gap-2" onClick={() => { window.location.href = '/studies/new' }}>
        {t('action.newStudy')}<ChevronRight size={16} strokeWidth={1.5} aria-hidden="true" />
      </Button>} />
    {!writable && <StudyPermission />}
    <div role="group" aria-label={t('study.filters')} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-[minmax(210px,2fr)_repeat(3,minmax(115px,1fr))]">
      {showSearch && <label className="space-y-1 text-12 font-semibold text-ink-2">
        {t('study.search')}
        <span className="relative block">
          <Search size={17} className="pointer-events-none absolute left-3 top-4" aria-hidden="true" />
          <input className={`${studyInput} pl-9`} type="search" maxLength={120} value={search}
            placeholder={t('study.searchHint')} onChange={event => setSearch(event.target.value)} />
        </span>
      </label>}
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
      <p className="text-14 text-ink-2">{t('decisions.count')} <bdi className="tabular-nums text-ink">{total}</bdi></p>
      {filtered && <Button variant="ghost" onClick={() => { setSearch(''); setStatus(undefined); setLang(undefined) }}>{t('study.clear')}</Button>}
    </div>
    <div aria-busy={query.isPending || query.isFetchingNextPage} className="space-y-4">
      {query.isPending && <StudyListSkeleton />}
      {decisions.length === 0 && !query.error && <EmptyState title={t(filtered ? 'study.noMatches' : 'decisions.empty.title')}
        description={t(filtered ? 'study.noMatchesHelp' : writable ? 'decisions.empty.help' : 'study.readHelp')} />}
      {!!decisions.length && <ul className="study-card divide-y divide-border overflow-hidden rounded-[14px] border border-border bg-surface" aria-label={t('decisions.title')}>
        {decisions.map(study => <DecisionRow key={study.id} study={study} writable={writable} />)}
      </ul>}
      {query.error != null && <RequestFailure error={query.error} retry={() => void (query.isFetchNextPageError ? query.fetchNextPage() : query.refetch())} />}
      {query.hasNextPage && !query.isFetchNextPageError && <Button variant="secondary" disabled={query.isFetching} onClick={() => void query.fetchNextPage()}>
        {t(query.isFetchingNextPage ? 'studies.loading' : 'studies.loadMore')}
      </Button>}
    </div>
  </section>
}

function DecisionRow({ study, writable }: { study: StudySummary; writable: boolean }) {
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
      <h2 lang={study.lang} className="break-words text-18 font-semibold">
        <Link className="inline-flex items-center gap-2 hover:underline" to={destination}>{study.title}<ChevronRight size={16} className="shrink-0" aria-hidden="true" /></Link>
      </h2>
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
