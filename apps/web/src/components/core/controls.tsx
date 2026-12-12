import * as DropdownMenu from '@radix-ui/react-dropdown-menu'
import * as TabsPrimitive from '@radix-ui/react-tabs'
import { Check, ChevronDown, Filter } from 'lucide-react'
import { useEffect, useId, useState, type ReactNode } from 'react'
import type { ZodIssue, ZodType } from 'zod'
import { useI18n } from '../../hooks'
import { cn } from '../../lib'
import { Button } from '../ui'

export type TabItem = { value: string; label: string; content: ReactNode }

export function Tabs({
  label,
  tabs,
  defaultValue,
  value,
  onValueChange,
}: {
  label: string
  tabs: TabItem[]
  defaultValue?: string
  value?: string
  onValueChange?: (value: string) => void
}) {
  return (
    <TabsPrimitive.Root value={value} defaultValue={defaultValue ?? tabs[0]?.value ?? ''} onValueChange={onValueChange} aria-label={label} className="space-y-4">
      <TabsPrimitive.List className="flex flex-wrap gap-1 border-b border-border" aria-label={label}>
        {tabs.map(tab => (
          <TabsPrimitive.Trigger
            key={tab.value}
            value={tab.value}
            className="inline-flex min-h-11 items-center border-b-2 border-transparent px-3 text-14 font-semibold text-ink-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink data-[state=active]:border-ink data-[state=active]:text-ink"
          >
            {tab.label}
          </TabsPrimitive.Trigger>
        ))}
      </TabsPrimitive.List>
      {tabs.map(tab => <TabsPrimitive.Content key={tab.value} value={tab.value} className="focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink">{tab.content}</TabsPrimitive.Content>)}
    </TabsPrimitive.Root>
  )
}

export type ActionMenuItem = { value: string; label: string; disabled?: boolean; destructive?: boolean }

export function ActionMenu({
  label,
  items,
  onAction,
}: {
  label: string
  items: ActionMenuItem[]
  onAction: (value: string) => void
}) {
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <Button variant="secondary" aria-label={label}>
          {label}<ChevronDown size={16} strokeWidth={1.5} className="ml-2" aria-hidden="true" />
        </Button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={4} className="z-50 min-w-48 rounded-6 border border-border bg-surface p-1 text-ink shadow-[0_12px_32px_rgba(27,26,23,0.12)]">
          {items.map(item => (
            <DropdownMenu.Item
              key={item.value}
              disabled={item.disabled}
              onSelect={() => onAction(item.value)}
              className={cn(
                'flex min-h-11 cursor-pointer items-center rounded-6 px-3 text-14 outline-none data-[highlighted]:bg-surface-2 data-[disabled]:pointer-events-none data-[disabled]:opacity-50',
                item.destructive && 'text-alarm',
              )}
            >
              {item.label}
            </DropdownMenu.Item>
          ))}
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

export type FilterOption = { value: string; label: string; disabled?: boolean }

export function FilterMenu({
  label,
  options,
  selectedValues,
  onSelectionChange,
}: {
  label: string
  options: FilterOption[]
  selectedValues: string[]
  onSelectionChange: (values: string[]) => void
}) {
  const { t, language } = useI18n()
  const number = new Intl.NumberFormat(language)
  function update(value: string, checked: boolean) {
    const next = new Set(selectedValues)
    if (checked) next.add(value)
    else next.delete(value)
    onSelectionChange([...next])
  }
  return (
    <DropdownMenu.Root>
      <DropdownMenu.Trigger asChild>
        <Button variant="secondary" aria-label={`${label}${selectedValues.length ? `, ${t('core.filters.selected')} ${number.format(selectedValues.length)}` : ''}`}>
          <Filter size={16} strokeWidth={1.5} className="mr-2" aria-hidden="true" />
          {label}
          {selectedValues.length > 0 && <span className="ml-2 tabular-nums">({number.format(selectedValues.length)})</span>}
        </Button>
      </DropdownMenu.Trigger>
      <DropdownMenu.Portal>
        <DropdownMenu.Content align="start" sideOffset={4} className="z-50 min-w-48 rounded-6 border border-border bg-surface p-1 text-ink shadow-[0_12px_32px_rgba(27,26,23,0.12)]">
          {options.map(option => (
            <DropdownMenu.CheckboxItem
              key={option.value}
              checked={selectedValues.includes(option.value)}
              disabled={option.disabled}
              onCheckedChange={checked => update(option.value, checked)}
              onSelect={event => event.preventDefault()}
              className="flex min-h-11 cursor-pointer items-center gap-2 rounded-6 px-3 text-14 outline-none data-[highlighted]:bg-surface-2 data-[disabled]:pointer-events-none data-[disabled]:opacity-50"
            >
              <span className="flex h-4 w-4 items-center justify-center rounded-1 border border-border" aria-hidden="true">
                <DropdownMenu.ItemIndicator><Check size={14} strokeWidth={1.5} /></DropdownMenu.ItemIndicator>
              </span>
              {option.label}
            </DropdownMenu.CheckboxItem>
          ))}
          <DropdownMenu.Separator className="my-1 border-t border-border" />
          <DropdownMenu.Item
            onSelect={() => onSelectionChange([])}
            className="flex min-h-11 cursor-pointer items-center rounded-6 px-3 text-14 text-ink-2 outline-none data-[highlighted]:bg-surface-2"
          >
            {t('core.filters.clear')}
          </DropdownMenu.Item>
        </DropdownMenu.Content>
      </DropdownMenu.Portal>
    </DropdownMenu.Root>
  )
}

export function ValidatedField({
  id,
  label,
  value,
  onChange,
  schema,
  description,
  disabled,
  required,
  multiline,
  rows = 3,
  validateOnMount = false,
  formatIssue,
  onValidationChange,
}: {
  id?: string
  label: string
  value: string
  onChange: (value: string) => void
  schema: ZodType<string>
  description?: string
  disabled?: boolean
  required?: boolean
  multiline?: boolean
  rows?: number
  validateOnMount?: boolean
  formatIssue?: (issue: ZodIssue) => string
  onValidationChange?: (error: string | undefined) => void
}) {
  const generatedId = useId()
  const fieldId = id ?? generatedId
  const descriptionId = `${fieldId}-description`
  const errorId = `${fieldId}-error`
  const [touched, setTouched] = useState(validateOnMount)
  const result = schema.safeParse(value)
  const issue = result.success ? undefined : result.error.issues[0]
  const error = touched && issue ? (formatIssue?.(issue) ?? issue.message) : undefined
  const describedBy = [description ? descriptionId : undefined, error ? errorId : undefined].filter(Boolean).join(' ') || undefined

  useEffect(() => {
    if (touched) onValidationChange?.(error)
  }, [error, onValidationChange, touched])

  const classes = 'block min-h-11 w-full rounded-6 border border-border bg-surface px-3 py-2 text-14 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink disabled:opacity-50'
  return (
    <div className="space-y-1">
      <label htmlFor={fieldId} className="block text-14 font-semibold">{label}{required && <span aria-hidden="true"> *</span>}</label>
      {multiline ? (
        <textarea
          id={fieldId}
          className={cn(classes, 'min-h-24 resize-y')}
          value={value}
          rows={rows}
          disabled={disabled}
          required={required}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          onChange={event => onChange(event.currentTarget.value)}
          onBlur={() => setTouched(true)}
        />
      ) : (
        <input
          id={fieldId}
          className={classes}
          value={value}
          disabled={disabled}
          required={required}
          aria-invalid={Boolean(error)}
          aria-describedby={describedBy}
          onChange={event => onChange(event.currentTarget.value)}
          onBlur={() => setTouched(true)}
        />
      )}
      {description && <p id={descriptionId} className="text-12 text-ink-2">{description}</p>}
      {error && <p id={errorId} role="alert" className="text-12 font-semibold text-alarm">{error}</p>}
    </div>
  )
}
