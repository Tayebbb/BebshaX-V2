import { ArrowRight, FileCheck2, Search, ShieldCheck } from 'lucide-react'
import { DecisionGraph } from './decision-graph'
import { useI18n } from '../hooks'

/**
 * LandingMethod is the "How it works" section. It pairs the animated Decision
 * graph with the same four steps the JourneyTracker names in the app, so a
 * visitor sees the product's spine before they sign in.
 */
export function LandingMethod() {
  const { t } = useI18n()
  const steps = [
    { title: t('landing.step1'), body: t('landing.step1.body'), icon: Search },
    { title: t('landing.step2'), body: t('landing.step2.body'), icon: ShieldCheck },
    { title: t('landing.step3'), body: t('landing.step3.body'), icon: FileCheck2 },
    { title: t('landing.step4'), body: t('landing.step4.body'), icon: ArrowRight },
  ]
  return (
    <div className="grid gap-8 md:grid-cols-12 md:gap-10">
      <div className="md:col-span-4">
        <h2 id="landing-method-title" className="max-w-[15ch] font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">
          {t('landing.methodTitle')}
        </h2>
        <p className="mt-4 max-w-[38ch] text-16 leading-7 text-ink-2">{t('landing.methodBody')}</p>
      </div>
      <div className="md:col-span-8">
        <DecisionGraph />
        <ol className="grid border-y border-border md:grid-cols-2">
          {steps.map((step, index) => {
            const Icon = step.icon
            return (
              <li key={step.title} className={`flex gap-4 py-5 ${index > 0 ? 'border-t border-border' : ''} ${index % 2 === 1 ? 'md:border-l md:pl-6' : 'md:pr-6'} ${index === 1 ? 'md:border-t-0' : ''}`}>
                <Icon className="mt-1 shrink-0 text-ink-2" size={20} strokeWidth={1.5} aria-hidden="true" />
                <div>
                  <h3 className="font-display text-22 font-semibold text-ink">{step.title}</h3>
                  <p className="mt-2 max-w-[42ch] text-14 leading-6 text-ink-2">{step.body}</p>
                </div>
              </li>
            )
          })}
        </ol>
      </div>
    </div>
  )
}
