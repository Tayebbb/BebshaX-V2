import { AlertTriangle, CircleCheck, CircleDot } from 'lucide-react'
import type { ClaimDetail } from '../api/contract'
import { useI18n } from '../hooks'
import { Chip } from './ui'

/**
 * ClaimStampBadge is the Dialog-free variant of ClaimStamp.
 *
 * The landing page shows a static sample claim, so it needs the badge and its
 * label but not the interactive detail dialog. Keeping the dialog out of this
 * module stops the marketing route from pulling Radix Dialog (and its second
 * copy of react-dom) onto the public critical path.
 */
export function ClaimStampBadge({
  claim,
  className = '',
}: {
  claim: ClaimDetail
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
  const StampIcon = claim.type === 'EVIDENCE' ? CircleCheck : claim.type === 'SYNTHETIC' ? CircleDot : AlertTriangle
  return (
    <span className={`claim-stamp flex flex-wrap items-center gap-2 ${className}`}>
      <Chip tone={tone}>
        <span className="inline-flex items-center gap-1">
          <StampIcon size={14} strokeWidth={1.5} aria-hidden="true" />
          {t(labelKey)}
        </span>
      </Chip>
    </span>
  )
}
