import type { ClaimDetail } from '../../api/contract'
import { ClaimStamp } from './claims'

/**
 * MarginStamps renders the Claim Stamps for a claim in the margin of the
 * reading column. The margin is a real element in the layout, not a tooltip,
 * so the stamp text is always readable and always present in the DOM.
 *
 * The interval chart lives in ./interval-chart, which is loaded on demand.
 * Keeping it out of this module stops the charting library from joining the
 * eager chunk of every route that shows a claim.
 */
export function MarginStamps({ claim }: { claim: ClaimDetail }) {
  return <div className="run-claim-margin flex flex-wrap gap-2" data-margin-stamps="true">
    <ClaimStamp claim={claim} />
  </div>
}
