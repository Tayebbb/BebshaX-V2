import * as DialogPrimitive from '@radix-ui/react-dialog'
import { AlertCircle, Check, Inbox, ShieldAlert, X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactElement, type ReactNode } from 'react'
import { asAppError } from '../../api/errors'
import { useI18n } from '../../hooks'
import { cn } from '../../lib'
import { Button } from '../ui'
import { ToastContext, type ToastInput } from './toast-context'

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
  const { t } = useI18n()
  return (
    <DialogPrimitive.Root>
      <DialogPrimitive.Trigger asChild>{trigger}</DialogPrimitive.Trigger>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-ink/35" />
        <DialogPrimitive.Content {...(!description ? { 'aria-describedby': undefined } : {})}
          className="fixed left-1/2 top-1/2 z-50 max-h-[min(85svh,48rem)] w-[calc(100vw-2rem)] max-w-720 -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-10 border border-border bg-surface p-5 text-ink focus:outline-none sm:p-6">
          <header className="space-y-2 border-b border-border pb-4 pr-11">
            <DialogPrimitive.Title className="font-display text-22 font-semibold">{title}</DialogPrimitive.Title>
            {description && <DialogPrimitive.Description className="text-14 text-ink-2">{description}</DialogPrimitive.Description>}
          </header>
          <div className="py-4">{children}</div>
          <DialogPrimitive.Close asChild>
            <Button variant="ghost" className="absolute right-3 top-3 w-11 px-0" aria-label={t('core.dialog.close')}>
              <X size={18} strokeWidth={1.5} aria-hidden="true" />
            </Button>
          </DialogPrimitive.Close>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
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

type ToastItem = ToastInput & { id: number }

export function ToastProvider({ children }: { children: ReactNode }) {
  const { t } = useI18n()
  const [items, setItems] = useState<ToastItem[]>([])
  const nextId = useRef(0)
  const dismiss = useCallback((id: number) => {
    setItems(current => current.filter(item => item.id !== id))
  }, [])
  const toast = useCallback((input: ToastInput) => {
    const id = ++nextId.current
    setItems(current => [...current, { ...input, id }])
  }, [])

  useEffect(() => {
    const timers = items.map(item => setTimeout(() => dismiss(item.id), item.duration ?? 6000))
    return () => timers.forEach(clearTimeout)
  }, [dismiss, items])

  return (
    <ToastContext.Provider value={{ toast }}>
      {children}
      <div className="fixed bottom-4 right-4 z-50 w-[calc(100vw-2rem)] max-w-sm space-y-2" aria-live="polite" aria-relevant="additions text">
        {items.map(item => (
          <div key={item.id} role={item.tone === 'error' ? 'alert' : 'status'} className="flex items-start justify-between gap-3 rounded-6 border border-border bg-surface p-3 text-ink">
            <div className="space-y-1">
              <p className={cn('text-14 font-semibold', item.tone === 'error' && 'text-alarm', item.tone === 'success' && 'text-evidence')}>{item.title}</p>
              {item.message && <p className="text-14 text-ink-2">{item.message}</p>}
            </div>
            <button type="button" className="inline-flex min-h-11 w-11 shrink-0 items-center justify-center rounded-6 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink" onClick={() => dismiss(item.id)} aria-label={t('core.toast.dismiss')}>
              <X size={18} strokeWidth={1.5} aria-hidden="true" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
