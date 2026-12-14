import type { Brief, Claim, ClaimDetail } from '../api/contract'
import { lazy, Suspense, useState } from 'react'
import { useClaimDetails, useGetBrief, useGetBriefMarkdown, useGetPanelStats, useGetStudy } from '../api/hooks'
import { isRunActive } from '../api/progress'
import { EmptyState, IntervalDisplay, TextSkeleton } from '../components/core'
import { RecommendationCard } from '../components/core/recommendation'
import { RequestFailure } from '../components/integration'
import { Chip } from '../components/ui'
import { useI18n } from '../hooks'
import { BriefClaim } from './run-claims'
import { isFinding, reading, runCard, unlinked, useRunRecord } from './run-context'
import { RunLoading, RunJourney, RunTitle } from './run-layout'
import { StudyPrimaryLink } from './study-layout'
import { StudyPrimaryButton } from './study-layout'

/**
 * The interval chart pulls in the charting library, which is the heaviest
 * dependency in the app. It sits inside a collapsed disclosure, so the brief
 * above the fold never waits for it. The chart is fetched the first time the
 * reader opens the disclosure.
 */
const IntervalChart = lazy(() =>
  import('../components/core/interval-chart').then(m => ({ default: m.IntervalChart })),
)

export function RunBrief() {
  const { t } = useI18n()
  const { record } = useRunRecord()
  const published = record.status === 'PUBLISHED'
  // The brief is fetched as soon as the route is known, rather than after the
  // Run record has arrived. The record decides what the page shows, but the
  // brief is the largest contentful paint on this route, and waiting for the
  // record before asking for it put two round trips in a row on the critical
  // path. A Run that has not published yet has no brief, and the server says
  // so; that answer is the empty state below, not a failure.
  const query = useGetBrief({ path: { id: record.id } })
  return <article className="space-y-6">
    <RunTitle surface="brief" />
    <RunJourney action={<StudyPrimaryLink to={`/runs/${record.id}/evidence`}>{t('nextStep.action.sources')}</StudyPrimaryLink>} />
    <div className={reading}>
      {!published ? <EmptyState title={t('research.publication')}
        description={t(isRunActive(record) ? 'research.publishing' : 'research.noPublication')} />
        : query.error ? <RequestFailure error={query.error} retry={() => void query.refetch()} />
          : !query.data ? <RunLoading />
            : query.data.run_id === record.id && query.data.workspace_id === record.workspace_id
              ? <BriefDocument brief={query.data} /> : <RequestFailure error={unlinked()} />}
    </div>
  </article>
}

function BriefDocument({ brief }: { brief: Brief }) {
  const { t, language } = useI18n()
  const { record } = useRunRecord()
  const ids = [...new Set([
    ...brief.sections.flatMap(section => section.claim_ids),
    ...brief.contradictions.flatMap(item => [item.claim_a_id, item.claim_b_id]),
    ...brief.validation_plan.map(item => item.claim_id),
  ])]
  const details = useClaimDetails(ids)
  const claims = new Map<Claim['id'], ClaimDetail>()
  details.forEach((query, index) => {
    const claim = query.data
    if (!query.error && claim?.id === ids[index] && claim?.run_id === record.id && claim?.workspace_id === record.workspace_id) claims.set(claim.id, claim)
  })
  const gaps = [...claims.values()].filter(claim => !isFinding(claim))
  const labelled = new Set<Claim['id']>()
  const sections = [...new Set(brief.sections.map(section => section.key))].map(key => ({
    key,
    notes: brief.sections.filter(section => section.key === key && section.claim_ids.every(id => {
      const linked = claims.get(id)
      return linked && isFinding(linked) && linked.text !== section.text
    })).map(section => section.text).filter(Boolean),
    claims: [...new Set(brief.sections.filter(section => section.key === key).flatMap(section => section.claim_ids))].flatMap(id => {
      const claim = claims.get(id)
      if (!claim || labelled.has(id) || !isFinding(claim)) return []
      labelled.add(id)
      return [claim]
    }),
  })).filter(section => section.notes.length || section.claims.length)
  const remaining = [...claims.values()].filter(claim => isFinding(claim) && !labelled.has(claim.id))
  const date = new Intl.DateTimeFormat(language, { dateStyle: 'medium', timeStyle: 'short' })
  const failed = details.find(query => query.error)
  const missingRecords = details.some(query => query.data) && details.some((query, index) => query.data && !claims.has(ids[index]) && !query.error)

  return <div className="space-y-6">
    <section className={`${runCard} space-y-3`} aria-label={t('research.publication')}>
      <p className="flex flex-wrap items-center gap-x-4 gap-y-1 text-12 text-ink-2">
        <bdi className="break-all font-mono">{brief.id}</bdi>
        <time dateTime={brief.published_at}>{date.format(new Date(brief.published_at))}</time>
      </p>
      <p className="run-prose font-semibold">{t('research.decisionSupport')}</p>
      <p className="whitespace-pre-wrap break-words text-14 text-ink-2">{brief.disclaimer}</p>
      <BriefDownload />
    </section>
    {(sections.length > 0 || gaps.length > 0) && <nav aria-label={t('research.sections')} className="flex flex-wrap gap-x-4 gap-y-1 border-b border-border pb-2">
      {sections.map(section => <a className="inline-flex min-h-11 items-center text-14 underline underline-offset-4" key={section.key} href={`#brief-${section.key}`}>
        {t(`research.section.${section.key}`)}</a>)}
      {gaps.length > 0 && <a className="inline-flex min-h-11 items-center text-14 underline underline-offset-4" href="#brief-withheld">{t('research.withheld')}</a>}
    </nav>}
    {details.some(query => query.isPending) && <div role="status"><span className="sr-only">{t('run.loading')}</span><TextSkeleton lines={4} /></div>}
    {failed && <RequestFailure error={failed.error} retry={() => { details.filter(query => query.error).forEach(query => void query.refetch()) }} />}
    {missingRecords && <RequestFailure error={unlinked()} />}
    <RecommendationCard claims={[...claims.values()]} validationCount={brief.validation_plan.length} />
    {sections.map(section => <section id={`brief-${section.key}`} key={section.key} className={`${runCard} run-section space-y-3`}>
      <h2 className="run-editorial text-28">{t(`research.section.${section.key}`)}</h2>
      {section.notes.map((note, index) => <p key={index} className="run-prose whitespace-pre-wrap break-words">{note}</p>)}
      {section.claims.map(claim => <BriefClaim key={claim.id} claim={claim} anchor />)}
    </section>)}
    {remaining.length > 0 && <section className={`${runCard} space-y-3`}>
      <h2 className="run-editorial text-28">{t('research.findings')}</h2>
      {remaining.map(claim => <BriefClaim key={claim.id} claim={claim} anchor />)}
    </section>}
    {gaps.length > 0 && <section id="brief-withheld" className={`${runCard} run-section space-y-3`}>
      <h2 className="run-editorial text-28">{t('research.withheld')}</h2>
      <p className="text-14 text-ink-2">{t('research.withheldHelp')}</p>
      {gaps.map(claim => <BriefClaim key={claim.id} claim={claim} anchor />)}
    </section>}
    {brief.contradictions.length > 0 && <section className={`${runCard} space-y-4`}>
      <h2 className="run-editorial text-28">{t('research.section.CONTRADICTIONS')}</h2>
      {brief.contradictions.filter(item => item.run_id === record.id && item.workspace_id === record.workspace_id).map(item => <div key={item.id} className="space-y-2 border-t border-border py-2">
        <p className="run-prose break-words">{item.explanation}</p>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {[item.claim_a_id, item.claim_b_id].map(id => <ClaimReference key={id} id={id} resolved={claims.has(id)} />)}
        </div>
      </div>)}
    </section>}
    <PanelIntervals />
    {brief.validation_plan.length > 0 && <section className={`${runCard} space-y-4`}>
      <h2 className="run-editorial text-28">{t('research.section.VALIDATION_PLAN')}</h2>
      <ol className="divide-y divide-border">{brief.validation_plan.map((item, index) => <li className="space-y-2 py-3" key={index}>
        <Chip>{t(`research.test.${item.test_type}`)}</Chip>
        <p className="run-prose break-words">{item.description}</p>
        <ClaimReference id={item.claim_id} resolved={claims.has(item.claim_id)} />
      </li>)}</ol>
    </section>}
    {!brief.sections.length && !ids.length && <EmptyState title={t('research.empty')} description={t('research.none')} />}
  </div>
}

function BriefDownload() {
  const { t } = useI18n()
  const { record } = useRunRecord()
  const file = useGetBriefMarkdown({ path: { id: record.id } }, { enabled: false })
  async function download() {
    const result = await file.refetch()
    if (!result.isSuccess) return
    const url = URL.createObjectURL(new Blob([result.data], { type: 'text/markdown;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = `${record.id}.md`
    document.body.append(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return <div className="space-y-2">
    <StudyPrimaryButton disabled={file.isFetching} onClick={() => void download()}>{t('research.export')}</StudyPrimaryButton>
    {file.error && <RequestFailure error={file.error} retry={() => void download()} />}
  </div>
}

function ClaimReference({ id, resolved }: { id: Claim['id']; resolved: boolean }) {
  return resolved ? <a className="inline-flex min-h-11 items-center whitespace-nowrap font-mono text-12 underline" href={`#${id}`}>{id}</a>
    : <bdi className="break-all font-mono text-12 text-ink-2">{id}</bdi>
}

function PanelIntervals() {
  const { record } = useRunRecord()
  const { t, language } = useI18n()
  // The chart is fetched the first time the reader opens the disclosure, not
  // while the brief is still being read. The state has to be declared before
  // the early returns below, or the hook count changes between renders.
  const [chartRequested, setChartRequested] = useState(false)
  // The panel statistics are the largest payload on this route, and the
  // disclosure that uses them starts closed. Asking for them on mount put
  // the request and its validation on the critical path of the paragraph at
  // the top of the brief, which is the page's largest contentful paint.
  // They are asked for when the reader opens the disclosure instead.
  const query = useGetPanelStats({ path: { id: record.id } }, { enabled: chartRequested })
  const study = useGetStudy({ path: { id: record.study_id } }, { enabled: chartRequested })
  const number = new Intl.NumberFormat(language)
  // The disclosure asks for the chart the first time the reader opens it.
  // Every branch renders its own `<details>`, so every branch needs the
  // handler, or the first click would do nothing.
  const open = (event: { currentTarget: HTMLDetailsElement }) => {
    if (event.currentTarget.open) setChartRequested(true)
  }
  if (query.error) return <RequestFailure error={query.error} retry={() => void query.refetch()} />
  if (!chartRequested) return <details className={runCard} onToggle={open}>
    <summary className="flex min-h-11 cursor-pointer items-center run-editorial text-28">{t('research.intervals')}</summary>
  </details>
  if (!query.data) return <details className={runCard} open onToggle={open}>
    <summary className="flex min-h-11 cursor-pointer items-center run-editorial text-28">{t('research.intervals')}</summary>
    <TextSkeleton lines={2} />
  </details>
  const stats = query.data.stats.filter(stat => stat.run_id === record.id && stat.workspace_id === record.workspace_id &&
    (stat.kind === 'CI' || stat.kind === 'DELTA'))
  if (!stats.length) return null
  // The study carries the readable option names. Without it the chart axis
  // would show internal ids, which no reader can act on.
  const optionNames = new Map<string, string>(
    (study.data?.scenarios ?? []).map(scenario => [scenario.id, scenario.label])
  )
  const chartIntervals = stats.flatMap(stat => {
    if (stat.kind !== 'CI' && stat.kind !== 'DELTA') return []
    // Recharts uses the category value as its own React key, so the label has
    // to be unique even when two stats share a scenario id. The stat id is
    // always unique; the scenario and question ids are appended for reading.
    const label = stat.kind === 'DELTA'
      ? `${stat.value.a} → ${stat.value.b} · ${stat.id}`
      : `${stat.scenario_id ?? stat.question_id} · ${stat.question_id} · ${stat.id}`
    const nameOf = (id?: string | null) => (id ? optionNames.get(id) : undefined)
    const option = nameOf(stat.scenario_id)
    // A delta compares two options, so both names belong on the axis.
    const axisLabel = stat.kind === 'DELTA'
      ? [nameOf(stat.value.a) ?? stat.value.a, nameOf(stat.value.b) ?? stat.value.b].join(' → ')
      : option ? `${option} · ${stat.question_id}` : stat.question_id
    return [{ id: stat.id, label, axisLabel, interval: stat.value }]
  })
  return <details className={runCard} open onToggle={open}>
    <summary className="flex min-h-11 cursor-pointer items-center run-editorial text-28">{t('research.intervals')}</summary>
    {/* The body of a disclosure that is closed is not read, and drawing it
        cost the route more than the rest of the page put together: the
        robustness list and the interval table were eighty elements, laid out
        and then hidden, before the paragraph at the top of the brief could be
        painted. It is drawn when the reader opens the disclosure, which is
        when they can see it. */}
    {chartRequested && <div className="space-y-3 pt-2">
      <p className="text-14 text-ink-2">{t('research.intervalHelp')}</p>
      <Suspense fallback={<div className="h-52 w-full" aria-hidden="true" />}>
        <IntervalChart intervals={chartIntervals} />
      </Suspense>
      {query.data.robustness.map(verdict => <div key={verdict.base_delta_stat_id} className="flex flex-wrap items-center gap-2 text-14">
        <bdi className="font-mono">{verdict.question_id}</bdi><Chip>{t(`research.robust.${verdict.verdict}`)}</Chip>
        <span className="text-ink-2">{t('research.checkedVariants')} {number.format(verdict.variants_checked.length)}</span>
      </div>)}
      <div className="grid gap-3 sm:grid-cols-2">
        {stats.map(stat => (stat.kind === 'CI' || stat.kind === 'DELTA') && <div className="space-y-2 rounded-lg border border-border bg-bg p-3" key={stat.id}>
          <IntervalDisplay interval={stat.value} label={t(stat.kind === 'DELTA' ? 'research.delta' : 'research.intervals')} />
          <p className="break-all font-mono text-12">{stat.question_id} · {stat.kind === 'DELTA' ? `${stat.value.a} / ${stat.value.b}` : stat.scenario_id}</p>
          <p className="text-12 text-ink-2">{t('research.sample')} {number.format(stat.n)} · {t(`research.variant.${stat.variant}`)}</p>
        </div>)}
      </div>
    </div>}
  </details>
}
