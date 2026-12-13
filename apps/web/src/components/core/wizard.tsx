import * as DialogPrimitive from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { useI18n } from '../../hooks'
import { cn } from '../../lib'
import { Button } from '../ui'

/**
 * WizardShell is the frame every question asks the user. It renders one question
 * per step, a labelled step indicator, and the Back / Reset / Close / Continue
 * controls. The caller owns the step index and the answer state, so the same
 * shell serves both the modal wizard and the full-page route.
 */
export function WizardShell({
  title,
  description,
  step,
  total,
  stepTitle,
  stepHelp,
  onBack,
  onReset,
  onClose,
  backLabel,
  resetLabel,
  closeLabel,
  continueLabel,
  continueDisabled,
  onContinue,
  children,
  footer,
  className,
}: {
  title: string
  description?: string
  step: number
  total: number
  stepTitle?: string
  stepHelp?: string
  onBack?: () => void
  onReset?: () => void
  onClose: () => void
  backLabel: string
  resetLabel: string
  closeLabel: string
  continueLabel: string
  continueDisabled?: boolean
  onContinue: () => void
  children: ReactNode
  footer?: ReactNode
  className?: string
}) {
  const { t } = useI18n()
  const titleId = useId()
  const descriptionId = useId()
  return (
    <section
      className={cn('wizard-shell', className)}
      aria-labelledby={titleId}
      aria-describedby={description ? descriptionId : undefined}
      data-wizard-step={step}
    >
      <header className="wizard-shell-header">
        <div className="min-w-0 space-y-1">
          <p className="wizard-shell-title" id={titleId}>{title}</p>
          {description && <p className="wizard-shell-description" id={descriptionId}>{description}</p>}
        </div>
        <Button variant="ghost" className="w-11 px-0" aria-label={closeLabel} onClick={onClose}>
          <X size={18} strokeWidth={1.5} aria-hidden="true" />
        </Button>
      </header>

      <div className="wizard-shell-progress">
        <p className="wizard-shell-step-indicator">
          {t('wizard.stepOf').replace('{current}', String(step)).replace('{total}', String(total))}
        </p>
        <ol className="wizard-shell-steps" aria-hidden="true">
          {Array.from({ length: total }, (_, index) => (
            <li
              className="wizard-shell-step"
              data-state={index + 1 < step ? 'done' : index + 1 === step ? 'current' : 'upcoming'}
              key={index}
            >
              <span className="wizard-shell-step-bar" />
            </li>
          ))}
        </ol>
      </div>

      <div className="wizard-shell-body">
        {stepTitle && <h2 className="wizard-shell-step-title">{stepTitle}</h2>}
        {stepHelp && <p className="wizard-shell-step-help">{stepHelp}</p>}
        {children}
      </div>

      <footer className="wizard-shell-footer">
        <div className="flex flex-wrap gap-2">
          {onBack && (
            <Button variant="secondary" onClick={onBack} disabled={step === 1}>
              {backLabel}
            </Button>
          )}
          {onReset && (
            <Button variant="ghost" onClick={onReset}>
              {resetLabel}
            </Button>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          {footer}
          <Button variant="primary" onClick={onContinue} disabled={continueDisabled}>
            {continueLabel}
          </Button>
        </div>
      </footer>
    </section>
  )
}

/**
 * WizardDialog wraps WizardShell in a modal that becomes a full-screen sheet on
 * small viewports. Answers live with the caller, so closing the dialog never
 * loses the work.
 */
export function WizardDialog({
  open,
  onOpenChange,
  title,
  children,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  children: ReactNode
}) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-ink/35" />
        <DialogPrimitive.Content
          className="fixed inset-x-0 bottom-0 z-50 max-h-[92svh] overflow-y-auto border-t border-border bg-surface text-ink focus:outline-none sm:inset-x-auto sm:bottom-auto sm:left-1/2 sm:top-1/2 sm:max-h-[86svh] sm:w-[calc(100vw-2rem)] sm:max-w-720 sm:-translate-x-1/2 sm:-translate-y-1/2 sm:rounded-14 sm:border"
        >
          <DialogPrimitive.Title className="sr-only">{title}</DialogPrimitive.Title>
          {children}
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  )
}
