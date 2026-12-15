import * as DialogPrimitive from '@radix-ui/react-dialog'
import { X } from 'lucide-react'
import type { ReactNode } from 'react'
import { useI18n } from '../../hooks'
import { Button } from '../ui'

/**
 * The Radix dialog panel.
 *
 * It lives apart from `feedback.tsx` so the Radix dialog and the packages it
 * pulls in are loaded only when a dialog is actually opened.
 */
export function DialogRoot({
  open,
  onOpenChange,
  title,
  description,
  children,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: string
  children: ReactNode
}) {
  const { t } = useI18n()
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-ink/35" />
        <DialogPrimitive.Content
          {...(!description ? { 'aria-describedby': undefined } : {})}
          className="fixed left-1/2 top-1/2 z-50 max-h-[min(85svh,48rem)] w-[calc(100vw-2rem)] max-w-720 -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-10 border border-border bg-surface p-5 text-ink focus:outline-none sm:p-6"
        >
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

export default DialogRoot
