import { ArrowDownRight, ArrowRight, Check, ChevronRight, CircleAlert } from 'lucide-react'
import { useEffect, useRef, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useI18n } from './hooks'
import { MarketingShell } from './components/shell'
import { Chip } from './components/ui'
import { ClaimStampBadge } from './components/claim-stamp-badge'
import { LandingMethod } from './components/landing-method'
import { ClaimStampDemo } from './components/claim-stamp-demo'
import { GradedPhoto } from './components/graded-photo'
import { sampleAlt } from './components/photo-alt'
import { SampleBriefLink } from './components/app-nav'
import { useSession } from './session/context'
import type { ClaimDetail } from './api/contract'
import type { Language } from './i18n'
// The marketing pages carry their own stylesheet, because the display serif
// it declares is used here and nowhere else. The browser downloads a face it
// finds in a stylesheet even when no element uses it, so a shared stylesheet
// made every app screen download it.
import './marketing.css'

/**
 * The marketing pages.
 *
 * They are in a module of their own so that they are not part of the bundle
 * every visitor downloads. The app screens do not need the landing page's
 * photographs, its typeface or its long-form copy, and the bundle that
 * carries the whole application was larger for it.
 *
 * The module is fetched by the router when the route is asked for, and the
 * document that serves the route names it in its preload list, so it travels
 * in parallel with the entry chunk rather than after it.
 */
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
    if (!node || window.innerWidth < 768
      || window.matchMedia('(prefers-reduced-motion: reduce)').matches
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

/** The one pill CTA the landing page repeats. It opens the seeded prototype
 *  decision directly on its brief, so the sample is one click away. */
function SampleCta({ className = '' }: { className?: string }) {
  const { t } = useI18n()
  return <SampleBriefLink className={`study-primary inline-flex items-center gap-2 px-5 text-14 font-semibold ${className}`}>
    {t('landing.hero.primary')}<ChevronRight size={17} strokeWidth={1.5} aria-hidden="true" />
  </SampleBriefLink>
}

export function LandingPage() {
  const { t, language } = useI18n()
  const { status, mode } = useSession()
  const visitor = status === 'signed-out'
  const primaryLink = 'study-primary inline-flex items-center gap-2 px-5 text-14 font-semibold'
  const secondaryLink = 'inline-flex min-h-11 items-center gap-1 text-14 font-semibold underline decoration-border underline-offset-4 hover:decoration-ink'
  const claim = exampleClaim(language, t('landing.example.quote'))

  const useCases = [
    { key: 'retail' as const, photo: 'market-stall', title: t('landing.useCases.retail.title'), body: t('landing.useCases.retail.body') },
    { key: 'food' as const, photo: 'street-food', title: t('landing.useCases.food.title'), body: t('landing.useCases.food.body') },
    { key: 'services' as const, photo: 'service-desk', title: t('landing.useCases.services.title'), body: t('landing.useCases.services.body') },
    { key: 'online' as const, photo: 'online-selling', title: t('landing.useCases.online.title'), body: t('landing.useCases.online.body') },
  ]

  const faqs = [
    { q: t('landing.faq.q1'), a: t('landing.faq.a1') },
    { q: t('landing.faq.q2'), a: t('landing.faq.a2') },
    { q: t('landing.faq.q3'), a: t('landing.faq.a3') },
    { q: t('landing.faq.q4'), a: t('landing.faq.a4') },
    { q: t('landing.faq.q5'), a: t('landing.faq.a5') },
    { q: t('landing.faq.q6'), a: t('landing.faq.a6') },
  ]

  const bento = [
    { key: 'brief' as const, title: t('landing.bento.brief.title'), body: t('landing.bento.brief.body'), marker: 'brief' },
    { key: 'customers' as const, title: t('landing.bento.customers.title'), body: t('landing.bento.customers.body'), marker: 'customers' },
    { key: 'sources' as const, title: t('landing.bento.sources.title'), body: t('landing.bento.sources.body'), marker: 'sources' },
    { key: 'intervals' as const, title: t('landing.bento.intervals.title'), body: t('landing.bento.intervals.body'), marker: 'intervals' },
    { key: 'bilingual' as const, title: t('landing.bento.bilingual.title'), body: t('landing.bento.bilingual.body'), marker: 'bilingual' },
    { key: 'share' as const, title: t('landing.bento.share.title'), body: t('landing.bento.share.body'), marker: 'share' },
  ]

  return (
    <MarketingShell>
      <div className="mx-auto max-w-1200 px-4 md:px-6">
        {/* 1. Hero */}
        <section aria-labelledby="landing-title" className="grid gap-8 border-b border-border py-10 md:grid-cols-12 md:items-center md:gap-8 lg:gap-12 lg:py-20">
          <div className="min-w-0 md:col-span-7">
            <h1 id="landing-title" className="marketing-title font-display text-36 font-semibold tracking-[-0.055em] md:text-48 lg:text-64">
              {t('landing.hero.titleLead')}{' '}<em>{t('landing.hero.titleEmphasis')}</em>
            </h1>
            <p className="mt-5 max-w-[49ch] font-ui text-18 text-ink-2 md:mt-6">
              {t('landing.hero.body')}
            </p>
            <div className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-3">
              {visitor ? <SampleBriefLink className={primaryLink}>
                {t('landing.hero.primary')}<ChevronRight size={17} strokeWidth={1.5} aria-hidden="true" /></SampleBriefLink> : <>
                <SampleBriefLink className={primaryLink}>
                  {t('landing.hero.primary')}<ChevronRight size={17} strokeWidth={1.5} aria-hidden="true" /></SampleBriefLink>
                <a className={secondaryLink} href="#landing-method">
                  {t('landing.hero.ghost')}<ArrowDownRight size={16} strokeWidth={1.5} aria-hidden="true" /></a>
              </>}
            </div>
            <p className="mt-6 max-w-[49ch] border-t border-border pt-4 text-14 text-ink-2">
              {t('landing.hero.disclosure')}
            </p>
          </div>

          <div className="min-w-0 md:col-span-5">
            <GradedPhoto name="shop-counter" alt={sampleAlt(language, 'hero')} size="hero" priority
              className="mb-5 block w-full rounded-[24px] border border-border" />
            <article aria-labelledby="landing-example-title" className="marketing-proof min-w-0 rounded-[24px] border border-border bg-surface p-4 sm:p-6">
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
                <p className="mt-3 text-12 font-semibold text-synthetic">{t('landing.sample.label')}</p>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div className="flex items-center gap-2 text-14 font-semibold text-evidence">
                  <Check size={16} strokeWidth={1.5} aria-hidden="true" />
                  {t('landing.example.support')}
                </div>
                <p className="text-12 text-ink-2">{t('landing.example.source')}</p>
              </div>
              <ClaimStampBadge claim={claim} />
            </article>
          </div>
        </section>

        {/* 2. Problem */}
        <ScrollReveal>
          <section aria-labelledby="landing-problem-title" className="border-b border-border py-12 md:py-16">
            <div className="grid gap-8 md:grid-cols-12 md:gap-10">
              <div className="md:col-span-5">
                <h2 id="landing-problem-title" className="marketing-title font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">
                  {t('landing.problem.title')}
                </h2>
                <p className="mt-4 max-w-[42ch] text-16 leading-7 text-ink-2">{t('landing.problem.body')}</p>
              </div>
              <ol className="grid gap-5 md:col-span-7 md:grid-cols-3">
                {(['beat1', 'beat2', 'beat3'] as const).map((beat, index) => (
                  <li key={beat} className="border-t border-border pt-4">
                    <span className="font-mono text-12 text-ink-3" aria-hidden="true">0{index + 1}</span>
                    <h3 className="mt-2 text-16 font-semibold text-ink">{t(`landing.problem.${beat}.title` as 'landing.problem.beat1.title')}</h3>
                    <p className="mt-2 text-14 leading-6 text-ink-2">{t(`landing.problem.${beat}.body` as 'landing.problem.beat1.body')}</p>
                  </li>
                ))}
              </ol>
            </div>
          </section>
        </ScrollReveal>

        {/* 3. How it works */}
        <ScrollReveal className="marketing-reveal--stagger">
          <section aria-labelledby="landing-method-title" className="border-b border-border py-12 md:py-16">
            <LandingMethod />
          </section>
        </ScrollReveal>

        {/* 4. Trust */}
        <ScrollReveal>
          <section aria-labelledby="landing-trust-title" className="border-b border-border py-12 md:py-16">
            <div className="grid gap-8 md:grid-cols-12 md:items-start md:gap-10">
              <div className="md:col-span-5">
                <h2 id="landing-trust-title" className="marketing-title font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">
                  {t('landing.trust.title')}
                </h2>
                <p className="mt-4 max-w-[42ch] text-16 leading-7 text-ink-2">{t('landing.trust.body')}</p>
                <div className="marketing-reference mt-6 rounded-b-[14px] bg-surface px-4 py-4">
                  <p className="text-14 font-semibold text-ink">{t('landing.trust.limitsTitle')}</p>
                  <p className="mt-2 text-14 leading-6 text-ink-2">{t('landing.trust.limitsBody')}</p>
                </div>
              </div>
              <div className="md:col-span-7">
                <div className="rounded-[24px] border border-border bg-surface p-4 sm:p-6">
                  <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-border pb-3">
                    <h3 className="text-18 font-semibold">{t('landing.trust.demo.title')}</h3>
                    <p className="text-12 text-ink-2">{t('landing.method.hoverHint')}</p>
                  </div>
                  <div className="pt-4">
                    <ClaimStampDemo />
                  </div>
                </div>
              </div>
            </div>
          </section>
        </ScrollReveal>

        {/* 5. What you get */}
        <ScrollReveal>
          <section aria-labelledby="landing-bento-title" className="border-b border-border py-12 md:py-16">
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 id="landing-bento-title" className="marketing-title font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">
                  {t('landing.bento.title')}
                </h2>
                <p className="mt-3 max-w-[52ch] text-16 leading-7 text-ink-2">{t('landing.bento.body')}</p>
              </div>
            </div>
            <ul className="mt-8 grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {bento.map(tile => <li key={tile.key} className="bento-tile rounded-[14px] border border-border bg-surface p-4 sm:p-5">
                <BentoMarker marker={tile.marker} claim={claim} />
                <h3 className="mt-3 text-16 font-semibold text-ink">{tile.title}</h3>
                <p className="mt-2 text-14 leading-6 text-ink-2">{tile.body}</p>
              </li>)}
            </ul>
          </section>
        </ScrollReveal>

        {/* 6. Use cases */}
        <ScrollReveal>
          <section aria-labelledby="landing-use-cases-title" className="border-b border-border py-12 md:py-16">
            <h2 id="landing-use-cases-title" className="marketing-title font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">
              {t('landing.useCases.title')}
            </h2>
            <p className="mt-3 max-w-[52ch] text-16 leading-7 text-ink-2">{t('landing.useCases.body')}</p>
            <ul className="mt-8 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              {useCases.map(item => <li key={item.key}>
                <SampleBriefLink className="group block rounded-[14px] border border-border bg-surface p-4 transition-colors hover:border-ink">
                  <GradedPhoto name={item.photo} alt={sampleAlt(language, item.key)} size="card"
                    className="block w-full rounded-[8px]" />
                  <h3 className="mt-3 text-16 font-semibold text-ink">{item.title}</h3>
                  <p className="mt-1 text-14 leading-6 text-ink-2">{item.body}</p>
                  <span className="mt-3 inline-flex items-center gap-1 text-14 font-semibold text-ink">
                    {t('landing.useCases.open')}<ArrowRight size={15} strokeWidth={1.5} aria-hidden="true" />
                  </span>
                </SampleBriefLink>
              </li>)}
            </ul>
          </section>
        </ScrollReveal>

        {/* 7. FAQ, final CTA */}
        <ScrollReveal>
          <section aria-labelledby="landing-faq-title" className="border-b border-border py-12 md:py-16">
            <h2 id="landing-faq-title" className="marketing-title font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">
              {t('landing.faq.title')}
            </h2>
            <dl className="mt-8 divide-y divide-border border-y border-border">
              {faqs.map(faq => <div key={faq.q} className="py-4">
                <dt className="text-16 font-semibold text-ink">{faq.q}</dt>
                <dd className="mt-2 max-w-[72ch] text-15 leading-7 text-ink-2">{faq.a}</dd>
              </div>)}
            </dl>
          </section>
        </ScrollReveal>

        <section aria-labelledby="landing-final-title" className="py-12 md:py-16">
          <div className="grid gap-6 md:grid-cols-12 md:items-center md:gap-10">
            <div className="md:col-span-7">
              <h2 id="landing-final-title" className="marketing-title font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">
                {t('landing.final.title')}
              </h2>
              <p className="mt-3 max-w-[52ch] text-16 leading-7 text-ink-2">{t('landing.final.body')}</p>
            </div>
            <div className="flex flex-wrap items-center gap-x-5 gap-y-3 md:col-span-5 md:justify-end">
              <SampleCta />
              <Link className={secondaryLink} to="/about">
                {t('landing.final.secondary')}<ArrowDownRight size={16} strokeWidth={1.5} aria-hidden="true" /></Link>
            </div>
          </div>
        </section>
      </div>
    </MarketingShell>
  )
}

/**
 * BentoMarker paints each bento tile with a real piece of the product rather
 * than an icon and a line of text. Every marker reuses the same components
 * the app uses, so the tile cannot drift from the product.
 */
function BentoMarker({ marker, claim }: { marker: string; claim: ClaimDetail }) {
  const { t } = useI18n()
  if (marker === 'brief') {
    return <div className="rounded-[8px] border border-border bg-bg p-3">
      <p className="text-12 font-semibold text-ink">{t('research.section.SUMMARY')}</p>
      <p className="mt-1 text-12 leading-5 text-ink-2">{t('research.decisionSupport')}</p>
    </div>
  }
  if (marker === 'customers') {
    return <div className="rounded-[8px] border border-border bg-bg p-3">
      <Chip tone="synthetic">{t('claim.synthetic')}</Chip>
      <p className="mt-2 text-12 leading-5 text-ink-2">{t('core.citation.syntheticDisclosure')}</p>
    </div>
  }
  if (marker === 'sources') {
    return <div className="rounded-[8px] border border-border bg-bg p-3">
      <Chip tone="evidence">{t('claim.evidence')}</Chip>
      <p className="mt-2 break-all font-mono text-12 text-ink-2">{claim.citations[0]?.target_id}</p>
    </div>
  }
  if (marker === 'intervals') {
    return <div className="rounded-[8px] border border-border bg-bg p-3">
      <p className="font-mono text-14 font-semibold tabular-nums text-ink" data-numeric="true">0.42–0.71</p>
      <p className="mt-1 text-12 text-ink-2">{t('core.interval.label')} · 95%</p>
    </div>
  }
  if (marker === 'bilingual') {
    return <div className="flex flex-wrap gap-2">
      <Chip>{t('language.short.en')}</Chip>
      <Chip>{t('language.short.bn')}</Chip>
    </div>
  }
  return <div className="flex items-center gap-2 rounded-[8px] border border-border bg-bg p-3">
    <CircleAlert size={16} strokeWidth={1.5} className="shrink-0 text-ink-2" aria-hidden="true" />
    <span className="break-all font-mono text-12 text-ink-2">/runs/run_DemoEN/brief</span>
  </div>
}

export function AboutPage() {
  const { t, language } = useI18n()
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
  const honest = [
    t('about.honest.item1'),
    t('about.honest.item2'),
    t('about.honest.item3'),
  ]

  return (
    <MarketingShell>
      <article className="mx-auto max-w-1200 px-4 md:px-6">
        <header className="grid items-end gap-6 border-b border-border py-10 md:grid-cols-12 md:py-16">
          <div className="min-w-0 space-y-5 md:col-span-8">
            <h1 className="marketing-title font-display text-36 font-semibold tracking-[-0.048em] md:text-48 lg:text-64">
              {t('about.mission.titleLead')}{' '}<em>{t('about.mission.titleEmphasis')}</em>
            </h1>
            <p className="max-w-720 font-ui text-18 text-ink-2">{t('about.mission.body')}</p>
          </div>
          <p className="marketing-reference rounded-b-[14px] bg-surface px-4 py-4 text-14 font-semibold text-ink md:col-span-4 md:p-5">{t('about.coreLimit')}</p>
        </header>

        <ScrollReveal className="marketing-reveal--stagger">
          <section aria-labelledby="about-method-title" className="grid gap-6 border-b border-border py-10 md:grid-cols-12 md:gap-10 md:py-14">
            <div className="md:col-span-4">
              <h2 id="about-method-title" className="font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">{t('about.method.title')}</h2>
              <p className="mt-4 max-w-[38ch] text-14 leading-6 text-ink-2">{t('about.method.intro')}</p>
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

        <section aria-labelledby="about-honest-title" className="grid gap-6 border-b border-border py-10 md:grid-cols-12 md:gap-10 md:py-14">
          <div className="md:col-span-4">
            <h2 id="about-honest-title" className="font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">{t('about.honest.title')}</h2>
            <p className="mt-4 max-w-[38ch] text-14 leading-6 text-ink-2">{t('about.honest.body')}</p>
          </div>
          <ul className="divide-y divide-border border-y border-border md:col-span-8">
            {honest.map(item => <li key={item} className="max-w-[66ch] py-4 text-16 leading-7 text-ink">{item}</li>)}
          </ul>
        </section>

        <section aria-labelledby="about-claims-title" className="grid gap-6 border-b border-border py-10 md:grid-cols-12 md:gap-10 md:py-14">
          <div className="md:col-span-4">
            <h2 id="about-claims-title" className="font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">{t('about.types.title')}</h2>
            <p className="mt-4 max-w-[38ch] text-14 leading-6 text-ink-2">{t('about.types.intro')}</p>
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

        <section aria-labelledby="about-team-title" className="grid gap-6 border-b border-border py-10 md:grid-cols-12 md:gap-10 md:py-14">
          <div className="md:col-span-4">
            <h2 id="about-team-title" className="font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">{t('about.team.title')}</h2>
            <p className="mt-4 max-w-[38ch] text-14 leading-6 text-ink-2">{t('about.team.body')}</p>
          </div>
          <div className="md:col-span-8">
            <div className="rounded-[14px] border border-dashed border-border bg-surface p-5">
              <p className="text-14 font-semibold text-ink-2">{t('about.team.placeholder')}</p>
              <p className="mt-2 max-w-[62ch] text-14 leading-6 text-ink-2">{t('about.team.note')}</p>
            </div>
            <GradedPhoto name="notebook" alt={sampleAlt(language, 'notebook')} size="wide"
              className="mt-5 block w-full rounded-[14px] border border-border" />
          </div>
        </section>

        <section aria-labelledby="about-limits-title" className="grid gap-6 py-10 md:grid-cols-12 md:gap-10 md:py-14">
          <div className="md:col-span-4">
            <h2 id="about-limits-title" className="font-display text-28 font-semibold leading-tight tracking-[-0.03em] text-ink md:text-36">{t('about.limits.title')}</h2>
            <p className="mt-4 max-w-[38ch] text-14 leading-6 text-ink-2">{t('about.limits.intro')}</p>
          </div>
          <ul className="divide-y divide-border border-y border-border md:col-span-8">
            {limits.map(limit => <li key={limit} className="max-w-[66ch] py-4 text-16 leading-7 text-ink">{limit}</li>)}
          </ul>
        </section>

        <div className="border-t border-border py-8">
          <SampleBriefLink className="study-primary inline-flex items-center gap-2 px-5 text-14 font-semibold">
            {t('landing.sample.action')}<ChevronRight size={17} strokeWidth={1.5} aria-hidden="true" /></SampleBriefLink>
        </div>
      </article>
    </MarketingShell>
  )
}
