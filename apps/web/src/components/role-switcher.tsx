import { useI18n, useRole } from '../hooks'
import type { Role } from '../contexts'

/**
 * The role switcher is a demo affordance: it lets a reviewer move between the
 * visitor, founder and judge views without signing in.
 *
 * It lives apart from `ui.tsx` because the Radix dropdown pulls in a large
 * amount of vendor code. The landing page imports `Button` and `Chip` from
 * `ui.tsx`, so everything in that module came with it.
 *
 * It is a native select rather than a menu. The menu needed a portal, a
 * popper, a scroll lock and an accessibility helper, and the switcher sits in
 * the header of every app screen, so all of that vendor code was on the
 * critical path of every route. A select for three named roles needs none of
 * it, and the browser gives it the keyboard and screen reader behaviour for
 * free.
 */
export function RoleSwitcher() {
  const { t } = useI18n()
  const { role, setRole } = useRole()
  const labels: Record<Role, string> = {
    visitor: t('role.visitor'),
    founder: t('role.founder'),
    judge: t('role.judge'),
  }

  return (
    <select
      className="min-h-11 rounded-6 border border-border bg-surface px-2 text-12 font-semibold text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink min-[400px]:px-3"
      aria-label={t('role.label')}
      value={role}
      onChange={event => setRole(event.target.value as Role)}
    >
      {(['visitor', 'founder', 'judge'] as Role[]).map((item) => (
        <option key={item} value={item}>{labels[item]}</option>
      ))}
    </select>
  )
}
