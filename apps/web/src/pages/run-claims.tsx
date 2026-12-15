import { ArrowUpRight } from 'lucide-react'
import { Link } from 'react-router-dom'
import { type Claim, type ClaimDetail, type ResolvedCitation, type Source } from '../api/contract'
import { CitationViewer, IntervalDisplay } from '../components/core'
import { MarginStamps } from '../components/core/brief-visuals'
import { Chip } from '../components/ui'
import { useI18n } from '../hooks'
import { studyLink } from './study-layout'
import { isFinding, safeLink } from './run-context'

export function ClaimTypeLabel({ type }: { type: Claim['type'] }) {
  const { t } = useI18n()
  const labels = { EVIDENCE: 'claim.evidence', SYNTHETIC: 'claim.synthetic', ASSUMPTION: 'claim.assumption', OTHER: 'run.other' } as const
  return <Chip tone={type === 'EVIDENCE' ? 'evidence' : type === 'SYNTHETIC' ? 'synthetic' : 'assumption'}>{t(labels[type])}</Chip>
}

export function Verification({ claim }: { claim: Claim }) {
  const { t } = useI18n()
  return <div className="flex flex-wrap items-center gap-2">
    <Chip tone={claim.support === 'SUPPORTED' ? 'evidence' : isFinding(claim) ? 'assumption' : 'alarm'}>
      {t(`research.support.${claim.support}`)}
    </Chip>
    {claim.robustness && <Chip>{t(`research.robust.${claim.robustness}`)}</Chip>}
  </div>
}

export function CitationLinks({ citation, runId, sources = [], primary = false }: {
  citation: ResolvedCitation; runId: Claim['run_id']; sources?: Source[]; primary?: boolean
}) {
  const { t } = useI18n()
  const href = citation.target_kind === 'CHUNK' && citation.target
    ? safeLink(sources.find(item => item.id === citation.target?.source_id)?.uri) : undefined
  return <div className="flex flex-wrap gap-2">
    <CitationViewer citation={citation} primary={primary} />
    {citation.target_kind === 'RESPONSE' && citation.target && <Link className={studyLink} to={`/runs/${runId}/personas/${citation.target.persona_id}`}>
      {t('research.persona')}<ArrowUpRight size={16} aria-hidden="true" /></Link>}
    {href && <a className={studyLink} href={href} target="_blank" rel="noopener noreferrer">
      {t('research.external')}<ArrowUpRight size={16} aria-hidden="true" /></a>}
  </div>
}

export function BriefClaim({ claim, anchor }: { claim: ClaimDetail; anchor?: boolean }) {
  const { t, language } = useI18n()
  const number = new Intl.NumberFormat(language)
  return <article id={anchor ? claim.id : undefined} className="run-claim space-y-3 border-t border-border py-4">
    <div className="run-claim-margin space-y-2">
      <MarginStamps claim={claim} />
      <Verification claim={claim} />
    </div>
    <div className="min-w-0 space-y-3">
      <p className="run-prose break-words whitespace-pre-wrap bg-surface text-ink">{claim.text}</p>
      {claim.type === 'SYNTHETIC' && <p className="text-12 text-synthetic">{t('research.simulation')}</p>}
      {isFinding(claim) && claim.citations.map(citation => {
        if (citation.target_kind !== 'PANEL_STAT' || !citation.target || !['CI', 'DELTA'].includes(citation.target.kind)) return null
        const stat = citation.target
        if (stat.kind !== 'CI' && stat.kind !== 'DELTA') return null
        return <div key={citation.id} className="space-y-2 rounded-lg border border-border bg-bg p-3">
          <IntervalDisplay interval={stat.value} label={t(stat.kind === 'DELTA' ? 'research.delta' : 'research.intervals')} />
          <p className="text-12 text-ink-2">{t('research.sample')} <bdi className="font-mono">{number.format(stat.n)}</bdi> · {t(`research.variant.${stat.variant}`)}</p>
          <p className="text-12 text-ink-2">{t('research.intervalHelp')}</p>
        </div>
      })}
      <Link className="inline-flex min-h-11 items-center gap-2 text-14 font-semibold underline underline-offset-4" to={`/runs/${claim.run_id}/evidence?claim=${claim.id}`}>
        {t('research.evidenceLink')}<ArrowUpRight size={14} aria-hidden="true" />
      </Link>
    </div>
  </article>
}
