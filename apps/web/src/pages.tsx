import { ArrowDownRight, ArrowRight, Check, FileCheck2, Search, ShieldCheck } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useI18n } from './hooks'
import { MarketingShell } from './components/shell'
import { Button, Chip } from './components/ui'
import { RequestFailure, RequireWorkspaceWrite } from './components/integration'
import { ClaimStamp } from './components/core'
import { useListStudies } from './api/hooks'
import { useRunActions } from './api/run-actions'
import { useSession } from './session/context'
import { useOnline } from './session/network'
import type { ClaimDetail, StudySummary, Workspace } from './api/contract'
import type { Language } from './i18n'

const exampleSources: Record<Language, string> = {
  en: 'Fictional operating note. The counter holds reservations for 15 minutes before releasing them to walk-ins.',
  bn: 'কাল্পনিক পরিচালনা নোট। বুকিংয়ের বাক্স পনেরো মিনিট অপেক্ষার পর অন্য ক্রেতার জন্য ছেড়ে দেওয়া হয়।',
}

function exampleClaim(language: Language): ClaimDetail {
  const suffix = language === 'bn' ? 'DemoBN' : 'DemoEN'
  const text = exampleSources[language]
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
  const claim = exampleClaim(language)
  const steps = [
    { title: t('landing.step1'), body: t('landing.step1.body'), icon: Search },
    { title: t('landing.step2'), body: t('landing.step2.body'), icon: ShieldCheck },
    { title: t('landing.step3'), body: t('landing.step3.body'), icon: FileCheck2 },
    { title: t('landing.step4'), body: t('landing.step4.body'), icon: ArrowRight },
  ]

  return (
    <MarketingShell>
      <div className="mx-auto max-w-1200 px-4 md:px-6">
        <section aria-labelledby="landing-title" className="grid gap-10 border-b border-border py-12 md:grid-cols-12 md:items-center md:gap-8 md:py-16">
            <div className="md:col-span-6 md:pr-4">
              <h1 id="landing-title" className="max-w-[12ch] font-display text-36 font-bold leading-[1.08] tracking-[-0.04em] text-ink md:text-48">
                {t('landing.title')}
              </h1>
              <p className="mt-6 max-w-[58ch] font-ui text-18 leading-7 text-ink-2">
                {t('landing.body')}
              </p>
              <div className="mt-8 flex flex-wrap items-center gap-x-5 gap-y-3">
                <Link to="/studies">
                  <Button>{t('action.openWorkspace')}<ArrowRight className="ml-2" size={18} strokeWidth={1.5} /></Button>
                </Link>
                <Link className="inline-flex min-h-11 items-center gap-1 text-14 font-semibold text-ink underline underline-offset-4 decoration-border hover:decoration-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink" to="/about">
                  {t('landing.methodLink')}<ArrowDownRight size={16} strokeWidth={1.5} aria-hidden="true" />
                </Link>
              </div>
              <p className="mt-6 max-w-[55ch] border-t border-border pt-4 text-14 leading-6 text-ink-2">
                {t('landing.disclosure')}
              </p>
            </div>

            <article aria-labelledby="landing-example-title" className="border border-border bg-surface p-5 md:col-span-6 md:p-6">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                <div>
                  <h2 id="landing-example-title" className="font-display text-22 font-semibold text-ink">{t('landing.example.title')}</h2>
                  <p className="mt-2 text-12 leading-5 text-ink-2">{t('landing.example.study')}</p>
                </div>
                <Chip tone="synthetic">{t('prototype.label')}</Chip>
              </div>
              <p className="py-4 text-14 leading-6 text-ink-2">{t('landing.example.question')}</p>
              <div className="border-y border-border py-4">
                <p className="mb-3 text-12 font-semibold text-ink-2">{t('landing.example.claimLabel')}</p>
                <blockquote className="font-display text-22 leading-8 text-ink">{claim.text}</blockquote>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-3 py-4">
                <div className="flex items-center gap-2 text-14 font-semibold text-evidence">
                  <Check size={16} strokeWidth={1.5} aria-hidden="true" />
                  {t('landing.example.support')}
                </div>
                <p className="text-12 text-ink-2">{t('landing.example.source')}</p>
              </div>
              <ClaimStamp claim={claim} />
              <p className="mt-3 text-12 leading-5 text-ink-2">{t('landing.example.explainer')}</p>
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
                    <li key={step.title} className={`flex gap-4 py-5 ${index > 1 ? 'border-t border-border' : ''} ${index % 2 === 1 ? 'md:border-l md:pl-6' : 'md:pr-6'} ${index === 2 ? 'md:border-t' : ''}`}>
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
  const { t } = useI18n()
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
        <header className="max-w-720 border-b border-border py-12 md:py-16">
          <h1 className="max-w-[16ch] font-display text-36 font-bold leading-[1.1] tracking-[-0.04em] text-ink md:text-48">{t('about.title')}</h1>
          <p className="mt-6 font-ui text-18 leading-8 text-ink-2">{t('about.body')}</p>
          <p className="mt-6 border-t border-border pt-4 text-14 font-semibold leading-6 text-ink">{t('about.coreLimit')}</p>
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
                  <span className="font-mono text-12 tabular-nums text-ink-2" aria-label={`${t('about.stepLabel')} ${index + 1}`}>
                    {String(index + 1).padStart(2, '0')}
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
          <Link to="/studies"><Button>{t('action.openWorkspace')}<ArrowRight className="ml-2" size={18} strokeWidth={1.5} /></Button></Link>
        </div>
      </article>
    </MarketingShell>
  )
}

export function StudiesPage() {
  const { t } = useI18n()
  const session = useSession()
  const active = session.workspace
  if (!active) return null
  return <section className="space-y-6">
    <header className="flex flex-wrap items-end justify-between gap-4 border-b border-border pb-5">
      <h1 className="font-display text-36 font-bold tracking-[-0.04em] md:text-48">{t('studies.title')}</h1>
      <div className="flex flex-wrap items-center gap-3">
        {!session.canWrite(active.id) && <Chip>{t('auth.readOnly')}</Chip>}
        <label className="flex items-center gap-2 text-14">
          <span>{t('auth.workspace')}</span>
          <select className="min-h-11 max-w-52 rounded-6 border border-border bg-surface px-2 text-ink" value={active.id}
            onChange={event => {
              const chosen = session.me?.workspaces.find(item => item.id === event.target.value)
              if (chosen) session.selectWorkspace(chosen.id)
            }}>
            {session.me?.workspaces.map(workspace => <option key={workspace.id} value={workspace.id}>{workspace.name}</option>)}
          </select>
        </label>
      </div>
    </header>
    <WorkspaceStudies key={active.id} workspaceId={active.id} />
  </section>
}

function WorkspaceStudies({ workspaceId }: { workspaceId: Workspace['id'] }) {
  const { t } = useI18n()
  const [cursor, setCursor] = useState<string>()
  const query = useListStudies({ path: { ws: workspaceId }, query: { cursor } })
  if (query.error) return <RequestFailure error={query.error} retry={() => void query.refetch()} />
  if (!query.data) return <p role="status">{t('studies.loading')}</p>
  const next = query.data.next_cursor
  return <div className="space-y-3">
    {!query.data.items.length && <p className="rounded-6 border border-border bg-surface p-4">{t('studies.empty')}</p>}
    <ul className="divide-y divide-border rounded-6 border border-border bg-surface">
      {query.data.items.map(study => <StudyRow key={study.id} study={study} />)}
    </ul>
    {next && <Button variant="secondary" onClick={() => setCursor(next)}>{t('studies.loadMore')}</Button>}
  </div>
}

function StudyRow({ study }: { study: StudySummary }) {
  const { t, language } = useI18n()
  const { mode } = useSession()
  const online = useOnline()
  const navigate = useNavigate()
  const actions = useRunActions()
  const latest = study.latest_run
  const latestLink = latest?.status === 'AWAITING_APPROVAL' ? `/studies/${study.id}/plan/${latest.id}`
    : latest ? `/runs/${latest.id}` : undefined
  return <li className="flex flex-wrap items-center justify-between gap-3 p-4">
    <div className="max-w-720 space-y-1">
      <h2 className="text-16 font-semibold">{study.title}</h2>
      <p className="text-14 text-ink-2">{study.decision_question}</p>
      <time className="text-12 tabular-nums text-ink-2" dateTime={study.updated_at}>
        {new Intl.DateTimeFormat(language, { dateStyle: 'medium' }).format(new Date(study.updated_at))}
      </time>
    </div>
    <div className="flex flex-wrap items-center gap-2">
      {latest && <Chip>{t(`status.${latest.status}`)}</Chip>}
      {latestLink && <Link className="inline-flex min-h-11 items-center rounded-6 border border-border px-3 text-14 font-semibold" to={latestLink}>{t('studies.openRun')}</Link>}
      <RequireWorkspaceWrite workspaceId={study.workspace_id} fallback={false}>
        <Button variant="secondary" disabled={actions.pending || (mode === 'live' && !online) || Boolean(latest &&
          ['PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'].includes(latest.status))} onClick={async () => {
          const run = await actions.start(study)
          if (run) navigate(`/studies/${study.id}/plan/${run.id}`)
        }}>{t('studies.startRun')}</Button>
      </RequireWorkspaceWrite>
    </div>
    {actions.error && <div className="w-full"><RequestFailure error={actions.error} /></div>}
  </li>
}
