import { Check, Plus, Trash2 } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { useI18n } from '../hooks'
import { cn } from '../lib'
import { WizardShell } from './core/wizard'
import { Button } from './ui'

const STORAGE_KEY = 'bebshax.decision-draft.v1'

export type WizardDecisionKind = 'pricing' | 'launch' | 'channel' | 'hire' | 'other'
export type WizardBusinessStage = 'idea' | 'testing' | 'running'

export type WizardDraft = {
  business: string
  where: string
  stage: WizardBusinessStage
  question: string
  kind: WizardDecisionKind
  options: string[]
}

const emptyWizardDraft = (): WizardDraft => ({
  business: '',
  where: '',
  stage: 'idea',
  question: '',
  kind: 'pricing',
  options: ['', ''],
})

// The decision kinds are option cards with a smart default pre-selected, so a
// founder only has to change the one that is wrong.
const decisionKinds: WizardDecisionKind[] = ['pricing', 'launch', 'channel', 'hire', 'other']
const businessStages: WizardBusinessStage[] = ['idea', 'testing', 'running']

function readDraft(): WizardDraft {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) return emptyWizardDraft()
    const parsed = JSON.parse(raw) as Partial<WizardDraft>
    const base = emptyWizardDraft()
    return {
      business: typeof parsed.business === 'string' ? parsed.business : base.business,
      where: typeof parsed.where === 'string' ? parsed.where : base.where,
      stage: businessStages.includes(parsed.stage as WizardBusinessStage) ? parsed.stage! : base.stage,
      question: typeof parsed.question === 'string' ? parsed.question : base.question,
      kind: decisionKinds.includes(parsed.kind as WizardDecisionKind) ? parsed.kind! : base.kind,
      options: Array.isArray(parsed.options) && parsed.options.length
        ? parsed.options.filter((item): item is string => typeof item === 'string').slice(0, 3)
        : base.options,
    }
  } catch {
    return emptyWizardDraft()
  }
}

/**
 * DecisionWizard is the Twin-style question flow: one question per step, a
 * labelled step indicator, option cards with a smart default, and Back / Reset /
 * Close / Continue. Answers persist to localStorage so closing the wizard never
 * loses work.
 */
export function DecisionWizard({
  step,
  onStepChange,
  onClose,
  onSubmit,
  submitting,
}: {
  step: number
  onStepChange: (step: number) => void
  onClose: () => void
  onSubmit: (draft: WizardDraft) => void
  submitting?: boolean
}) {
  const { t } = useI18n()
  const [draft, setDraft] = useState<WizardDraft>(() => readDraft())
  const total = 4
  useEffect(() => {
    try {
      window.localStorage.setItem(STORAGE_KEY, JSON.stringify(draft))
    } catch {
      // A blocked storage quota must not break the wizard.
    }
  }, [draft])

  const update = <K extends keyof WizardDraft>(key: K, value: WizardDraft[K]) =>
    setDraft(current => ({ ...current, [key]: value }))

  const options = draft.options
  const setOption = (index: number, value: string) =>
    update('options', options.map((item, position) => (position === index ? value : item)))

  const namedOptions = options.filter(option => option.trim().length > 0)
  const canContinue = useMemo(() => {
    if (step === 1) return draft.business.trim().length > 0 && draft.where.trim().length > 0
    if (step === 2) return draft.question.trim().length > 0
    if (step === 3) return namedOptions.length >= 1
    return true
  }, [draft, namedOptions.length, step])

  const stepMeta = [
    { title: t('wizard.step.business'), help: t('wizard.step.businessHelp') },
    { title: t('wizard.step.decision'), help: t('wizard.step.decisionHelp') },
    { title: t('wizard.step.options'), help: t('wizard.step.optionsHelp') },
    { title: t('wizard.step.plan'), help: t('wizard.step.planHelp') },
  ][step - 1]

  const goNext = () => {
    if (step < total) onStepChange(step + 1)
    else onSubmit(draft)
  }

  return <WizardShell
    title={t('wizard.title')}
    step={step}
    total={total}
    stepTitle={stepMeta.title}
    stepHelp={stepMeta.help}
    onBack={step > 1 ? () => onStepChange(step - 1) : undefined}
    onReset={() => {
      const fresh = emptyWizardDraft()
      setDraft(fresh)
      onStepChange(1)
    }}
    onClose={onClose}
    backLabel={t('wizard.back')}
    resetLabel={t('wizard.reset')}
    closeLabel={t('wizard.close')}
    continueLabel={step === total ? t('wizard.finish') : t('wizard.continue')}
    continueDisabled={!canContinue || submitting}
    onContinue={goNext}
  >
    {step === 1 && <div className="space-y-4">
      <label className="block space-y-1">
        <span className="block text-14 font-semibold">{t('wizard.business.title')}</span>
        <input className="study-input w-full rounded-lg border border-border bg-bg px-3 py-2 text-14 text-ink"
          value={draft.business} onChange={event => update('business', event.target.value)} />
      </label>
      <label className="block space-y-1">
        <span className="block text-14 font-semibold">{t('wizard.business.where')}</span>
        <input className="study-input w-full rounded-lg border border-border bg-bg px-3 py-2 text-14 text-ink"
          value={draft.where} onChange={event => update('where', event.target.value)} />
      </label>
      <fieldset className="space-y-2">
        <legend className="text-14 font-semibold">{t('wizard.business.stage')}</legend>
        <div className="grid gap-2 sm:grid-cols-3">
          {businessStages.map(stage => <OptionCard key={stage}
            selected={draft.stage === stage}
            onSelect={() => update('stage', stage)}
            label={t(`wizard.business.stage${stage.charAt(0).toUpperCase()}${stage.slice(1)}` as 'wizard.business.stageIdea')}
          />)}
        </div>
      </fieldset>
    </div>}

    {step === 2 && <div className="space-y-4">
      <label className="block space-y-1">
        <span className="block text-14 font-semibold">{t('wizard.decision.question')}</span>
        <textarea className="study-input w-full rounded-lg border border-border bg-bg px-3 py-2 text-14 text-ink"
          rows={3} value={draft.question} onChange={event => update('question', event.target.value)} />
      </label>
      <fieldset className="space-y-2">
        <legend className="text-14 font-semibold">{t('wizard.decision.kind')}</legend>
        <div className="grid gap-2 sm:grid-cols-2">
          {decisionKinds.map(kind => <OptionCard key={kind}
            selected={draft.kind === kind}
            onSelect={() => update('kind', kind)}
            label={t(`wizard.decision.${kind}` as 'wizard.decision.pricing')}
          />)}
        </div>
      </fieldset>
    </div>}

    {step === 3 && <div className="space-y-3">
      <p className="text-14 text-ink-2">{t('wizard.options.question')}</p>
      {options.map((option, index) => <div key={index} className="flex items-end gap-2">
        <label className="block min-w-0 flex-1 space-y-1">
          <span className="block text-12 text-ink-2">{t('wizard.plan.scenarios')} {index + 1}</span>
          <input className="study-input w-full rounded-lg border border-border bg-bg px-3 py-2 text-14 text-ink"
            value={option} onChange={event => setOption(index, event.target.value)} />
        </label>
        {options.length > 1 && <Button type="button" variant="ghost" className="w-11 px-0"
          aria-label={t('wizard.options.remove')} onClick={() => update('options', options.filter((_, position) => position !== index))}>
          <Trash2 size={17} />
        </Button>}
      </div>)}
      {options.length < 3 && <Button type="button" variant="secondary" className="gap-2"
        onClick={() => update('options', [...options, ''])}>
        <Plus size={16} aria-hidden="true" />{t('wizard.options.add')}
      </Button>}
    </div>}

    {step === 4 && <div className="space-y-3">
      <p className="text-14 text-ink-2">{t('wizard.plan.question')}</p>
      <dl className="divide-y divide-border rounded-[14px] border border-border">
        <SummaryRow label={t('wizard.business.title')} value={draft.business} />
        <SummaryRow label={t('wizard.business.where')} value={draft.where} />
        <SummaryRow label={t('wizard.business.stage')} value={t(`wizard.business.stage${draft.stage.charAt(0).toUpperCase()}${draft.stage.slice(1)}` as 'wizard.business.stageIdea')} />
        <SummaryRow label={t('wizard.decision.question')} value={draft.question} />
        <SummaryRow label={t('wizard.decision.kind')} value={t(`wizard.decision.${draft.kind}` as 'wizard.decision.pricing')} />
        <SummaryRow label={t('wizard.plan.scenarios')} value={namedOptions.join(' · ')} />
      </dl>
      <p className="text-12 text-ink-2">{t('wizard.plan.note')}</p>
    </div>}
  </WizardShell>
}

function OptionCard({ selected, onSelect, label }: { selected: boolean; onSelect: () => void; label: string }) {
  return <button type="button" role="radio" aria-checked={selected}
    onClick={onSelect}
    className={cn(
      'flex min-h-11 items-center justify-between gap-2 rounded-[14px] border px-4 text-start text-14 font-semibold transition-colors',
      selected ? 'border-accent bg-surface text-ink' : 'border-border bg-surface text-ink-2 hover:border-ink',
    )}>
    <span>{label}</span>
    {selected && <Check size={16} strokeWidth={2} className="shrink-0 text-accent" aria-hidden="true" />}
  </button>
}

function SummaryRow({ label, value }: { label: string; value: string }) {
  return <div className="grid gap-1 px-4 py-3 sm:grid-cols-[10rem_1fr] sm:gap-4">
    <dt className="text-12 text-ink-2">{label}</dt>
    <dd className="break-words text-14 font-semibold text-ink">{value || '—'}</dd>
  </div>
}
