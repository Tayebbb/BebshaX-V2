import { CircleCheck, CircleDot, AlertTriangle, ShieldAlert, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { useI18n } from '../hooks'
import { cn } from '../lib'

/**
 * ClaimStampDemo is the landing page's Trust section: four stamps the visitor
 * can select to read exactly what each one promises.
 *
 * The stamp label is what the visitor reads; colour only reinforces it. The
 * demo never names a customer or quotes a person, because every stamp here
 * describes the product's own mechanics rather than social proof.
 */

type StampKind = 'evidence' | 'synthetic' | 'assumption' | 'alarm'

const STAMPS: { kind: StampKind; labelKey: string; bodyKey: string; Icon: LucideIcon }[] = [
  {
    kind: 'evidence',
    labelKey: 'about.type.evidence',
    bodyKey: 'about.type.evidence.body',
    Icon: CircleCheck,
  },
  {
    kind: 'synthetic',
    labelKey: 'about.type.synthetic',
    bodyKey: 'about.type.synthetic.body',
    Icon: CircleDot,
  },
  {
    kind: 'assumption',
    labelKey: 'about.type.assumption',
    bodyKey: 'about.type.assumption.body',
    Icon: AlertTriangle,
  },
  {
    kind: 'alarm',
    labelKey: 'about.type.alarm',
    bodyKey: 'about.type.alarm.body',
    Icon: ShieldAlert,
  },
]

export function ClaimStampDemo() {
  const { t } = useI18n()
  const [active, setActive] = useState<StampKind>('evidence')
  const current = STAMPS.find(stamp => stamp.kind === active) ?? STAMPS[0]

  return <div className="claim-stamp-demo space-y-4">
    <div className="flex flex-wrap gap-2" role="tablist" aria-label={t('landing.trust.demo.title')}>
      {STAMPS.map(({ kind, labelKey, Icon }) => {
        const selected = kind === active
        return <button
          key={kind}
          type="button"
          role="tab"
          id={`stamp-tab-${kind}`}
          aria-selected={selected}
          aria-controls={`stamp-panel-${kind}`}
          tabIndex={selected ? 0 : -1}
          onClick={() => setActive(kind)}
          onKeyDown={event => {
            const index = STAMPS.findIndex(stamp => stamp.kind === active)
            if (event.key === 'ArrowRight' || event.key === 'ArrowDown') {
              event.preventDefault()
              const next = STAMPS[(index + 1) % STAMPS.length]
              setActive(next.kind)
              document.getElementById(`stamp-tab-${next.kind}`)?.focus()
            }
            if (event.key === 'ArrowLeft' || event.key === 'ArrowUp') {
              event.preventDefault()
              const previous = STAMPS[(index - 1 + STAMPS.length) % STAMPS.length]
              setActive(previous.kind)
              document.getElementById(`stamp-tab-${previous.kind}`)?.focus()
            }
          }}
          className={cn(
            'ledger-control inline-flex min-h-11 items-center gap-2 rounded-full border px-4 text-14 font-semibold',
            selected ? 'border-ink bg-surface-2 text-ink' : 'border-border bg-surface text-ink-2 hover:border-ink',
          )}
        >
          <Icon size={16} strokeWidth={1.5} aria-hidden="true" />
          {t(labelKey as 'about.type.evidence')}
        </button>
      })}
    </div>
    <div
      role="tabpanel"
      id={`stamp-panel-${current.kind}`}
      aria-labelledby={`stamp-tab-${current.kind}`}
      tabIndex={0}
      className="rounded-[14px] border border-border bg-surface p-4 sm:p-5"
    >
      <p className="text-14 font-semibold">{t(current.bodyKey as 'about.type.evidence.body')}</p>
    </div>
  </div>
}
