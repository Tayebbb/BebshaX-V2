import { AlertTriangle, BookOpen, CircleCheck, CircleDot, CircleX, Clock3, LoaderCircle, ShieldAlert, type LucideIcon } from 'lucide-react'
import type { ClaimDetail, Interval, ResolvedCitation, RunStatus } from '../../api/contract'
import { useI18n } from '../../hooks'
import { useSession } from '../../session/context'
import { Chip } from '../ui'
import { Dialog } from './feedback'

export type AssumptionOrigin = {
  kind: 'SUPPLIED' | 'INFERRED'
  detail: string
}

export function IntervalDisplay({
  interval,
  label,
  className = '',
}: {
  interval: Interval
  label?: string
  className?: string
}) {
  const { t, language } = useI18n()
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: 2 })
  const percent = new Intl.NumberFormat(language, { style: 'percent', maximumFractionDigits: 0 })
  if (interval.lo > interval.hi) {
    return <p role="alert" className={`text-14 font-semibold text-alarm ${className}`}>{t('core.interval.invalid')}</p>
  }
  return (
    <figure className={`space-y-1 ${className}`}>
      <figcaption className="text-12 text-ink-2">
        {label ?? t('core.interval.label')} · {percent.format(interval.level)} {t('core.interval.confidence')}
      </figcaption>
      <p className="font-mono text-16 font-semibold tabular-nums" data-numeric="true">
        {number.format(interval.lo)}–{number.format(interval.hi)}
      </p>
      <p className="text-12 text-ink-2">
        {t('core.interval.mean')}: <span className="font-mono tabular-nums" data-numeric="true">{number.format(interval.mean)}</span>
      </p>
    </figure>
  )
}

function CitationDetail({ citation }: { citation: ResolvedCitation }) {
  const { t, language } = useI18n()
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: 2 })
  if (!citation.target) {
    return (
      <p role="status" className="text-14 text-ink-2">
        {t('core.citation.missing')} <bdi className="font-mono">{citation.target_id}</bdi>
      </p>
    )
  }

  if (citation.target_kind === 'CHUNK') {
    const target = citation.target
    const start = citation.char_start ?? target.char_start
    const end = citation.char_end ?? target.char_end
    return (
      <div className="space-y-2">
        <dl className="grid gap-x-3 gap-y-1 text-12 sm:grid-cols-[auto_1fr]">
          <dt className="text-ink-2">{t('core.citation.source')}</dt>
          <dd className="break-all font-mono">{target.source_id}</dd>
          <dt className="text-ink-2">{t('core.citation.range')}</dt>
          <dd className="font-mono tabular-nums" data-numeric="true">{number.format(start)}–{number.format(end)}</dd>
        </dl>
        <blockquote className="border-y border-border py-3 text-14">
          {citation.quote ?? target.text}
        </blockquote>
      </div>
    )
  }

  if (citation.target_kind === 'PANEL_STAT') {
    const stat = citation.target
    if (stat.kind === 'CI' || stat.kind === 'DELTA') {
      return <IntervalDisplay interval={stat.value} label={t('core.citation.panelStat')} />
    }
    if (stat.kind === 'DIST') {
      return (
        <dl className="grid gap-x-3 gap-y-1 text-14 sm:grid-cols-[1fr_auto]">
          {Object.entries(stat.value.counts).map(([name, count]) => (
            <div key={name} className="contents">
              <dt>{name}</dt>
              <dd className="font-mono tabular-nums" data-numeric="true">{number.format(count)}</dd>
            </div>
          ))}
        </dl>
      )
    }
    return (
      <p className="text-14">
        {t('core.citation.diversity')}: <span className="font-mono tabular-nums" data-numeric="true">{number.format(stat.value.entropy_norm)}</span>
        {stat.value.warn && <span className="ml-2 text-alarm">{t('core.citation.diversityWarning')}</span>}
      </p>
    )
  }

  const response = citation.target
  const answer = response.answer
  return (
    <div className="space-y-2">
      <dl className="grid gap-x-3 gap-y-1 text-12 sm:grid-cols-[auto_1fr]">
        <dt className="text-ink-2">{t('core.citation.persona')}</dt>
        <dd className="break-all font-mono">{response.persona_id}</dd>
        <dt className="text-ink-2">{t('core.citation.question')}</dt>
        <dd className="break-all font-mono">{response.question_id}</dd>
      </dl>
      {answer ? (
        <div className="space-y-2 border-y border-border py-3 text-14">
          {answer.likert != null && <p>{t('core.citation.answer')}: <span className="font-mono tabular-nums" data-numeric="true">{number.format(answer.likert)}</span></p>}
          {answer.choice && <p>{t('core.citation.answer')}: {answer.choice}</p>}
          {answer.text && <blockquote>{answer.text}</blockquote>}
          {answer.rationale_short && <p className="text-ink-2">{answer.rationale_short}</p>}
        </div>
      ) : <p className="text-14 text-ink-2">{t('core.citation.responseUnavailable')}</p>}
      <p className="text-12 text-synthetic">{t('core.citation.syntheticDisclosure')}</p>
    </div>
  )
}

export function CitationViewer({ citation, label, primary = false }: { citation: ResolvedCitation; label?: string; primary?: boolean }) {
  const { t } = useI18n()
  const kindLabel = citation.target_kind === 'CHUNK'
    ? t('core.citation.chunk')
    : citation.target_kind === 'PANEL_STAT'
      ? t('core.citation.panelStat')
      : t('core.citation.response')
  return (
    <Dialog
      trigger={(
        <button type="button" className={`ledger-control inline-flex min-h-11 items-center gap-2 rounded-full border border-border px-4 text-14 font-semibold ${primary ? 'study-primary' : 'bg-surface text-ink'}`}>
          <BookOpen size={16} strokeWidth={1.5} aria-hidden="true" />
          {label ?? t('core.citation.open')}
        </button>
      )}
      title={t('core.citation.title')}
      description={`${t('core.citation.kind')}: ${kindLabel}`}
    >
      <CitationDetail citation={citation} />
    </Dialog>
  )
}

export function ClaimStamp({
  claim,
  assumptionOrigin,
  alarmReason,
  className = '',
}: {
  claim: ClaimDetail
  assumptionOrigin?: AssumptionOrigin
  alarmReason?: string
  className?: string
}) {
  const { t } = useI18n()
  const labelKey = claim.type === 'EVIDENCE'
    ? 'claim.evidence'
    : claim.type === 'SYNTHETIC'
      ? 'claim.synthetic'
      : claim.type === 'ASSUMPTION'
        ? 'claim.assumption'
        : 'run.other'
  const tone = claim.type === 'EVIDENCE' ? 'evidence' : claim.type === 'SYNTHETIC' ? 'synthetic' : 'assumption'
  const supportAlarm = claim.support === 'UNSUPPORTED'
    ? t('core.claim.alarm.unsupported')
    : claim.support === 'CONTRADICTED'
      ? t('core.claim.alarm.contradicted')
      : undefined
  const alarm = alarmReason ?? supportAlarm
  const StampIcon = claim.type === 'EVIDENCE' ? CircleCheck : claim.type === 'SYNTHETIC' ? CircleDot : AlertTriangle
  return (
    <aside className={`claim-stamp flex flex-wrap items-center gap-2 ${className}`}>
      <Chip tone={tone}>
        <span className="inline-flex items-center gap-1">
          <StampIcon size={14} strokeWidth={1.5} aria-hidden="true" />
          {t(labelKey)}
        </span>
      </Chip>
      <Dialog
        trigger={(
          <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-6 border border-border bg-surface px-3 text-14 font-semibold text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink">
            {t('core.claim.detail')}
          </button>
        )}
        title={`${t(labelKey)} · ${t('core.claim.detail')}`}
        description={claim.text}
      >
        <div className="space-y-4">
          {claim.type === 'SYNTHETIC' && <p className="text-14 text-synthetic">{t('core.claim.syntheticDisclosure')}</p>}
          {claim.type === 'ASSUMPTION' && (
            <p className="text-14">
              <span className="font-semibold">{t('core.claim.origin')}:</span>{' '}
              {assumptionOrigin
                ? `${t(assumptionOrigin.kind === 'SUPPLIED' ? 'core.claim.supplied' : 'core.claim.inferred')} — ${assumptionOrigin.detail}`
                : t('core.claim.originMissing')}
            </p>
          )}
          {alarm && (
            <p role="alert" className="flex items-start gap-2 border-y border-alarm/30 py-3 text-14 text-alarm">
              <ShieldAlert size={18} strokeWidth={1.5} className="mt-0.5 shrink-0" aria-hidden="true" />
              {alarm}
            </p>
          )}
          <section className="space-y-2">
            <h3 className="text-14 font-semibold">{t('core.claim.citations')}</h3>
            {claim.citations.length ? (
              <ol className="space-y-4">
                {claim.citations.map(citation => (
                  <li key={citation.id} className="space-y-2 border-t border-border pt-3">
                    <p className="text-12 text-ink-2">{t('core.citation.kind')}: {citation.target_kind === 'CHUNK' ? t('core.citation.chunk') : citation.target_kind === 'PANEL_STAT' ? t('core.citation.panelStat') : t('core.citation.response')}</p>
                    <CitationDetail citation={citation} />
                  </li>
                ))}
              </ol>
            ) : <p className="text-14 text-ink-2">{t('core.claim.noCitations')}</p>}
          </section>
        </div>
      </Dialog>
      {alarm && (
        <Dialog
          trigger={(
            <button type="button" className="inline-flex min-h-11 items-center gap-2 rounded-6 border border-alarm/30 bg-alarm/12 px-3 text-14 font-semibold text-alarm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink">
              <ShieldAlert size={16} strokeWidth={1.5} aria-hidden="true" />
              {t('claim.alarm')}
            </button>
          )}
          title={t('claim.alarm')}
          description={alarm}
        >
          <p className="text-14">{alarm}</p>
          {claim.citations.length > 0 && (
            <ul className="mt-4 space-y-3">
              {claim.citations.map(citation => (
                <li key={citation.id} className="border-t border-border pt-3">
                  <p className="mb-2 text-12 text-ink-2">{t('core.citation.kind')}: {citation.target_kind === 'CHUNK' ? t('core.citation.chunk') : citation.target_kind === 'PANEL_STAT' ? t('core.citation.panelStat') : t('core.citation.response')}</p>
                  <CitationDetail citation={citation} />
                </li>
              ))}
            </ul>
          )}
        </Dialog>
      )}
    </aside>
  )
}

export function RunLifecycleBadge({ status, className = '' }: { status: RunStatus | 'OTHER'; className?: string }) {
  const { t } = useI18n()
  const failed = status.startsWith('FAILED_') || status === 'BUDGET_EXCEEDED'
  const tone = status === 'PUBLISHED' ? 'evidence' : failed ? 'alarm' : 'assumption'
  const StatusIcon: LucideIcon =
    status === 'PUBLISHED' ? CircleCheck
      : failed ? CircleX
        : status === 'RUNNING' || status === 'VERIFYING' ? LoaderCircle
          : status === 'QUEUED' || status === 'AWAITING_APPROVAL' ? Clock3
            : CircleDot
  return (
    <Chip tone={tone} className={className}>
      <span className="inline-flex items-center gap-1">
        <StatusIcon size={14} strokeWidth={1.5} aria-hidden="true" />
        {t(`status.${status}`)}
      </span>
    </Chip>
  )
}

export function PrototypeDataLabel({ className }: { className?: string }) {
  const session = useSession()
  const { t } = useI18n()
  if (session.mode !== 'mock') return null
  return <Chip tone="synthetic" className={className}>{t('prototype.label')}</Chip>
}
