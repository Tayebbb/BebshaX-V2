import { useOutletContext } from 'react-router-dom'
import { resourceId, type Claim, type Run } from '../api/contract'
import { apiError } from '../api/errors'
import type { useRunProgress } from '../api/progress'

export const runCard = 'study-card min-w-0 rounded-[14px] border border-border bg-surface p-4 sm:p-6'
export const reading = 'mx-auto w-full max-w-720'
export const runIdSchema = resourceId('run')
export const missing = () => apiError('NOT_FOUND', 'Run record unavailable.')
export const unlinked = () => apiError('NOT_FOUND', 'Record is unavailable in this Run.')

export type RunContext = ReturnType<typeof useRunProgress> & {
  record: Run; view: NonNullable<ReturnType<typeof useRunProgress>['view']>; replay: boolean; play: () => void
}

export const useRunRecord = () => useOutletContext<RunContext>()

export function isFinding(claim: Claim) {
  return claim.type !== 'OTHER' && (claim.support === 'SUPPORTED' || claim.support === 'PARTIAL')
}

export function safeLink(value?: string) {
  if (!value) return undefined
  try {
    const url = new URL(value)
    if ((url.protocol === 'https:' || url.protocol === 'http:') && !url.username && !url.password && !url.hostname.endsWith('.test')) return url.href
  } catch {
    return undefined
  }
}
