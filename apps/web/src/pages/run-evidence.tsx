import { ArrowUpRight, BookOpen } from 'lucide-react'
import { useSearchParams } from 'react-router-dom'
import { ClaimTypeSchema, resourceId, type Claim, type ClaimType, type Source } from '../api/contract'
import { useClaimDetails, useClaimPages, useGetClaim, useSourcePages } from '../api/hooks'
import { ClaimStamp, EmptyState, TextSkeleton } from '../components/core'
import { RequestFailure } from '../components/integration'
import { Button, Chip } from '../components/ui'
import { useI18n } from '../hooks'
import { CitationLinks, ClaimTypeLabel, Verification } from './run-claims'
import { safeLink, reading, runCard, unlinked, useRunRecord } from './run-context'
import { RunJourney, RunTitle } from './run-layout'
import { studyInput, studyLink, StudyPrimaryLink } from './study-layout'

const claimId = resourceId('clm')
const sourceId = resourceId('src')
const claimLabels = { EVIDENCE: 'claim.evidence', SYNTHETIC: 'claim.synthetic', ASSUMPTION: 'claim.assumption' } as const

export function RunEvidence() {
  const { record } = useRunRecord()
  const [params, setParams] = useSearchParams()
  const { t } = useI18n()
  const type = ClaimTypeSchema.safeParse(params.get('type')).data
  const source = sourceId.safeParse(params.get('source')).data
  const selected = claimId.safeParse(params.get('claim')).data
  const sources = useSourcePages(record.study_id)
  const visibleSources = sources.data?.pages.flatMap(page => page.items.filter(item =>
    item.study_id === record.study_id && item.workspace_id === record.workspace_id)) ?? []
  const selectedSource = visibleSources.find(item => item.id === source)

  function select(key: 'claim' | 'type' | 'source', value: string) {
    setParams(old => {
      const next = new URLSearchParams(old)
      if (value) next.set(key, value)
      else next.delete(key)
      if (key !== 'claim') next.delete('claim')
      return next
    })
  }

  return <article className="evidence-ledger space-y-6">
    <RunTitle surface="evidence" />
    <RunJourney action={<StudyPrimaryLink to={`/runs/${record.id}/brief`}>{t('nextStep.action.brief')}</StudyPrimaryLink>} />
    <div role="group" aria-label={t('research.evidence')} className="grid items-end gap-3 rounded-[14px] border border-border bg-surface p-4 sm:grid-cols-2">
        <label className="block space-y-1 text-14 font-medium">
          <span>{t('research.claimType')}</span>
          <select className={studyInput} aria-label={t('research.claimType')} value={type ?? ''} onChange={event => select('type', event.target.value)}>
            <option value="">{t('research.allTypes')}</option>
            {ClaimTypeSchema.options.map(item => <option value={item} key={item}>{t(claimLabels[item])}</option>)}
          </select>
        </label>
        <label className="block space-y-1 text-14 font-medium">
          <span>{t('research.source')}</span>
          <select className={studyInput} aria-label={t('research.source')} value={source ?? ''} disabled={sources.isPending}
            onChange={event => select('source', event.target.value)}>
            <option value="">{t('research.allSources')}</option>
            {visibleSources.map(item => <option key={item.id} value={item.id}>{item.title || item.id}</option>)}
            {source && !selectedSource && <option value={source}>{source}</option>}
          </select>
        </label>
      {sources.error != null && <div className="sm:col-span-2"><RequestFailure error={sources.error}
        retry={() => void (sources.isFetchNextPageError ? sources.fetchNextPage() : sources.refetch())} /></div>}
      {sources.hasNextPage && !sources.isFetchNextPageError && <Button className="justify-self-start sm:col-span-2" variant="secondary" disabled={sources.isFetchingNextPage}
        onClick={() => void sources.fetchNextPage()}>{t(sources.isFetchingNextPage ? 'run.loading' : 'research.moreSources')}</Button>}
    </div>
    <div className="grid items-start gap-4 min-[1050px]:grid-cols-[minmax(250px,0.65fr)_minmax(0,1.35fr)]">
      <section className="min-w-0 rounded-[14px] border border-border bg-surface p-3 sm:p-4">
        <h2 className="border-b border-border px-2 pb-3 text-18 font-semibold">{t('research.claims')}</h2>
        <ClaimList key={`${type}/${source}`} type={type} source={source} selected={selected} onSelect={id => select('claim', id)} />
      </section>
      <div id="evidence-selection" className={`${reading} min-w-0 space-y-4`}>
        {selected ? <EvidenceDetail key={selected} id={selected} sources={visibleSources} /> :
          <EmptyState className="rounded-[14px] border border-border bg-surface px-4 sm:px-5" title={t('research.claimDetail')}
            description={t('research.selectClaim')} icon={<BookOpen size={20} strokeWidth={1.5} aria-hidden="true" />} />}
        {selectedSource && <SourceRecord source={selectedSource} />}
      </div>
    </div>
  </article>
}

function ClaimList({ type, source, selected, onSelect }: {
  type?: ClaimType; source?: Source['id']; selected?: Claim['id']; onSelect: (id: Claim['id']) => void
}) {
  const { record } = useRunRecord()
  const { t } = useI18n()
  const list = useClaimPages(record.id, type)
  const scoped = list.data?.pages.flatMap(page => page.items.filter(item => item.run_id === record.id && item.workspace_id === record.workspace_id)) ?? []
  const details = useClaimDetails(source ? scoped.map(item => item.id) : [])
  const claims = source ? scoped.filter((item, index) => {
    const detail = details[index].data
    return !details[index].error && detail?.id === item.id && detail.run_id === record.id && detail.workspace_id === record.workspace_id &&
      detail.citations.some(citation => citation.target_kind === 'CHUNK' && citation.target?.source_id === source)
  }) : scoped
  const loading = list.isPending || details.some(result => result.isPending)
  const detailError = details.find(result => result.error)?.error
  return <div className="space-y-3">
    {list.error != null && <RequestFailure error={list.error} retry={() => void (list.isFetchNextPageError ? list.fetchNextPage() : list.refetch())} />}
    {detailError != null && <RequestFailure error={detailError} retry={() => details.filter(result => result.error).forEach(result => void result.refetch())} />}
    {loading && !claims.length && <div role="status" className="divide-y divide-border" aria-label={t('run.loading')}>
      {[0, 1, 2].map(row => <TextSkeleton key={row} lines={3} className="p-3" />)}
    </div>}
    {claims.length === 0 && !loading && !list.error && detailError == null && <p className="border-t border-border pt-3 text-14 text-ink-2">{t('research.none')}</p>}
    <ul className={`divide-y divide-border ${selected ? 'max-h-64 overflow-y-auto min-[1050px]:max-h-none' : ''}`}>
      {claims.map(item => <li key={item.id}>
        <button type="button" aria-controls="evidence-selection" aria-pressed={selected === item.id}
          className="run-claim-select grid w-full gap-2 rounded-lg p-3 text-start hover:bg-surface-2"
          onClick={() => onSelect(item.id)}>
          <span className="flex flex-wrap gap-2"><ClaimTypeLabel type={item.type} /><span className="text-12 font-medium text-ink-2">{t(`research.support.${item.support}`)}</span></span>
          <span className="line-clamp-3 break-words text-14">{item.text}</span>
        </button>
      </li>)}
    </ul>
    {list.hasNextPage && !list.isFetchNextPageError && <Button variant="secondary" disabled={list.isFetchingNextPage} onClick={() => void list.fetchNextPage()}>
      {t(list.isFetchingNextPage ? 'run.loading' : 'studies.loadMore')}
    </Button>}
  </div>
}

function SourceRecord({ source }: { source: Source }) {
  const { t } = useI18n()
  const href = safeLink(source.uri)
  return <section className={`${runCard} space-y-3`}>
    <h2 className="run-editorial text-28">{t('research.sourceRecord')}</h2>
    <p className="break-words font-semibold">{source.title || source.id}</p>
    <p className="break-all font-mono text-12 text-ink-2">{source.id}</p>
    <Chip>{t(`study.source.${source.status}`)}</Chip>
    {href && <a className={studyLink} href={href} target="_blank" rel="noopener noreferrer">
      {t('research.external')}<ArrowUpRight size={16} aria-hidden="true" /></a>}
  </section>
}

function EvidenceDetail({ id, sources }: { id: Claim['id']; sources: Source[] }) {
  const { t, language } = useI18n()
  const { record } = useRunRecord()
  const query = useGetClaim({ path: { id } })
  if (query.error) return <RequestFailure error={query.error} retry={() => void query.refetch()} />
  if (!query.data) return <div role="status" className={runCard} aria-label={t('run.loading')}><TextSkeleton lines={7} /></div>
  const claim = query.data
  if (claim.id !== id || claim.run_id !== record.id || claim.workspace_id !== record.workspace_id) return <RequestFailure error={unlinked()} />
  const number = new Intl.NumberFormat(language)
  const primaryCitation = claim.citations.find(citation => citation.target)?.id
  return <section className={`${runCard} evidence-record space-y-4`}>
    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
      <div className="space-y-1"><h2 className="run-editorial text-28">{t('research.claimDetail')}</h2>
        <p className="break-all font-mono text-12 text-ink-2">{claim.id}</p></div>
      <Verification claim={claim} />
    </div>
    <p className="evidence-statement whitespace-pre-wrap break-words text-18 font-medium">{claim.text}</p>
    <ClaimStamp claim={claim} />
    {claim.type === 'SYNTHETIC' && <p className="text-14 text-synthetic">{t('research.simulation')}</p>}
    <h3 className="border-t border-border pt-3 text-18 font-semibold">
      {t('research.citationCount')} <span className="font-mono text-12 text-ink-2">{number.format(claim.citations.filter(c => c.target).length)}</span>
    </h3>
    {claim.citations.length === 0 && <p className="text-14 text-ink-2">{t('core.claim.noCitations')}</p>}
    {claim.citations.map(citation => <div className="space-y-3 border-t border-border pt-3" key={citation.id}>
      <p className="break-all font-mono text-12 text-ink-2">{citation.target_id}</p>
      {citation.target_kind === 'CHUNK' && citation.target && <blockquote className="marketing-proof-quote run-prose rounded-r-lg bg-bg px-4 py-3">
        {citation.quote ?? citation.target.text}
      </blockquote>}
      {!citation.target && <p className="text-14 text-alarm">{t('research.missingCitation')}</p>}
      <CitationLinks citation={citation} runId={record.id} sources={sources} primary={primaryCitation === citation.id} />
    </div>)}
  </section>
}
