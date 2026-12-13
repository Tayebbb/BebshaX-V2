/**
 * The decision journey: the four stages a decision moves through, and the rule
 * that maps a record status onto the stage the founder is on.
 *
 * These live outside the component file so a module can hold only components,
 * which keeps React Fast Refresh working in development.
 */

export type JourneyStage = 'frame' | 'approve' | 'sources' | 'brief'

// The four stages of a decision, in order. The current stage is derived from the
// record state, never from the route, so the tracker reads the same everywhere.
export const journeyStages: JourneyStage[] = ['frame', 'approve', 'sources', 'brief']

export function journeyStageFor(status: string): JourneyStage {
  if (status === 'PUBLISHED') return 'brief'
  if (status === 'AWAITING_APPROVAL' || status === 'PLANNING') return 'approve'
  if (status === 'QUEUED' || status === 'RUNNING' || status === 'VERIFYING') return 'sources'
  return 'frame'
}
