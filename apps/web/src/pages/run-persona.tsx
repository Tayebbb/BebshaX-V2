import { ArrowUpRight, Fingerprint } from 'lucide-react'
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { ToolVariantSchema, resourceId, type PanelMember, type PanelResponse, type Study, type Variant } from '../api/contract'
import { useGetAbout, useGetPanelStats, useGetStudy, useListPanel, useListPanelResponses } from '../api/hooks'
import { EmptyState, TextSkeleton } from '../components/core'
import { RequestFailure } from '../components/integration'
import { Button, Chip } from '../components/ui'
import { useI18n } from '../hooks'
import { safeLink, reading, runCard, unlinked, useRunRecord } from './run-context'
import { RunJourney, RunLoading, RunTitle } from './run-layout'
import { studyInput, studyLink, StudyPrimaryLink } from './study-layout'

const personaId = resourceId('per')
const scenarioId = resourceId('scn')
const knownFields = ['occupation', 'age', 'schedule'] as const

export function RunPersona() {
  const { personaId: id } = useParams()
  const parsed = personaId.safeParse(id)
  return parsed.success ? <PersonaRecord key={parsed.data} id={parsed.data} /> : <RequestFailure error={unlinked()} />
}

function PersonaRecord({ id }: { id: PanelMember['persona_id'] }) {
  const { record } = useRunRecord()
  const { t } = useI18n()
  const query = useListPanel({ path: { id: record.id }, query: { persona_id: id, limit: 1 } })
  const member = query.data?.items.find(item => item.persona_id === id && item.run_id === record.id &&
    item.workspace_id === record.workspace_id && item.card.persona_id === id && item.card.pack_id === item.pack_id)
  return <article className="space-y-6">
    <RunTitle surface="persona" />
    <RunJourney action={<StudyPrimaryLink to={`/runs/${record.id}/brief`}>{t('nextStep.action.brief')}</StudyPrimaryLink>} />
    <div className={`${reading} space-y-5`}>
      {query.error ? <RequestFailure error={query.error} retry={() => void query.refetch()} />
        : !query.data ? <RunLoading />
          : member ? <><Identity member={member} /><Responses member={member} /></>
            : query.data.items.length ? <RequestFailure error={unlinked()} />
              : <EmptyState title={t('research.panelPeople')} description={t('research.panelNone')} />}
    </div>
  </article>
}

function Identity({ member }: { member: PanelMember }) {
  const { t, language } = useI18n()
  const number = new Intl.NumberFormat(language)
  const about = useGetAbout({ query: { lang: language } })
  const pack = about.data?.persona_packs.find(item => item.id === member.pack_id && item.manifest.manifest_hash === member.selection_meta.manifest_hash)
  const datasetUrl = safeLink(pack?.manifest.dataset_url)
  return <section className={`${runCard} space-y-4`}>
    <div className="flex flex-wrap items-start justify-between gap-3">
      <div className="min-w-0 space-y-1">
        <h2 className="run-editorial text-28">{t('research.identity')}</h2>
        <p className="break-all font-mono text-14">{member.persona_id}</p>
      </div>
      <Chip tone="synthetic">{t('claim.synthetic')}</Chip>
    </div>
    <p className="border-y border-border py-3 text-14 text-synthetic">{t('research.simulation')}</p>
    <dl className="grid gap-3 text-14 sm:grid-cols-2">
      <div><dt className="text-ink-2">{t('research.pack')}</dt><dd className="break-all font-mono">{member.pack_id}</dd></div>
      <div><dt className="text-ink-2">{t('research.region')}</dt><dd className="break-words">{member.card.region_label}</dd></div>
      <div><dt className="text-ink-2">{t('research.rank')}</dt><dd className="font-mono">{number.format(member.rank)}</dd></div>
      <div><dt className="flex items-center gap-1 text-ink-2"><Fingerprint size={15} aria-hidden="true" />{t('research.manifest')}</dt>
        <dd className="break-all font-mono text-12">{member.selection_meta.manifest_hash}</dd></div>
    </dl>
    <dl className="divide-y divide-border border-y border-border">
      {Object.entries(member.card.fields).map(([key, field]) => {
        const label = knownFields.find(name => name === key)
        const value = typeof field.value === 'number' ? number.format(field.value)
          : Array.isArray(field.value) ? field.value.map(item => typeof item === 'number' ? number.format(item) :
            typeof item === 'string' ? item : JSON.stringify(item)).join(' · ') : field.value
        return <div className="grid gap-2 py-3 sm:grid-cols-[minmax(92px,0.4fr)_minmax(0,1fr)]" key={key}>
          <dt className={`break-all text-14 text-ink-2 ${label ? '' : 'font-mono'}`}>{label ? t(`research.field.${label}`) : key}</dt>
          <dd className="min-w-0 space-y-2"><p className="run-prose break-words">{value}</p>
            <Chip tone={field.provenance === 'SYNTHETIC' ? 'synthetic' : 'assumption'}>{t(`research.provenance.${field.provenance}`)}</Chip></dd>
        </div>
      })}
    </dl>
    {about.error && <RequestFailure error={about.error} retry={() => void about.refetch()} />}
    {pack && <details>
      <summary className="min-h-11 cursor-pointer py-3 text-14 font-semibold">{t('research.dataset')}</summary>
      <div className="space-y-2 break-words text-14 text-ink-2">
        <p>{pack.manifest.attribution}</p><p>{pack.manifest.modification_notice}</p>
        {pack.manifest.proxy_for && <p>{pack.manifest.proxy_for}</p>}
        {datasetUrl ? <a className={studyLink} href={datasetUrl} target="_blank" rel="noopener noreferrer">
          {pack.manifest.dataset} · {pack.manifest.license}<ArrowUpRight size={14} aria-hidden="true" /></a>
          : <p>{pack.manifest.dataset} · {pack.manifest.license}</p>}
      </div>
    </details>}
  </section>
}

function Responses({ member }: { member: PanelMember }) {
  const { record } = useRunRecord()
  const { t } = useI18n()
  const study = useGetStudy({ path: { id: record.study_id } })
  const stats = useGetPanelStats({ path: { id: record.id } })
  const [scenario, setScenario] = useState<Study['scenarios'][number]['id']>()
  const [variant, setVariant] = useState<Variant>()
  const [cursor, setCursor] = useState<string>()
  const query = useListPanelResponses({ path: { id: record.id }, query: { persona_id: member.persona_id, scenario_id: scenario, variant, cursor, limit: 12 } })
  const rows = query.data?.items.filter(item => item.persona_id === member.persona_id && item.run_id === record.id && item.workspace_id === record.workspace_id) ?? []
  const scenarioIds = [...new Set([
    ...(study.data?.scenarios.map(item => item.id) ?? []),
    ...(stats.data?.stats.filter(item => item.scenario_id && item.run_id === record.id && item.workspace_id === record.workspace_id).map(item => item.scenario_id!) ?? []),
    ...rows.map(item => item.scenario_id),
    ...(scenario ? [scenario] : []),
  ])]
  const scenarioLabel = (id: PanelResponse['scenario_id']) => study.data?.scenarios.find(item => item.id === id)?.label ?? id
  return <section className={`${runCard} space-y-4`}>
    <h2 className="run-editorial text-28">{t('research.responses')}</h2>
    <div className="grid gap-3 sm:grid-cols-2">
      <label className="space-y-1 text-14"><span>{t('research.scenario')}</span>
        <select className={studyInput} aria-label={t('research.scenario')} value={scenario ?? ''} onChange={event => {
          setScenario(scenarioId.safeParse(event.target.value).data); setCursor(undefined)
        }}>
          <option value="">{t('research.allScenarios')}</option>
          {scenarioIds.map(id => <option key={id} value={id}>{scenarioLabel(id)}</option>)}
        </select>
      </label>
      <label className="space-y-1 text-14"><span>{t('research.variant')}</span>
        <select className={studyInput} aria-label={t('research.variant')} value={variant ?? ''} onChange={event => {
          setVariant(ToolVariantSchema.safeParse(event.target.value).data); setCursor(undefined)
        }}>
          <option value="">{t('research.allVariants')}</option>
          {ToolVariantSchema.options.map(item => <option key={item} value={item}>{t(`research.variant.${item}`)}</option>)}
        </select>
      </label>
    </div>
    {query.error ? <RequestFailure error={query.error} retry={() => void query.refetch()} /> : !query.data
      ? <div role="status"><span className="sr-only">{t('run.loading')}</span><TextSkeleton lines={3} /></div>
      : rows.length > 0 ? <ul className="divide-y divide-border">
        {rows.map(row => <Response key={row.id} row={row} scenario={scenarioLabel(row.scenario_id)} />)}
      </ul> : <p className="text-14 text-ink-2">{t('research.none')}</p>}
    <div className="flex flex-wrap gap-2">
      {cursor && <Button variant="ghost" onClick={() => setCursor(undefined)}>{t('study.firstPage')}</Button>}
      {query.data?.next_cursor && <Button variant="secondary" onClick={() => setCursor(query.data?.next_cursor ?? undefined)}>{t('studies.loadMore')}</Button>}
    </div>
  </section>
}

function Response({ row, scenario }: { row: PanelResponse; scenario: string }) {
  const { t, language } = useI18n()
  const { record } = useRunRecord()
  const question = record.plan?.questions.find(item => item.id === row.question_id)
  const answer = row.valid ? row.answer : null
  return <li className="space-y-2 py-4">
    <div className="flex flex-wrap items-center gap-2 text-14">
      <span className="break-words font-semibold">{scenario}</span><Chip>{t(`research.variant.${row.variant}`)}</Chip><Chip tone="synthetic">{t('claim.synthetic')}</Chip>
    </div>
    <p className="break-all font-mono text-12 text-ink-2">{row.id} · {row.question_id}</p>
    {question && <p className="break-words text-14 text-ink-2">{row.variant === 'PARAPHRASE' ? question.paraphrase : question.text}</p>}
    {answer ? <div className="space-y-2">
      {answer.likert != null && <p className="font-mono">{new Intl.NumberFormat(language).format(answer.likert)} / {new Intl.NumberFormat(language).format(5)}</p>}
      {answer.choice && <p className="run-prose break-words">{answer.choice}</p>}
      {answer.text && <blockquote className="run-prose break-words">{answer.text}</blockquote>}
      {answer.rationale_short && <p className="break-words text-14 text-ink-2">{answer.rationale_short}</p>}
    </div> : <p className="text-14 text-ink-2">{t(row.valid ? 'core.citation.responseUnavailable' : 'research.invalidResponse')}</p>}
  </li>
}
