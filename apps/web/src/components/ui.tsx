import { Moon, Sun } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { useI18n, useTheme } from '../hooks'
import { cn } from '../lib'

export function Button({
  className,
  variant = 'primary',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: 'primary' | 'secondary' | 'ghost'
}) {
  return (
    <button
      className={cn(
        'ledger-control inline-flex min-h-11 items-center justify-center rounded-full px-4 text-14 font-semibold',
        'active:translate-y-px disabled:pointer-events-none disabled:opacity-50',
        variant === 'primary' && 'study-primary',
        variant === 'secondary' && 'border border-border bg-transparent text-ink hover:border-ink',
        variant === 'ghost' && 'border border-transparent bg-transparent text-ink hover:bg-surface-2',
        className,
      )}
      {...props}
    />
  )
}

export function Chip({
  children,
  tone = 'assumption',
  className,
}: {
  children: ReactNode
  tone?: 'evidence' | 'synthetic' | 'assumption' | 'alarm'
  className?: string
}) {
  return (
    <span data-tone={tone}
      className={cn(
        'ledger-chip inline-flex min-h-6 max-w-full items-center rounded-full border px-3 text-12 font-semibold',
        className,
      )}
    >
      {children}
    </span>
  )
}

export function ThemeToggle() {
  const { theme, setTheme } = useTheme()
  const { t } = useI18n()
  return (
    <Button
      variant="ghost"
      className="w-11 px-0"
      aria-label={t('theme.toggle')}
      title={t('theme.toggle')}
      onClick={() => setTheme(theme === 'light' ? 'dark' : 'light')}
    >
      {theme === 'light' ? <Moon size={18} strokeWidth={1.5} /> : <Sun size={18} strokeWidth={1.5} />}
    </Button>
  )
}

export function LanguageToggle() {
  const { language, setLanguage, t } = useI18n()
  const label = t(language === 'en' ? 'language.short.en' : 'language.short.bn')
  return (
    <Button
      variant="ghost"
      className="min-w-11 px-1 font-ui min-[400px]:px-3"
      aria-label={`${label} · ${t('language.toggle')}`}
      onClick={() => setLanguage(language === 'en' ? 'bn' : 'en')}
    >
      {label}
    </Button>
  )
}

// The role switcher lives in its own module so that the Radix dropdown it
// needs does not come with `Button` and `Chip` into the landing page.
