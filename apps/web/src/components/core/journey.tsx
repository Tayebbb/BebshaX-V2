import { Check } from 'lucide-react'
import type { ReactNode } from 'react'
import { useI18n } from '../../hooks'
import { cn } from '../../lib'
import { journeyStages, type JourneyStage } from './journey-stages'

const stageKeys = {
  frame: 'journey.frame',
  approve: 'journey.approve',
  sources: 'journey.sources',
  brief: 'journey.brief',
} as const

export function JourneyTracker({
  current,
  className,
}: {
  current: JourneyStage
  className?: string
}) {
  const { t } = useI18n()
  const index = journeyStages.indexOf(current)
  return (
    <nav className={cn('journey-tracker', className)} aria-label={t('journey.label')}>
      <ol className="journey-tracker-steps">
        {journeyStages.map((stage, position) => {
          const state = position < index ? 'done' : position === index ? 'current' : 'upcoming'
          return (
            <li className="journey-tracker-step" data-state={state} key={stage}>
              <span className="journey-tracker-marker" aria-hidden="true">
                {state === 'done' ? <Check size={13} strokeWidth={2.25} /> : position + 1}
              </span>
              <span className="journey-tracker-label">
                <span className="sr-only">{t('journey.step')} {position + 1}: </span>
                {t(stageKeys[stage])}
              </span>
              <span className="sr-only">
                {state === 'done' ? ` — ${t('journey.done')}` : state === 'current' ? ` — ${t('journey.current')}` : ` — ${t('journey.upcoming')}`}
              </span>
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

// The NextStepBar is pinned to the bottom of a decision screen and names the one
// action the founder should take next. It is deliberately not a row of buttons:
// the bar carries a single primary action plus the stage it belongs to.
const nextStepKeys = {
  frame: { title: 'nextStep.frame', help: 'nextStep.frameHelp' },
  approve: { title: 'nextStep.approve', help: 'nextStep.approveHelp' },
  sources: { title: 'nextStep.sources', help: 'nextStep.sourcesHelp' },
  brief: { title: 'nextStep.brief', help: 'nextStep.briefHelp' },
  complete: { title: 'nextStep.complete', help: 'nextStep.completeHelp' },
} as const

export type NextStepKind = keyof typeof nextStepKeys

export function NextStepBar({
  kind,
  action,
  className,
}: {
  kind: NextStepKind
  action?: ReactNode
  className?: string
}) {
  const { t } = useI18n()
  const copy = nextStepKeys[kind]
  return (
    <aside
      className={cn('next-step-bar', className)}
      aria-label={t('nextStep.label')}
      data-next-step={kind}
    >
      <div className="next-step-bar-inner">
        <div className="next-step-bar-copy">
          <p className="next-step-bar-label">{t('nextStep.label')}</p>
          <p className="next-step-bar-title">{t(copy.title)}</p>
          <p className="next-step-bar-help">{t(copy.help)}</p>
        </div>
        {action && <div className="next-step-bar-action">{action}</div>}
      </div>
    </aside>
  )
}
