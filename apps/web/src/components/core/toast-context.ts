import { createContext, useContext } from 'react'

export type ToastTone = 'success' | 'error' | 'info'
export type ToastInput = { tone: ToastTone; title: string; message?: string; duration?: number }
export type ToastContextValue = { toast: (input: ToastInput) => void }

export const ToastContext = createContext<ToastContextValue | null>(null)

export function useToast() {
  const value = useContext(ToastContext)
  if (!value) throw new Error('useToast must be used inside ToastProvider')
  return value
}
