import { ChevronRight } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useI18n } from '../hooks'
import { Button } from '../components/ui'
// The component is taken from its own module rather than from the barrel.
// The barrel also carries the wizard, and the wizard carries the dialog
// library, which is about forty kilobytes. The brief screen uses this
// module and has no wizard, so it was paying for the dialog library on
// every visit.
import { PermissionState } from '../components/core/feedback'

export const studyInput = 'study-input w-full min-w-0 rounded-lg border border-border bg-bg px-3 py-2 text-14 text-ink'
export const studyCard = 'study-card min-w-0 rounded-[14px] border border-border bg-surface p-4 sm:p-6'
export const studyLink = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-full border border-border px-4 text-center text-14 font-semibold hover:border-ink'
export const studyGrid = 'grid items-start gap-6 min-[1050px]:grid-cols-[minmax(0,1fr)_minmax(244px,0.45fr)]'

export function StudyPrimaryLink({ to, children }: { to: string; children: ReactNode }) {
  return <Link className={`study-primary ${studyLink}`} to={to}>{children}<ChevronRight size={16} aria-hidden="true" /></Link>
}

export function StudyPrimaryButton({ children, className, ...props }: Parameters<typeof Button>[0]) {
  return <Button className={`study-primary gap-2 ${className ?? ''}`} {...props}>{children}<ChevronRight size={16} aria-hidden="true" /></Button>
}

export function StudyHeader({ title, description, action }: { title: string; description: string; action?: ReactNode }) {
  const { language } = useI18n()
  const lastWord = title.lastIndexOf(' ')
  return <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-6">
    <div className="min-w-0 max-w-720 space-y-3">
      <h1 className="study-heading text-36 font-semibold tracking-[-0.045em] lg:text-48">
        {language === 'en' && lastWord >= 0 ? <>{title.slice(0, lastWord + 1)}<em>{title.slice(lastWord + 1)}</em></> : title}
      </h1>
      <p className="max-w-[56ch] text-16 text-ink-2">{description}</p>
    </div>
    {action}
  </header>
}

export function StudyPermission({ create = false }: { create?: boolean }) {
  const { t } = useI18n()
  return <PermissionState title={t('study.readTitle')} description={t(create ? 'study.newDenied' : 'study.readHelp')}
    action={create && <Link className={studyLink} to="/studies">{t('study.back')}</Link>} />
}
