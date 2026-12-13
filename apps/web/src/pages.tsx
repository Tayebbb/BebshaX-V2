import { ArrowDownRight, ArrowRight, Check, ChevronRight, FileCheck2, Search, ShieldCheck } from 'lucide-react'
import { useEffect, useRef, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useI18n } from './hooks'
import { MarketingShell } from './components/shell'
import { Chip } from './components/ui'
import { ClaimStamp } from './components/core'
import { useSession } from './session/context'
import type { ClaimDetail } from './api/contract'
import type { Language } from './i18n'

function exampleClaim(language: Language, text: string): ClaimDetail {
  const suffix = language === 'bn' ? 'DemoBN' : 'DemoEN'
  const length = [...text].length
  const createdAt = '2026-12-11T09:00:00.000Z'
  const chunkId = `chk_${suffix}` as const
  const claimId = `clm_${suffix}1` as const
  return {
    id: claimId,
    run_id: `run_${suffix}`,
    workspace_id: 'ws_Demo',
    created_at: createdAt,
    type: 'EVIDENCE',
    section: 'EVIDENCE',
    text,
    support: 'SUPPORTED',
    robustness: null,
    node: 'evidence_analyst',
    citations: [{
      id: `cit_${suffix}1`,
      claim_id: claimId,
      created_at: createdAt,
      target_kind: 'CHUNK',
      target_id: chunkId,
      quote: text,
      char_start: 0,
      char_end: length,
      target: {
        id: chunkId,
        source_id: `src_${suffix}`,
        workspace_id: 'ws_Demo',
        ordinal: 0,
        text,
        char_start: 0,
        char_end: length,
        created_at: createdAt,
      },
    }],
  }
}

function ScrollReveal({
  children,
  className = '',
}: {
  children: ReactNode
  className?: string
}) {
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const node = ref.current
    if (!node || window.innerWidth < 768 || window.matchMedia('(prefers-reduced-motion: reduce)').matches
      || !('IntersectionObserver' in window)) return

    node.dataset.reveal = 'waiting'
    const observer = new IntersectionObserver(([entry]) => {
      if (entry.isIntersecting) {
        node.dataset.reveal = 'visible'
        observer.disconnect()
      }
    }, { threshold: 0.12, rootMargin: '0px 0px -24px 0px' })
    observer.observe(node)
    return () => observer.disconnect()
  }, [])

  return <div ref={ref} className={`marketing-reveal ${className}`}>{children}</div>
}

export function LandingPage() {
  const { t, language } = useI18n()
  const { status, mode } = useSession()
  const visitor = status === 'signed-out'
  const primaryLink = 'study-primary inline-flex items-center gap-2 px-5 text-14 font-semibold'
  const secondaryLink = 'inline-flex min-h-11 items-center gap-1 text-14 font-semibold underline decoration-border underline-offset-4 hover:decoration-ink'
  const claim = exampleClaim(language, t('landing.example.quote'))
  const steps = [
    { title: t('landing.step1'), body: t('landing.step1.body'), icon: Search },
    { title: t('landing.step2'), body: t('landing.step2.body'), icon: ShieldCheck },
    { title: t('landing.step3'), body: t('landing.step3.body'), icon: FileCheck2 },
    { title: t('landing.step4'), body: t('landing.step4.body'), icon: ArrowRight },
  ]

  return (
    <MarketingShell>
      <div className="mx-auto max-w-1200 px-4 md:px-6">
        <section aria-labelledby="landing-title" className="grid gap-8 border-b border-border py-10 md:grid-cols-12 md:items-center md:gap-8 lg:gap-12 lg:py-20">
            <div className="min-w-0 md:col-span-7">
              <h1 id="landing-title" className="marketing-title font-display text-36 font-semibold tracking-[-0.055em] md:text-48 lg:text-64">
                {t('landing.titleLead')}{' '}<em>{t('landing.titleEmphasis')}</em>
              </h1>
              <p className="mt-5 max-w-[49ch] font-ui text-18 text-ink-2 md:mt-6">
                {t('landing.body')}
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-3">
                {visitor ? <Link to="/about" className={primaryLink}>
                  {t('landing.methodLink')}<ChevronRight size={17} strokeWidth={1.5} aria-hidden="true" /></Link> : <>
                  <Link to="/studies" className={primaryLink}>{t('action.openWorkspace')}<ChevronRight size={17} strokeWidth={1.5} aria-hidden="true" /></Link>
                  <Link className={secondaryLink} to="/about">
                    {t('landing.methodLink')}<ArrowDownRight size={16} strokeWidth={1.5} aria-hidden="true" /></Link>
                </>}
              </div>
              <p className="mt-6 max-w-[49ch] border-t border-border pt-4 text-14 text-ink-2">
                {t('landing.disclosure')}
              </p>
            </div>

            <article aria-labelledby="landing-example-title" className="marketing-proof min-w-0 rounded-[24px] border border-border bg-surface p-4 sm:p-6 md:col-span-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                <bdi className="font-mono text-12 text-ink-2">{claim.id}</bdi>
                <Chip tone="synthetic">{t(mode === 'mock' ? 'prototype.label' : 'landing.example.fictional')}</Chip>
              </div>
              <h2 id="landing-example-title" className="mt-4 text-22 font-semibold">{t('landing.example.title')}</h2>
              <p className="mt-2 text-12 text-ink-2">{t('landing.example.study')}</p>
              <p className="py-4 text-14 text-ink-2">{t('landing.example.question')}</p>
              <div className="marketing-proof-quote rounded-r-lg bg-bg p-4">
                <p className="mb-3 text-12 font-semibold text-ink-2">{t('landing.example.claimLabel')}</p>
                <blockquote className="text-18 font-medium text-ink">{claim.text}</blockquote>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div className="flex items-center gap-2 text-14 font-semibold text-evidence">
                  <Check size={16} strokeWidth={1.5} aria-hidden="true" />
                  {t('landing.example.support')}
                </div>
                <p className="text-12 text-ink-2">{t('landing.example.source')}</p>
              </div>
              <ClaimStamp claim={claim} />
            </article>
        </section>

        <ScrollReveal className="marketing-reveal--stagger">
          <section aria-labelledby="landing-method-title" className="border-b border-border py-12 md:py-16">
            <div className="grid gap-8 md:grid-cols-12 md:gap-10">
              <div className="md:col-span-4">
                <h2 id="landing-method-title" className="max-w-[15ch] font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">
                  {t('landing.methodTitle')}
                </h2>
                <p className="mt-4 max-w-[38ch] text-16 leading-7 text-ink-2">{t('landing.methodBody')}</p>
              </div>
              <ol className="grid border-y border-border md:col-span-8 md:grid-cols-2">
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
          </section>
        </ScrollReveal>

        <section aria-labelledby="landing-limits-title" className="grid gap-6 py-10 md:grid-cols-12 md:items-center md:py-12">
          <h2 id="landing-limits-title" className="font-display text-22 font-semibold leading-tight text-ink md:col-span-4 md:text-28">
            {t('landing.limitsTitle')}
          </h2>
          <p className="max-w-[68ch] text-16 leading-7 text-ink-2 md:col-span-8">{t('landing.limitsBody')}</p>
        </section>
      </div>
    </MarketingShell>
  )
}

export function AboutPage() {
  const { t, language } = useI18n()
  const visitor = useSession().status === 'signed-out'
  const stepNumber = new Intl.NumberFormat(language, { minimumIntegerDigits: 2, useGrouping: false })
  const types = [
    { name: t('about.type.evidence'), description: t('about.type.evidence.body'), tone: 'evidence' as const },
    { name: t('about.type.synthetic'), description: t('about.type.synthetic.body'), tone: 'synthetic' as const },
    { name: t('about.type.assumption'), description: t('about.type.assumption.body'), tone: 'assumption' as const },
    { name: t('about.type.alarm'), description: t('about.type.alarm.body'), tone: 'alarm' as const },
  ]
  const steps = [
    t('about.step1'),
    t('about.step2'),
    t('about.step3'),
    t('about.step4'),
  ]
  const limits = [
    t('about.limit1'),
    t('about.limit2'),
    t('about.limit3'),
    t('about.limit4'),
  ]

  return (
    <MarketingShell>
      <article className="mx-auto max-w-1200 px-4 md:px-6">
        <header className="grid items-end gap-6 border-b border-border py-10 md:grid-cols-12 md:py-16">
          <div className="min-w-0 space-y-5 md:col-span-8">
            <h1 className="marketing-title font-display text-36 font-semibold tracking-[-0.048em] md:text-48 lg:text-64">
              {t('about.titleLead')}{' '}<em>{t('about.titleEmphasis')}</em>
            </h1>
            <p className="max-w-720 font-ui text-18 text-ink-2">{t('about.body')}</p>
          </div>
          <p className="marketing-reference rounded-b-[14px] bg-surface px-4 py-4 text-14 font-semibold text-ink md:col-span-4 md:p-5">{t('about.coreLimit')}</p>
        </header>

        <ScrollReveal className="marketing-reveal--stagger">
          <section aria-labelledby="about-method-title" className="grid gap-6 border-b border-border py-10 md:grid-cols-12 md:gap-10 md:py-14">
            <div className="md:col-span-4">
              <h2 id="about-method-title" className="font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">{t('about.methodTitle')}</h2>
              <p className="mt-4 max-w-[38ch] text-14 leading-6 text-ink-2">{t('about.methodIntro')}</p>
            </div>
            <ol className="divide-y divide-border border-y border-border md:col-span-8">
              {steps.map((step, index) => (
                <li key={step} className="grid grid-cols-[2.5rem_1fr] gap-3 py-4 md:grid-cols-[3rem_1fr] md:gap-5">
                  <span className="font-mono text-14 tabular-nums text-ink-2" aria-hidden="true">
                    {stepNumber.format(index + 1)}
                  </span>
                  <p className="max-w-[66ch] text-16 leading-7 text-ink">{step}</p>
                </li>
              ))}
            </ol>
          </section>
        </ScrollReveal>

        <section aria-labelledby="about-claims-title" className="grid gap-6 border-b border-border py-10 md:grid-cols-12 md:gap-10 md:py-14">
          <div className="md:col-span-4">
            <h2 id="about-claims-title" className="font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">{t('about.typesTitle')}</h2>
            <p className="mt-4 max-w-[38ch] text-14 leading-6 text-ink-2">{t('about.typesIntro')}</p>
          </div>
          <dl className="divide-y divide-border border-y border-border md:col-span-8">
            {types.map(type => (
              <div key={type.name} className="grid gap-2 py-4 sm:grid-cols-[10rem_1fr] sm:gap-5">
                <dt><Chip tone={type.tone}>{type.name}</Chip></dt>
                <dd className="max-w-[62ch] text-14 leading-6 text-ink-2">{type.description}</dd>
              </div>
            ))}
          </dl>
        </section>

        <section aria-labelledby="about-limits-title" className="grid gap-6 py-10 md:grid-cols-12 md:gap-10 md:py-14">
          <div className="md:col-span-4">
            <h2 id="about-limits-title" className="font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">{t('about.limitsTitle')}</h2>
            <p className="mt-4 max-w-[38ch] text-14 leading-6 text-ink-2">{t('about.limitsIntro')}</p>
          </div>
          <ul className="divide-y divide-border border-y border-border md:col-span-8">
            {limits.map(limit => <li key={limit} className="max-w-[66ch] py-4 text-16 leading-7 text-ink">{limit}</li>)}
          </ul>
        </section>

        <div className="border-t border-border py-8">
          <Link to={visitor ? '/' : '/studies'} className="study-primary inline-flex items-center gap-2 px-5 text-14 font-semibold">
            {t(visitor ? 'nav.product' : 'action.openWorkspace')}<ChevronRight size={17} strokeWidth={1.5} aria-hidden="true" /></Link>
        </div>
      </article>
    </MarketingShell>
  )
}
