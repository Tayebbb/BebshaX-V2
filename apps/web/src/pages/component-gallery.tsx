import { useState } from 'react'
import { z } from 'zod'
import { AppError } from '../api/errors'
import { RunStatusSchema, type Claim, type ClaimDetail, type RunStatus } from '../api/contract'
import { useGetClaim, useGetPanelStats, useListClaims } from '../api/hooks'
import { ClaimStamp, CitationViewer, Dialog, EmptyState, ErrorState, IntervalDisplay, PermissionState, RunLifecycleBadge, RunTimelineSkeleton, StudyListSkeleton, SuccessState, TextSkeleton, useToast } from '../components/core'
import { ActionMenu, FilterMenu, Tabs, ValidatedField } from '../components/core/controls'
import { Button } from '../components/ui'
import { useI18n } from '../hooks'
import { useSession } from '../session/context'

const demoRunId = 'run_DemoBN'
const fieldSchema = z.string().min(5)

function GalleryClaim({ claim }: { claim: Claim }) {
  const { t } = useI18n()
  const detail = useGetClaim({ path: { id: claim.id } })
  if (detail.error) return <ErrorState error={detail.error} retry={() => void detail.refetch()} />
  if (!detail.data) return <TextSkeleton lines={2} className="max-w-720 py-3" />
  const record: ClaimDetail = detail.data
  return (
    <article className="space-y-3 border-b border-border py-4">
      <ClaimStamp claim={record} />
      <p className="max-w-720 text-14">{record.text}</p>
      {record.citations.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {record.citations.map(citation => <CitationViewer key={citation.id} citation={citation} />)}
        </div>
      )}
      {record.citations.length === 0 && <p className="text-12 text-ink-2">{t('core.claim.noCitations')}</p>}
    </article>
  )
}

export function ComponentGallery() {
  const { t } = useI18n()
  const toast = useToast()
  const session = useSession()
  const claims = useListClaims({ path: { id: demoRunId } }, { enabled: session.status === 'ready' })
  const stats = useGetPanelStats({ path: { id: demoRunId } }, { enabled: session.status === 'ready' })
  const [selectedTypes, setSelectedTypes] = useState<string[]>([])
  const [fieldValue, setFieldValue] = useState(t('core.gallery.fieldValue'))
  const [invalidValue, setInvalidValue] = useState('')

  const intervalStats = stats.data?.stats.filter(stat => stat.kind === 'CI' || stat.kind === 'DELTA') ?? []
  const filterOptions = [
    { value: 'EVIDENCE', label: t('core.gallery.filterEvidence') },
    { value: 'SYNTHETIC', label: t('core.gallery.filterSynthetic') },
    { value: 'ASSUMPTION', label: t('core.gallery.filterAssumption') },
  ]
  const visibleClaims = claims.data?.items.filter(claim => selectedTypes.length === 0 || selectedTypes.includes(claim.type)) ?? []
  const runStatuses: (RunStatus | 'OTHER')[] = [...RunStatusSchema.options, 'OTHER']

  return (
    <div className="space-y-10">
      <header className="space-y-3 border-b border-border pb-5">
        <p className="text-12 text-ink-2">{t('core.gallery.description')}</p>
        <h1 className="font-display text-36 font-bold tracking-[-0.04em]">{t('core.gallery.title')}</h1>
      </header>

      <section className="space-y-4">
        <h2 className="font-display text-22 font-semibold">{t('core.gallery.claims')}</h2>
        <FilterMenu label={t('core.gallery.filterLabel')} options={filterOptions} selectedValues={selectedTypes} onSelectionChange={setSelectedTypes} />
        {claims.error != null && <ErrorState error={claims.error} retry={() => void claims.refetch()} />}
        {claims.isPending && <StudyListSkeleton />}
        {claims.data && visibleClaims.length === 0 && (
          <EmptyState title={t('core.gallery.emptyTitle')} description={t('core.gallery.emptyBody')} />
        )}
        {visibleClaims.map(claim => <GalleryClaim key={claim.id} claim={claim} />)}
      </section>

      <section className="space-y-4">
        <h2 className="font-display text-22 font-semibold">{t('core.gallery.intervals')}</h2>
        {stats.error != null && <ErrorState error={stats.error} retry={() => void stats.refetch()} />}
        {stats.isPending && <RunTimelineSkeleton />}
        {stats.data && intervalStats.length === 0 && (
          <EmptyState title={t('core.gallery.emptyTitle')} description={t('core.gallery.noIntervals')} />
        )}
        {intervalStats.map(stat => (
          <IntervalDisplay key={stat.id} label={t('core.citation.panelStat')} interval={stat.value} />
        ))}
      </section>

      <section className="space-y-4">
        <h2 className="font-display text-22 font-semibold">{t('core.gallery.states')}</h2>
        <EmptyState title={t('core.gallery.emptyTitle')} description={t('core.gallery.emptyBody')} />
        <SuccessState message={t('core.gallery.success')} />
        <PermissionState title={t('core.gallery.permissionTitle')} description={t('core.gallery.permissionBody')} />
        <ErrorState error={AppError.client('TIMEOUT')} retry={() => undefined} />
        <div className="space-y-5 border-t border-border pt-4">
          <h3 className="text-16 font-semibold">{t('studies.loading')}</h3>
          <StudyListSkeleton />
          <RunTimelineSkeleton />
        </div>
      </section>

      <section className="space-y-4 border-t border-border pt-5">
        <h2 className="font-display text-22 font-semibold">{t('core.gallery.interactions')}</h2>
        <div className="flex flex-wrap items-center gap-3">
          <Dialog
            trigger={<Button variant="secondary">{t('core.gallery.dialogOpen')}</Button>}
            title={t('core.gallery.dialogTitle')}
            description={t('core.gallery.dialogBody')}
          >
            <p className="text-14">{t('core.gallery.dialogBody')}</p>
          </Dialog>
          <ActionMenu
            label={t('core.gallery.menuLabel')}
            items={[{ value: 'open', label: t('core.gallery.menuItem') }]}
            onAction={() => toast.toast({ tone: 'info', title: t('core.gallery.menuItem') })}
          />
          <Button variant="secondary" onClick={() => toast.toast({ tone: 'success', title: t('core.gallery.toastSuccess'), message: t('core.gallery.toastSuccessBody') })}>
            {t('core.gallery.toastSuccess')}
          </Button>
          <Button variant="secondary" onClick={() => toast.toast({ tone: 'error', title: t('core.gallery.toastError'), message: t('core.gallery.toastErrorBody') })}>
            {t('core.gallery.toastError')}
          </Button>
        </div>
        <Tabs
          label={t('core.gallery.tabsLabel')}
          tabs={[
            { value: 'first', label: t('core.gallery.tabOne'), content: <p className="py-2 text-14">{t('core.gallery.tabOneBody')}</p> },
            { value: 'second', label: t('core.gallery.tabTwo'), content: <p className="py-2 text-14">{t('core.gallery.tabTwoBody')}</p> },
          ]}
        />
        <div className="grid gap-5 md:grid-cols-2">
          <ValidatedField
            label={t('core.gallery.fieldLabel')}
            value={fieldValue}
            onChange={setFieldValue}
            schema={fieldSchema}
            description={t('core.gallery.fieldDescription')}
            validateOnMount
            formatIssue={() => t('core.form.invalid')}
          />
          <ValidatedField
            label={t('core.gallery.fieldLabel')}
            value={invalidValue}
            onChange={setInvalidValue}
            schema={fieldSchema}
            description={t('core.gallery.fieldDescription')}
            validateOnMount
            formatIssue={() => t('core.form.invalid')}
          />
        </div>
      </section>

      <section className="space-y-4 border-t border-border pt-5">
        <h2 className="font-display text-22 font-semibold">{t('core.gallery.runStatuses')}</h2>
        <div className="flex flex-wrap gap-2">
          {runStatuses.map(status => <RunLifecycleBadge key={status} status={status} />)}
        </div>
      </section>
    </div>
  )
}
