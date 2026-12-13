import * as DialogPrimitive from '@radix-ui/react-dialog'
import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-react'
import { useId, useRef, useState, type FormEvent, type ReactNode } from 'react'
import { Link, useBeforeUnload, useBlocker, useNavigate, useParams } from 'react-router-dom'
import { resourceId, StudyCreateSchema, StudyPatchSchema, type Study, type Workspace } from '../api/contract'
import { apiError, asAppError } from '../api/errors'
import { useCreateStudy, useGetStudy, useListRuns, usePatchStudy } from '../api/hooks'
import { useRunActions } from '../api/run-actions'
import { Dialog, SuccessState, useToast } from '../components/core'
import { DecisionWizard, type WizardDraft } from '../components/decision-wizard'
import { PageSkeleton } from './route-skeleton'
import { RequestFailure } from '../components/integration'
import { Button } from '../components/ui'
import { useI18n } from '../hooks'
import type { Language, MessageKey } from '../i18n'
import { useSession } from '../session/context'
import { useOnline } from '../session/network'
import { StudyHeader, StudyPermission, StudyPrimaryButton, studyCard, studyGrid, studyInput, studyLink } from './study-layout'
import { StudySources } from './study-sources'

type ScenarioDraft = { key: string; id?: Study['scenarios'][number]['id']; label: string; description: string }
type Draft = {
  title: string; decision_question: string; context: string; lang: Language
  region: string; ageMin: string; ageMax: string; keywords: string; scenarios: ScenarioDraft[]
}

const studyId = resourceId('std')
const blankScenario = (): ScenarioDraft => ({ key: crypto.randomUUID(), label: '', description: '' })

function makeDraft(language: Language, study?: Study): Draft {
  return {
    title: study?.title ?? '', decision_question: study?.decision_question ?? '', context: study?.context ?? '',
    lang: study?.lang ?? language, region: study?.market.region ?? '', ageMin: String(study?.market.age_min ?? 18),
    ageMax: String(study?.market.age_max ?? 65), keywords: study?.market.occupation_keywords.join(', ') ?? '',
    scenarios: study ? study.scenarios.map(({ id, label, description }) => ({ key: id, id, label, description })) : [blankScenario()],
  }
}

function payload(draft: Draft) {
  return {
    title: draft.title.trim(), decision_question: draft.decision_question.trim(), context: draft.context,
    lang: draft.lang,
    market: {
      region: draft.region.trim(), age_min: Number(draft.ageMin), age_max: Number(draft.ageMax),
      occupation_keywords: draft.keywords.split(/[,،]/u).map(word => word.trim()).filter(Boolean),
    },
    scenarios: draft.scenarios.map(({ id, label, description }) => ({ id, label: label.trim(), description })),
  }
}

function validate(body: ReturnType<typeof payload>) {
  const result = StudyPatchSchema.safeParse(body)
  const errors = new Map<string, MessageKey>()
  if (!result.success) for (const issue of result.error.issues) {
    const key = issue.path.join('.')
    let message: MessageKey = issue.code === 'too_big' ? 'study.fieldLong' : 'study.fieldRequired'
    if (key === 'decision_question' && issue.code === 'too_small') message = 'study.questionHint'
    if (key.startsWith('market.age')) message = 'study.badAge'
    if (key.startsWith('market.occupation_keywords')) {
      errors.set('market.occupation_keywords', 'study.badKeywords')
    } else {
      errors.set(key, message)
    }
  }
  const labels = body.scenarios.map(item => item.label.toLocaleLowerCase(body.lang))
  labels.forEach((label, index) => {
    if (label && labels.indexOf(label) !== labels.lastIndexOf(label)) errors.set(`scenarios.${index}.label`, 'study.unique')
  })
  return errors
}

export function StudyFormPage({ edit = false }: { edit?: boolean }) {
  const { id } = useParams()
  const { t } = useI18n()
  const session = useSession()
  if (edit) {
    const parsed = studyId.safeParse(id)
    return parsed.success ? <EditStudy key={parsed.data} id={parsed.data} /> : <RequestFailure error={apiError('NOT_FOUND', 'Study unavailable.')} />
  }
  if (!session.canWrite() || !session.workspace) return <>
    <StudyHeader title={t('study.newTitle')} description={t('study.formHelp')} /><StudyPermission create />
  </>
  return <NewDecisionForm key={session.workspace.id} workspaceId={session.workspace.id} />
}

/**
 * NewDecisionForm is the full-page form of the New decision flow. It renders the
 * same DecisionWizard as the modal, so the wizard is the only place a founder
 * answers questions.
 */
function NewDecisionForm({ workspaceId }: { workspaceId: Workspace['id'] }) {
  const { t } = useI18n()
  const [step, setStep] = useState(1)
  const navigate = useNavigate()
  const create = useCreateStudy()
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<unknown>()

  async function submit(draft: WizardDraft) {
    if (working) return
    setWorking(true)
    setError(undefined)
    const named = draft.options.map(option => option.trim()).filter(Boolean)
    try {
      const record = await create.mutateAsync({
        path: { ws: workspaceId },
        body: {
          title: draft.business.trim(),
          decision_question: draft.question.trim(),
          context: `Stage: ${draft.stage}. ${draft.where.trim()}`,
          lang: 'en',
          market: {
            region: draft.where.trim(),
            age_min: 18,
            age_max: 65,
            occupation_keywords: [],
          },
          scenarios: named.map(label => ({ label, description: '' })),
        },
      })
      void navigate(`/studies/${record.id}/edit`, { replace: true })
    } catch (reason) {
      setError(reason)
    } finally {
      setWorking(false)
    }
  }

  return <article className="space-y-6">
    <StudyHeader title={t('study.newTitle')} description={t('study.formHelp')}
      action={<Link className={studyLink} to="/studies">{t('study.back')}</Link>} />
    {error != null && <RequestFailure error={error} />}
    <DecisionWizard
      step={step}
      onStepChange={setStep}
      onClose={() => void navigate('/studies')}
      onSubmit={submit}
      submitting={working}
    />
  </article>
}

function EditStudy({ id }: { id: Study['id'] }) {
  const query = useGetStudy({ path: { id } })
  if (query.error) return <RequestFailure error={query.error} retry={() => void query.refetch()} />
  if (!query.data) return <PageSkeleton layout="form" />
  return <StudyForm study={query.data} workspaceId={query.data.workspace_id} />
}

function StudyForm({ study, workspaceId }: { study?: Study; workspaceId: Workspace['id'] }) {
  const { t, language } = useI18n()
  const { toast } = useToast()
  const { canWrite, mode } = useSession()
  const online = useOnline()
  const writable = canWrite(workspaceId)
  const navigate = useNavigate()
  const create = useCreateStudy()
  const patch = usePatchStudy()
  const actions = useRunActions()
  const [saved, setSaved] = useState(study)
  const [initial, setInitial] = useState(() => makeDraft(language, study))
  const [draft, setDraft] = useState(initial)
  const [submitted, setSubmitted] = useState(false)
  const [working, setWorking] = useState(false)
  const [error, setError] = useState<unknown>()
  const [success, setSuccess] = useState(false)
  const busy = useRef(false)
  const allowNavigation = useRef(false)
  const form = useRef<HTMLFormElement>(null)
  const dirty = writable && JSON.stringify(draft) !== JSON.stringify(initial)
  const blocker = useBlocker(({ currentLocation, nextLocation }) =>
    !allowNavigation.current && (dirty || busy.current) && currentLocation.pathname !== nextLocation.pathname)
  useBeforeUnload(event => {
    if (!allowNavigation.current && (dirty || busy.current)) {
      event.preventDefault()
      event.returnValue = ''
    }
  })
  const runs = useListRuns({ path: { id: saved?.id ?? 'std_Unstored' }, query: { limit: 20 } }, { enabled: Boolean(saved) && writable })
  const active = runs.data?.items.find(run => ['PLANNING', 'AWAITING_APPROVAL', 'QUEUED', 'RUNNING', 'VERIFYING'].includes(run.status))
  const body = payload(writable ? draft : makeDraft(language, study))
  const errors = submitted ? validate(body) : new Map<string, MessageKey>()
  const versionConflict = Boolean(error && asAppError(error).code === 'VERSION_CONFLICT')
  const disabled = working || (!online && mode === 'live')
  const readDraft = writable ? draft : makeDraft(language, study)

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!writable || busy.current || disabled) return
    const createPlan = (event.nativeEvent as SubmitEvent).submitter?.getAttribute('value') === 'plan'
    setSubmitted(true)
    setSuccess(false)
    setError(undefined)
    if (validate(body).size) {
      requestAnimationFrame(() => form.current?.querySelector<HTMLElement>('[aria-invalid="true"]')?.focus())
      return
    }
    busy.current = true
    setWorking(true)
    try {
      let record = saved
      if (!record || dirty) {
        record = record
          ? await patch.mutateAsync({ path: { id: record.id }, body: StudyPatchSchema.parse(body), headers: { 'If-Match': record.version } })
          : await create.mutateAsync({ path: { ws: workspaceId }, body: StudyCreateSchema.parse(body) })
        setSaved(record)
        const clean = makeDraft(language, record)
        setDraft(clean)
        setInitial(clean)
        setSuccess(true)
        toast({ tone: 'success', title: t('study.saved') })
      }
      if (createPlan) {
        const run = await actions.start(record)
        if (!run) return
        allowNavigation.current = true
        void navigate(`/studies/${record.id}/plan/${run.id}`, { replace: !study })
      } else if (!study) {
        allowNavigation.current = true
        void navigate(`/studies/${record.id}/edit`, { replace: true })
      } else {
        setSuccess(true)
      }
    } catch (reason) {
      setError(reason)
    } finally {
      busy.current = false
      setWorking(false)
    }
  }

  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft(current => ({ ...current, [key]: value }))
    setSuccess(false)
  }

  function move(index: number, delta: number) {
    const scenarios = [...draft.scenarios]
    const [item] = scenarios.splice(index, 1)
    scenarios.splice(index + delta, 0, item)
    update('scenarios', scenarios)
  }

  const number = new Intl.NumberFormat(language)
  return <article className="space-y-6">
    <StudyHeader title={t(study ? writable ? 'study.editTitle' : 'study.view' : 'study.newTitle')} description={t('study.formHelp')}
      action={<Link className={studyLink} to="/studies">{t('study.back')}</Link>} />
    {!writable && <StudyPermission />}
    {blocker.state === 'blocked' && <DialogPrimitive.Root open onOpenChange={open => { if (!open) blocker.reset() }}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-50 bg-bg/80" />
        <DialogPrimitive.Content role="alertdialog" className={`${studyCard} fixed left-1/2 top-1/2 z-50 w-[calc(100%-2rem)] max-w-md -translate-x-1/2 -translate-y-1/2 space-y-4`}>
          <DialogPrimitive.Title className="text-22 font-semibold">{t('study.unsaved')}</DialogPrimitive.Title>
          <DialogPrimitive.Description className="text-14 text-ink-2">{t('study.unsavedHelp')}</DialogPrimitive.Description>
          <div className="flex flex-wrap gap-3">
            <DialogPrimitive.Close asChild><Button variant="secondary">{t('study.keep')}</Button></DialogPrimitive.Close>
            <Button variant="secondary" disabled={working} onClick={blocker.proceed}>{t('study.discard')}</Button>
          </div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>}
    <div className={studyGrid}>
      <div className="min-w-0 space-y-5">
        <form className="space-y-5" ref={form} noValidate onSubmit={save}>
          <fieldset disabled={!writable || working} className="min-w-0 space-y-5">
            <section className={`${studyCard} space-y-4`} aria-labelledby="study-decision">
              <h2 id="study-decision" className="text-22 font-semibold">{t('study.decision')}</h2>
              <Field label={t('study.title')} issue={errors.get('title')}>
                {attrs => <input {...attrs} required value={readDraft.title} maxLength={120} onChange={event => update('title', event.target.value)} />}
              </Field>
              <Field label={t('study.question')} hint={t('study.questionHint')} issue={errors.get('decision_question')}>
                {attrs => <textarea {...attrs} required rows={2} value={readDraft.decision_question} maxLength={500} onChange={event => update('decision_question', event.target.value)} />}
              </Field>
              <Field label={t('study.context')}>
                {attrs => <textarea {...attrs} rows={3} value={readDraft.context} maxLength={4000} onChange={event => update('context', event.target.value)} />}
              </Field>
              <Field label={t('study.language')}>
                {attrs => <select {...attrs} value={readDraft.lang} onChange={event => update('lang', event.target.value === 'bn' ? 'bn' : 'en')}>
                  <option value="en">{t('study.en')}</option><option value="bn">{t('study.bn')}</option>
                </select>}
              </Field>
            </section>
            <section className={`${studyCard} space-y-4`} aria-labelledby="study-scenarios">
              <div className="space-y-1">
                <h2 id="study-scenarios" className="text-22 font-semibold">{t('study.scenarios')}</h2>
                <p className="text-14 text-ink-2">{t('study.scenariosHelp')}</p>
              </div>
              {readDraft.scenarios.map((scenario, index) => <fieldset key={scenario.key} className="min-w-0 space-y-3 rounded-lg border border-border p-3 sm:p-4">
                <legend className="px-2 text-14 font-semibold">{t('study.scenario')} {number.format(index + 1)}</legend>
                {writable && <div className="flex flex-wrap justify-end gap-1">
                  <Button type="button" variant="ghost" className="w-11 px-0" aria-label={t('study.up')} disabled={index === 0} onClick={() => move(index, -1)}><ArrowUp size={17} /></Button>
                  <Button type="button" variant="ghost" className="w-11 px-0" aria-label={t('study.down')} disabled={index === draft.scenarios.length - 1} onClick={() => move(index, 1)}><ArrowDown size={17} /></Button>
                  <Button type="button" variant="ghost" className="w-11 px-0" aria-label={t('study.remove')} disabled={draft.scenarios.length === 1}
                    onClick={() => update('scenarios', draft.scenarios.filter(item => item.key !== scenario.key))}><Trash2 size={17} /></Button>
                </div>}
                <Field label={t('study.label')} issue={errors.get(`scenarios.${index}.label`)}>
                  {attrs => <input {...attrs} required value={scenario.label} onChange={event =>
                    update('scenarios', draft.scenarios.map(item => item.key === scenario.key ? { ...item, label: event.target.value } : item))} />}
                </Field>
                <Field label={t('study.description')}>
                  {attrs => <textarea {...attrs} rows={2} value={scenario.description} onChange={event =>
                    update('scenarios', draft.scenarios.map(item => item.key === scenario.key ? { ...item, description: event.target.value } : item))} />}
                </Field>
              </fieldset>)}
              {writable && <Button type="button" variant="secondary" className="gap-2" disabled={draft.scenarios.length === 3}
                onClick={() => update('scenarios', [...draft.scenarios, blankScenario()])}><Plus size={16} aria-hidden="true" />{t('study.add')}</Button>}
            </section>
            <section className={`${studyCard} space-y-4`} aria-labelledby="study-market">
              <h2 id="study-market" className="text-22 font-semibold">{t('study.market')}</h2>
              <Field label={t('study.region')} issue={errors.get('market.region')}>
                {attrs => <input {...attrs} required maxLength={80} value={readDraft.region} onChange={event => update('region', event.target.value)} />}
              </Field>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label={t('study.ageMin')} issue={errors.get('market.age_min')}>
                  {attrs => <input {...attrs} required type="number" min={18} max={95} value={readDraft.ageMin} onChange={event => update('ageMin', event.target.value)} />}
                </Field>
                <Field label={t('study.ageMax')} issue={errors.get('market.age_max')}>
                  {attrs => <input {...attrs} required type="number" min={18} max={95} value={readDraft.ageMax} onChange={event => update('ageMax', event.target.value)} />}
                </Field>
              </div>
              <Field label={t('study.occupations')} hint={t('study.occupationsHelp')} issue={errors.get('market.occupation_keywords')}>
                {attrs => <input {...attrs} value={readDraft.keywords} onChange={event => update('keywords', event.target.value)} />}
              </Field>
            </section>
          </fieldset>
          {errors.size > 0 && <p role="alert" className="text-14 font-semibold text-alarm">{t('study.invalid')}</p>}
          {error != null && <RequestFailure error={error} />}
          {versionConflict && study && <Dialog title={t('study.reload')} description={t('study.reloadHelp')}
            trigger={<Button type="button" variant="secondary">{t('study.reload')}</Button>}>
            <Button type="button" variant="secondary" onClick={() => {
              const fresh = makeDraft(language, study)
              setSaved(study)
              setDraft(fresh)
              setInitial(fresh)
              setError(undefined)
              setSubmitted(false)
            }}>{t('study.reload')}</Button>
          </Dialog>}
          {actions.error && <RequestFailure error={actions.error} />}
          {success && <SuccessState message={t('study.saved')} />}
          {writable && <div className="study-action-bar sticky bottom-0 z-10 flex flex-wrap gap-2 rounded-[14px] border border-border bg-surface p-3">
            <Button type="submit" variant="secondary" value="save" disabled={disabled || versionConflict || Boolean(study && !dirty)}>{t('study.save')}</Button>
            <StudyPrimaryButton type="submit" value="plan" disabled={disabled || versionConflict || Boolean(active)}>
              {t(saved && !dirty ? 'studies.startRun' : 'study.savePlan')}
            </StudyPrimaryButton>
          </div>}
        </form>
        {saved ? <StudySources id={saved.id} writable={writable} /> : <section className={studyCard}>
          <h2 className="text-22 font-semibold">{t('study.sourceTitle')}</h2><p className="mt-2 text-14 text-ink-2">{t('study.sourceSave')}</p>
        </section>}
      </div>
      <aside className={`${studyCard} space-y-4 min-[1050px]:sticky min-[1050px]:top-24`}>
        <h2 className="text-22 font-semibold">{t('study.summary')}</h2>
        <p className="break-words text-18 font-semibold">{readDraft.title.trim() || t('study.untitled')}</p>
        {readDraft.decision_question && <p className="break-words text-14 text-ink-2">{readDraft.decision_question}</p>}
        <ol className="list-inside list-decimal space-y-2 border-y border-border py-3 text-14 text-ink-2">
          {readDraft.scenarios.map((item, index) => <li key={item.key} className="break-words">{item.label.trim() || `${t('study.scenario')} ${number.format(index + 1)}`}</li>)}
        </ol>
        <p className="text-14 text-ink-2">{t(`study.${readDraft.lang}`)}{readDraft.region ? ` · ${readDraft.region}` : ''}</p>
        {active && <div className="space-y-2 text-14">
          <p className="text-ink-2">{t('study.activeHelp')}</p>
          <Link className={studyLink} to={['PLANNING', 'AWAITING_APPROVAL'].includes(active.status)
            ? `/studies/${saved?.id}/plan/${active.id}` : `/runs/${active.id}`}>{t('studies.openRun')}</Link>
        </div>}
      </aside>
    </div>
  </article>
}

type FieldAttrs = { id: string; className: string; 'aria-invalid'?: true; 'aria-describedby'?: string }
function Field({ label, hint, issue, children }: {
  label: string; hint?: string; issue?: MessageKey; children: (attrs: FieldAttrs) => ReactNode
}) {
  const id = useId()
  const { t } = useI18n()
  return <div className="space-y-1">
    <label htmlFor={id} className="block text-14 font-semibold">{label}</label>
    {children({ id, className: studyInput, 'aria-invalid': issue ? true : undefined, 'aria-describedby': issue || hint ? `${id}-detail` : undefined })}
    {(issue || hint) && <p id={`${id}-detail`} className={`text-12 ${issue ? 'text-alarm' : 'text-ink-2'}`}>{issue ? t(issue) : hint}</p>}
  </div>
}
