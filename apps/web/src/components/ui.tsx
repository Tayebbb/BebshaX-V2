import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import * as Switch from '@radix-ui/react-switch'
import { Check, ChevronDown, Moon, Sun } from 'lucide-react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'
import { useI18n, useRole, useTheme } from '../hooks'
import type { Role } from '../contexts'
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
        'inline-flex min-h-11 items-center justify-center rounded-6 px-4 text-14 font-semibold transition-[transform,opacity,background-color,border-color] duration-150 ledger',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink focus-visible:ring-offset-2 focus-visible:ring-offset-bg',
        'active:translate-y-px disabled:pointer-events-none disabled:opacity-50',
        variant === 'primary' && 'border border-ink bg-ink text-bg hover:opacity-90',
        variant === 'secondary' && 'border border-border bg-surface text-ink hover:border-ink',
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
    <span
      className={cn(
        'inline-flex min-h-6 items-center rounded-full border px-3 text-12 font-semibold',
        tone === 'evidence' && 'border-evidence/30 bg-evidence/12 text-evidence',
        tone === 'synthetic' && 'border-synthetic/30 bg-synthetic/12 text-synthetic',
        tone === 'assumption' && 'border-assumption/30 bg-assumption/12 text-assumption',
        tone === 'alarm' && 'border-alarm/30 bg-alarm/12 text-alarm',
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
  return (
    <Button
      variant="ghost"
      className="min-w-11 px-1 font-ui min-[400px]:px-3"
      aria-label={t('language.toggle')}
      onClick={() => setLanguage(language === 'en' ? 'bn' : 'en')}
    >
      {language === 'en' ? 'EN' : 'বাং'}
    </Button>
  )
}

export function RoleSwitcher() {
  const { t } = useI18n()
  const { role, setRole } = useRole()
  const labels: Record<Role, string> = {
    visitor: t('role.visitor'),
    founder: t('role.founder'),
    judge: t('role.judge'),
  }

  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <button
          className="inline-flex min-h-11 items-center gap-1 rounded-6 border border-border bg-surface px-2 text-12 font-semibold text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink min-[400px]:gap-2 min-[400px]:px-3"
          aria-label={`${t('role.label')}: ${labels[role]}`}
        >
          {labels[role]}
          <ChevronDown size={14} strokeWidth={1.5} />
        </button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content
          align="end"
          sideOffset={8}
          className="z-50 min-w-36 rounded-6 border border-border bg-surface p-1 shadow-[0_12px_32px_rgba(27,26,23,0.12)]"
        >
          {(['visitor', 'founder', 'judge'] as Role[]).map((item) => (
            <DropdownMenu.Item
              key={item}
              className="flex min-h-11 cursor-pointer items-center justify-between rounded-6 px-3 text-14 text-ink outline-none data-[highlighted]:bg-surface-2"
              onSelect={() => setRole(item)}
            >
              {labels[item]}
              {role === item && <Check size={16} strokeWidth={1.5} />}
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

export function CompactSwitch({
  checked,
  onCheckedChange,
  label,
}: {
  checked: boolean
  onCheckedChange: (checked: boolean) => void
  label: string
}) {
  return (
    <label className="inline-flex min-h-11 items-center gap-2 text-14">
      <Switch.Root
        checked={checked}
        onCheckedChange={onCheckedChange}
        className="relative h-6 w-10 rounded-full border border-border bg-surface-2 data-[state=checked]:border-ink data-[state=checked]:bg-ink"
        aria-label={label}
      >
        <Switch.Thumb className="block h-4 w-4 translate-x-1 rounded-full bg-ink-2 transition-transform data-[state=checked]:translate-x-5 data-[state=checked]:bg-bg" />
      </Switch.Root>
      <span>{label}</span>
    </label>
  )
}
