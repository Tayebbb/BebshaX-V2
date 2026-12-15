import { clsx, type ClassValue } from 'clsx'

/**
 * The class merge used by the shared components.
 *
 * The general purpose `tailwind-merge` package resolves every Tailwind group
 * it knows about. That table is 111 kB of source, which is roughly a quarter
 * of the main bundle, and the main bundle is on the critical path of every
 * route. The classes that reach this function are a closed set, so the groups
 * that can ever collide are known, and only those are resolved here.
 *
 * The rule the package applies is kept: for two classes in the same group the
 * later one wins. Tailwind's own stylesheet decides conflicts by the order of
 * the rules in the CSS, not by the order of the classes in the attribute, so
 * without this the base class of a component would beat the caller's
 * override. `px-4` is emitted after `px-1` in the stylesheet, which is why
 * `Button` has to drop its own `px-4` when a caller passes `px-0`.
 */

/**
 * The groups that appear in a call to this function. Each entry lists the
 * classes that belong to it.
 *
 * The colour names are listed separately from the sizes because `text-14` is
 * a font size and `text-ink` is a colour. They are different groups, so a
 * colour never displaces a size. `border` and `border-y` set the border
 * width, while `border-ink` and `border-border` set the border colour, and
 * the same separation applies.
 */
const groups: Record<string, string[]> = {
  px: ['px-0', 'px-1', 'px-2', 'px-3', 'px-4', 'px-5'],
  py: ['py-0', 'py-1', 'py-2', 'py-3', 'py-4', 'py-5'],
  'min-h': ['min-h-6', 'min-h-11', 'min-h-24'],
  h: ['h-4', 'h-6', 'h-10', 'h-12', 'h-64'],
  w: ['w-2/3', 'w-20', 'w-28', 'w-32', 'w-44', 'w-48', 'w-full'],
  'space-y': ['space-y-1', 'space-y-2', 'space-y-3'],
  rounded: ['rounded-6', 'rounded-lg', 'rounded-full', 'rounded-[14px]'],
  'border-w': ['border', 'border-y'],
  'text-size': ['text-12', 'text-14', 'text-16', 'text-18', 'text-22'],
  'text-color': ['text-alarm', 'text-evidence', 'text-ink', 'text-ink-2', 'text-ink-3'],
  'border-color': ['border-accent', 'border-alarm/30', 'border-border', 'border-ink', 'border-transparent'],
}

/** The group each known class belongs to. */
const groupOf = new Map<string, string>()
for (const [group, members] of Object.entries(groups)) {
  for (const member of members) groupOf.set(member, group)
}

/**
 * Prefixes that identify a group on their own, such as `px` for the padding
 * classes. The prefix is read up to the first dash so that `px-4` is read as
 * a padding class and not as a colour, which is what keeps `text-14` and
 * `text-ink` apart.
 */
const prefixGroups: Record<string, string> = {
  px: 'px',
  py: 'py',
  'min-h': 'min-h',
  'space-y': 'space-y',
}

/**
 * The group of a class, together with the condition it applies under.
 *
 * A class that is scoped to a breakpoint or a state is a different rule from
 * the same class without a condition. `px-4` and `min-[400px]:px-3` both
 * apply, and the one with the condition applies only where its condition
 * holds. They are therefore kept apart, and the condition is part of the
 * group key.
 */
function groupOfClass(token: string): string | undefined {
  const condition = token.includes(':') ? token.slice(0, token.lastIndexOf(':')) : ''
  const modifier = condition ? token.slice(token.lastIndexOf(':') + 1) : token
  const direct = groupOf.get(modifier)
  if (direct) return `${condition}|${direct}`
  const dash = modifier.indexOf('-')
  if (dash < 0) return undefined
  const prefix = modifier.slice(0, dash)
  const group = prefixGroups[prefix]
  return group ? `${condition}|${group}` : undefined
}

/**
 * Joins class values and resolves the conflicts between them.
 *
 * A class is dropped when a later class belongs to the same group. The
 * conditions are kept apart, so `hover:px-2` does not displace `px-4` and
 * `md:hover:border-ink` does not displace `border-border`.
 */
export function cn(...inputs: ClassValue[]) {
  const joined = clsx(inputs)
  if (!joined) return ''
  const tokens = joined.split(/\s+/).filter(Boolean)
  const seen = new Set<string>()
  for (let index = tokens.length - 1; index >= 0; index -= 1) {
    const token = tokens[index]
    const group = groupOfClass(token)
    if (!group) continue
    if (seen.has(group)) {
      tokens[index] = ''
      continue
    }
    seen.add(group)
  }
  return tokens.filter(Boolean).join(' ')
}
