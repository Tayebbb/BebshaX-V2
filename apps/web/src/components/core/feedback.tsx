import { AlertCircle, Check, Inbox, ShieldAlert } from 'lucide-react'
import { Suspense, cloneElement, lazy, useEffect, useRef, useState, type ReactElement, type ReactNode } from 'react'
import { asAppError } from '../../api/errors'
import { useI18n } from '../../hooks'
import { cn } from '../../lib'
import { Button } from '../ui'

// The Radix dialog is loaded the first time a dialog is opened. It brings a
// sizeable tree of vendor code with it, and a page that only renders a
// dialog trigger should not pay for that before it paints. The landing page
// shows a claim stamp, which carries a trigger, and the Radix tree was about
// seventy kilobytes of the landing page's critical path.
const DialogRoot = lazy(() => import('./dialog-root').then(module => ({ default: module.DialogRoot })))

export function Dialog({
  trigger,
  title,
  description,
  children,
}: {
  trigger: ReactElement
  title: string
  description?: string
  children: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const triggerRef = useRef<HTMLElement | null>(null)
  const wasOpen = useRef(false)
  // The trigger keeps its own element type, so it stays a real button with
  // the keyboard behaviour that comes with it.
  const triggerWithHandler = cloneElement(trigger, {
    ref: (node: HTMLElement | null) => {
      triggerRef.current = node
    },
    onClick: (event: MouseEvent) => {
      ;(trigger.props as { onClick?: (event: MouseEvent) => void }).onClick?.(event)
      setOpen(true)
    },
  } as Partial<typeof trigger.props>)
  // The dialog lives outside the trigger's subtree, so the browser does not
  // return the focus to the trigger when it closes. Returning it by hand
  // keeps the keyboard flow the same as any other dialog.
  useEffect(() => {
    if (wasOpen.current && !open) triggerRef.current?.focus()
    wasOpen.current = open
  }, [open])
  return (
    <>
      {triggerWithHandler}
      {open && (
        <Suspense fallback={null}>
          <DialogRoot open onOpenChange={setOpen} title={title} description={description}>
            {children}
          </DialogRoot>
        </Suspense>
      )}
    </>
  )
}

export function EmptyState({
  title,
  description,
  action,
  icon,
  className,
}: {
  title: string
  description: string
  action?: ReactNode
  icon?: ReactNode
  className?: string
}) {
  return (
    <section className={cn('space-y-3 border-y border-border py-5', className)}>
      <div className="flex items-start gap-3">
        <span className="mt-1 text-ink-2">{icon ?? <Inbox size={20} strokeWidth={1.5} aria-hidden="true" />}</span>
        <div className="space-y-1">
          <h2 className="text-16 font-semibold">{title}</h2>
          <p className="text-14 text-ink-2">{description}</p>
        </div>
      </div>
      {action}
    </section>
  )
}

export function ErrorState({
  error,
  retry,
  retryLabel,
}: {
  error: unknown
  retry?: () => void
  retryLabel?: 'action.retry' | 'action.reconnect'
}) {
  const { t } = useI18n()
  const normalized = asAppError(error)
  return (
    <section role="alert" className="space-y-2 rounded-6 border border-alarm/30 bg-surface px-4 py-3">
      <div className="flex items-start gap-2">
        <AlertCircle size={18} strokeWidth={1.5} className="mt-0.5 shrink-0 text-alarm" aria-hidden="true" />
        <p className="text-14 font-semibold text-alarm">{t(`error.${normalized.code}`)}</p>
      </div>
      {normalized.requestId && (
        <p className="break-all text-12 text-ink-2">
          {t('error.requestId')} <bdi className="font-mono">{normalized.requestId}</bdi>
        </p>
      )}
      {retry && <Button variant="secondary" onClick={retry}>{t(retryLabel ?? 'action.retry')}</Button>}
    </section>
  )
}

export function SuccessState({ message, className }: { message: string; className?: string }) {
  return (
    <p role="status" className={cn('flex items-start gap-2 border-y border-border py-3 text-14 text-ink', className)}>
      <Check size={18} strokeWidth={1.5} className="mt-0.5 shrink-0 text-evidence" aria-hidden="true" />
      {message}
    </p>
  )
}

export function PermissionState({
  title,
  description,
  action,
  className,
}: {
  title: string
  description: string
  action?: ReactNode
  className?: string
}) {
  return (
    <section role="alert" className={cn('space-y-3 rounded-6 border border-alarm/30 bg-surface px-4 py-3', className)}>
      <div className="flex items-start gap-2">
        <ShieldAlert size={18} strokeWidth={1.5} className="mt-0.5 shrink-0 text-alarm" aria-hidden="true" />
        <div className="space-y-1">
          <h2 className="text-14 font-semibold">{title}</h2>
          <p className="text-14 text-ink-2">{description}</p>
        </div>
      </div>
      {action}
    </section>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div aria-hidden="true" className={cn('ledger-skeleton rounded-lg bg-surface-2', className)} />
}

export function TextSkeleton({ lines = 3, className }: { lines?: number; className?: string }) {
  return (
    <div aria-hidden="true" className={cn('space-y-2', className)}>
      {Array.from({ length: Math.max(0, lines) }, (_, index) => (
        <Skeleton key={index} className={cn('h-4', index === lines - 1 ? 'w-2/3' : 'w-full')} />
      ))}
    </div>
  )
}

export function StudyListSkeleton() {
  const { t } = useI18n()
  return (
    <div role="status" className="divide-y divide-border rounded-[14px] border border-border bg-surface p-4 sm:p-6" aria-label={t('studies.loading')}>
      {[0, 1, 2].map(row => (
        <div key={row} aria-hidden="true" className="grid gap-4 px-4 py-4 sm:p-5 lg:grid-cols-[minmax(0,1fr)_minmax(175px,0.32fr)_auto]">
          <TextSkeleton lines={3} />
          <Skeleton className="h-6 w-24 rounded-full" />
          <Skeleton className="h-11 w-28 rounded-full" />
        </div>
      ))}
    </div>
  )
}

export function RunTimelineSkeleton() {
  const { t } = useI18n()
  return (
    <div role="status" className="divide-y divide-border" aria-label={t('run.loading')}>
      {[0, 1, 2].map(row => (
        <div key={row} className="flex items-center justify-between gap-4 py-3">
          <Skeleton className="h-4 w-2/3" />
          <Skeleton className="h-4 w-20" />
        </div>
      ))}
    </div>
  )
}
