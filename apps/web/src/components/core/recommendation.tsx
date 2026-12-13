import type { ClaimDetail } from '../../api/contract'
import { useI18n } from '../../hooks'
import { isFinding } from '../../pages/run-context'

/**
 * RecommendationCard is the first thing a reader sees on the brief. It names
 * three things in plain words: what to do, how sure the answer is, and what
 * would change it. Everything it states comes from the brief's own claims, so
 * it cannot claim more than the evidence supports.
 */
export function RecommendationCard({
  claims,
  validationCount,
}: {
  claims: ClaimDetail[]
  validationCount: number
}) {
  const { t } = useI18n()
  const findings = claims.filter(isFinding)
  const supported = findings.filter(claim => claim.support === 'SUPPORTED').length
  const contradicted = findings.filter(claim => claim.support === 'CONTRADICTED').length
  const partial = findings.filter(claim => claim.support === 'PARTIAL').length
  const assumptions = claims.filter(claim => claim.type === 'ASSUMPTION').length
  const synthetic = claims.filter(claim => claim.type === 'SYNTHETIC').length
  const cited = findings.filter(claim => claim.type === 'EVIDENCE').length

  // "How sure" is a count of the brief's own verification, never a confidence
  // percentage the evidence does not carry.
  const certainty = findings.length === 0 ? 'none' : contradicted > 0 ? 'low' : supported === findings.length ? 'high' : 'mixed'
  const certaintyKeys = {
    none: 'research.recommendation.certainty.none',
    low: 'research.recommendation.certainty.low',
    mixed: 'research.recommendation.certainty.mixed',
    high: 'research.recommendation.certainty.high',
  } as const

  const next = findings.find(claim => claim.support === 'SUPPORTED')
    ?? findings.find(claim => claim.support === 'PARTIAL')
    ?? findings[0]

  return <section className="run-recommendation space-y-4" aria-label={t('research.recommendation.title')} data-recommendation="true">
    <div className="space-y-1">
      <p className="text-12 font-semibold uppercase tracking-[0.08em] text-ink-2">{t('research.recommendation.title')}</p>
      <p className="run-editorial text-24">{next ? t('research.recommendation.action') : t('research.recommendation.actionNone')}</p>
    </div>
    <dl className="grid gap-3 sm:grid-cols-3">
      <div className="space-y-1">
        <dt className="text-12 text-ink-2">{t('research.recommendation.certainty')}</dt>
        <dd className="text-14 font-semibold">{t(certaintyKeys[certainty])}</dd>
      </div>
      <div className="space-y-1">
        <dt className="text-12 text-ink-2">{t('research.recommendation.support')}</dt>
        <dd className="text-14 font-semibold">
          <bdi className="tabular-nums">{supported}</bdi> / <bdi className="tabular-nums">{findings.length}</bdi>
        </dd>
      </div>
      <div className="space-y-1">
        <dt className="text-12 text-ink-2">{t('research.recommendation.wouldChange')}</dt>
        <dd className="text-14 font-semibold">
          <bdi className="tabular-nums">{validationCount}</bdi> {t('research.recommendation.checks')}
        </dd>
      </div>
    </dl>
    <ul className="flex flex-wrap gap-2 text-12 text-ink-2">
      <li><bdi className="tabular-nums">{cited}</bdi> {t('research.recommendation.fromSources')}</li>
      <li><bdi className="tabular-nums">{synthetic}</bdi> {t('research.recommendation.fromSimulation')}</li>
      <li><bdi className="tabular-nums">{assumptions}</bdi> {t('research.recommendation.fromAssumptions')}</li>
      {partial > 0 && <li><bdi className="tabular-nums">{partial}</bdi> {t('research.recommendation.partial')}</li>}
      {contradicted > 0 && <li><bdi className="tabular-nums">{contradicted}</bdi> {t('research.recommendation.contradicted')}</li>}
    </ul>
    <p className="text-12 text-ink-2">{t('research.recommendation.limit')}</p>
  </section>
}
