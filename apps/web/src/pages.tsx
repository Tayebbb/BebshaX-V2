import { ArrowRight, FileCheck2, Search, ShieldCheck } from 'lucide-react'
import { Link } from 'react-router-dom'
import { useI18n } from './hooks'
import { AppShell, MarketingShell } from './components/shell'
import { Button, Chip } from './components/ui'

export function LandingPage() {
  const { t } = useI18n()
  const steps = [
    { label: t('landing.step1'), icon: Search },
    { label: t('landing.step2'), icon: ShieldCheck },
    { label: t('landing.step3'), icon: FileCheck2 },
    { label: t('landing.step4'), icon: ArrowRight },
  ]

  return (
    <MarketingShell>
      <section className="mx-auto max-w-1200 px-4 py-12 md:px-6 md:py-16">
        <div className="grid gap-10 md:grid-cols-12 md:items-end">
          <div className="md:col-span-8">
            <Chip tone="synthetic">{t('prototype.label')}</Chip>
            <h1 className="mt-6 max-w-[11ch] font-display text-36 font-bold leading-[1.05] tracking-[-0.04em] text-ink md:text-48">
              {t('landing.title')}
            </h1>
            <p className="mt-6 max-w-720 font-ui text-18 leading-7 text-ink-2">
              {t('landing.body')}
            </p>
            <div className="mt-8 flex flex-wrap gap-3">
              <Link to="/studies"><Button>{t('action.openWorkspace')}<ArrowRight className="ml-2" size={18} strokeWidth={1.5} /></Button></Link>
              <Link to="/about"><Button variant="secondary">{t('nav.method')}</Button></Link>
            </div>
          </div>
          <div className="border-t border-border pt-4 md:col-span-4">
            <p className="text-14 leading-6 text-ink-2">{t('landing.disclosure')}</p>
          </div>
        </div>

        <div className="mt-16 border-y border-border md:grid md:grid-cols-4">
          {steps.map((step, index) => {
            const Icon = step.icon
            return (
              <div key={step.label} className={`flex min-h-32 items-center gap-4 py-6 ${index > 0 ? 'border-t border-border md:border-l md:border-t-0' : ''} md:px-6`}>
                <Icon size={22} strokeWidth={1.5} className="shrink-0 text-ink" aria-hidden="true" />
                <span className="font-display text-22 font-semibold text-ink">{step.label}</span>
              </div>
            )
          })}
        </div>
      </section>
    </MarketingShell>
  )
}

export function AboutPage() {
  const { t } = useI18n()
  return (
    <MarketingShell>
      <section className="mx-auto max-w-720 px-4 py-12 md:py-16">
        <Chip tone="assumption">{t('prototype.label')}</Chip>
        <h1 className="mt-6 font-display text-36 font-bold tracking-[-0.04em] text-ink md:text-48">{t('about.title')}</h1>
        <p className="mt-6 font-ui text-18 leading-8 text-ink-2">{t('about.body')}</p>
      </section>
    </MarketingShell>
  )
}

export function StudiesPage() {
  const { t } = useI18n()
  return (
    <AppShell>
      <div className="flex items-end justify-between border-b border-border pb-6">
        <div>
          <Chip tone="synthetic">{t('prototype.label')}</Chip>
          <h1 className="mt-4 font-display text-36 font-bold tracking-[-0.04em] text-ink md:text-48">{t('studies.title')}</h1>
        </div>
        <Button>{t('action.newStudy')}</Button>
      </div>

      <div className="mt-6 overflow-hidden rounded-6 border border-border bg-surface">
        <div className="grid grid-cols-12 border-b border-border px-4 py-3 text-12 font-semibold text-ink-2">
          <span className="col-span-6">{t('studies.column.title')}</span>
          <span className="col-span-3 hidden md:block">{t('studies.column.scenarios')}</span>
          <span className="col-span-3 text-right md:col-span-3">{t('studies.column.updated')}</span>
        </div>
        <Link to="/runs/demo-run" className="grid grid-cols-12 items-center px-4 py-5 hover:bg-surface-2">
          <div className="col-span-7 md:col-span-6">
            <p className="font-ui text-16 font-semibold text-ink">{t('study.sample.title')}</p>
            <p className="mt-1 max-w-720 text-14 leading-5 text-ink-2">{t('study.sample.question')}</p>
          </div>
          <div className="col-span-2 hidden text-14 tabular-nums text-ink-2 md:block">3</div>
          <div className="col-span-5 flex flex-col items-end gap-2 md:col-span-3">
            <Chip tone="evidence">{t('study.sample.status')}</Chip>
            <span className="text-12 tabular-nums text-ink-2">12 Dec 2026</span>
          </div>
        </Link>
      </div>
    </AppShell>
  )
}

export function RunPlaceholderPage() {
  const { t } = useI18n()
  return (
    <AppShell>
      <Chip tone="synthetic">{t('prototype.label')}</Chip>
      <h1 className="mt-4 font-display text-36 font-bold tracking-[-0.04em] text-ink">Run view</h1>
    </AppShell>
  )
}
