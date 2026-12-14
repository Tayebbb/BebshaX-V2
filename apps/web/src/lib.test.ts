import { describe, expect, it } from 'vitest'
import { cn } from './lib'

/**
 * The class merge replaced a general purpose package, so the behaviour it
 * has to keep is written down here rather than left to the implementation.
 *
 * Two rules decide every case. Within one condition and one group the later
 * class wins, because Tailwind's stylesheet would otherwise let the earlier
 * class win on the order of the rules in the CSS. Classes under different
 * conditions, or in different groups, are all kept.
 */
describe('cn', () => {
  it('joins classes without a conflict', () => {
    expect(cn('flex', 'items-center')).toBe('flex items-center')
  })

  it('keeps a caller override of a padding class', () => {
    const base = 'ledger-control inline-flex min-h-11 items-center justify-center rounded-full px-4 text-14 font-semibold'
    expect(cn(base, 'w-11 px-0')).toBe(
      'ledger-control inline-flex min-h-11 items-center justify-center rounded-full text-14 font-semibold w-11 px-0',
    )
  })

  it('keeps a conditional class beside the class it conditions', () => {
    const base = 'ledger-control inline-flex min-h-11 items-center justify-center rounded-full px-4 text-14 font-semibold'
    expect(cn(base, 'min-w-11 px-1 font-ui min-[400px]:px-3')).toBe(
      'ledger-control inline-flex min-h-11 items-center justify-center rounded-full text-14 font-semibold min-w-11 px-1 font-ui min-[400px]:px-3',
    )
  })

  it('keeps a caller override of a minimum height', () => {
    const classes = 'block min-h-11 w-full rounded-6 border border-border bg-surface px-3 py-2 text-14 text-ink'
    expect(cn(classes, 'min-h-24 resize-y')).toBe(
      'block w-full rounded-6 border border-border bg-surface px-3 py-2 text-14 text-ink min-h-24 resize-y',
    )
  })

  it('does not let a text colour displace a text size', () => {
    // `text-14` sets the font size and `text-alarm` sets the colour. They
    // are different properties, and the general purpose package used to drop
    // the size here, which left the error toast and the alarm button without
    // their intended size.
    expect(cn('text-14 font-semibold', 'text-alarm')).toBe('text-14 font-semibold text-alarm')
    expect(cn('text-14 font-semibold', 'text-evidence')).toBe('text-14 font-semibold text-evidence')
  })

  it('does not let a border colour displace a border width', () => {
    const base = 'space-y-3 border-y border-border py-5'
    expect(cn(base, 'rounded-[14px] border border-border bg-surface px-4 sm:px-5')).toBe(
      'space-y-3 py-5 rounded-[14px] border border-border bg-surface px-4 sm:px-5',
    )
  })

  it('keeps a variant class beside the base class', () => {
    const base = 'ledger-control inline-flex min-h-11 items-center justify-center rounded-full px-4 text-14 font-semibold'
    expect(cn(base, 'active:translate-y-px disabled:pointer-events-none disabled:opacity-50', 'study-primary')).toBe(
      'ledger-control inline-flex min-h-11 items-center justify-center rounded-full px-4 text-14 font-semibold active:translate-y-px disabled:pointer-events-none disabled:opacity-50 study-primary',
    )
  })

  it('resolves the conflicts that the app relies on', () => {
    expect(cn('px-4', 'px-0')).toBe('px-0')
    expect(cn('py-5', 'py-3')).toBe('py-3')
    expect(cn('space-y-3', 'space-y-2')).toBe('space-y-2')
    expect(cn('rounded-6', 'rounded-lg')).toBe('rounded-lg')
    expect(cn('min-h-11', 'min-h-24')).toBe('min-h-24')
    expect(cn('border-y', 'border')).toBe('border')
    expect(cn('text-14', 'text-16')).toBe('text-16')
    expect(cn('border-border', 'border-accent')).toBe('border-accent')
    expect(cn('w-full', 'w-2/3')).toBe('w-2/3')
    expect(cn('h-4', 'h-6')).toBe('h-6')
  })

  it('keeps classes that do not collide', () => {
    expect(cn('flex min-h-11 cursor-pointer items-center rounded-6 px-3 text-14 outline-none', 'text-alarm'))
      .toBe('flex min-h-11 cursor-pointer items-center rounded-6 px-3 text-14 outline-none text-alarm')
    expect(cn('journey-tracker', 'mb-4 h-6 w-40')).toBe('journey-tracker mb-4 h-6 w-40')
    expect(cn('next-step-bar', 'w-full')).toBe('next-step-bar w-full')
    expect(cn('wizard-shell', 'p-4')).toBe('wizard-shell p-4')
    expect(cn(undefined, 'w-full', false)).toBe('w-full')
  })
})
