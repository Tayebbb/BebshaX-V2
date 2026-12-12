import { ArrowRight, FileCheck2, Search, ShieldCheck } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useI18n } from './hooks'
import { MarketingShell } from './components/shell'
import { Button, Chip } from './components/ui'
import { RequestFailure, RequireWorkspaceWrite } from './components/integration'
import { useListStudies } from './api/hooks'
import { useRunActions } from './api/run-actions'
import { useSession } from './session/context'
import { useOnline } from './session/network'
import type { StudySummary, Workspace } from './api/contract'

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

        <h1 className="mt-6 font-display text-36 font-bold tracking-[-0.04em] text-ink md:text-48">{t('about.title')}</h1>
        <p className="mt-6 font-ui text-18 leading-8 text-ink-2">{t('about.body')}</p>
      </section>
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
