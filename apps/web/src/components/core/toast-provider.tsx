import { X } from 'lucide-react'
import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react'
import { useI18n } from '../../hooks'
import { cn } from '../../lib'
import { ToastContext, type ToastInput } from './toast-context'

type ToastItem = ToastInput & { id: number }

/**
 * The toast host.
 *
 * It lives apart from `feedback.tsx` because that module builds on the Radix
 * dialog. The application shell needs the toast host on every page, and
 * importing it through the shared feedback module pulled the Radix dialog
 * into the landing page's bundle.
 */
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
