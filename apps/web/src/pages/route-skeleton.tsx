import { useLocation } from 'react-router-dom'
import { Skeleton, StudyListSkeleton, TextSkeleton } from '../components/core'
import { useI18n } from '../hooks'
import { studyCard, studyGrid } from './study-layout'

type Layout = 'list' | 'form' | 'plan' | 'overview' | 'document' | 'evidence'

export function RouteSkeleton() {
  const { pathname } = useLocation()
  const last = pathname.split('/').pop()
  const layout: Layout = pathname === '/studies' ? 'list' : last === 'new' || last === 'edit' ? 'form'
    : pathname.includes('/plan/') ? 'plan' : last === 'evidence' ? 'evidence'
      : last === 'brief' || pathname.includes('/personas/') ? 'document' : 'overview'
  return <PageSkeleton layout={layout} />
}

export function PageSkeleton({ layout, bodyOnly = false }: { layout: Layout; bodyOnly?: boolean }) {
  const { t } = useI18n()
  const run = ['overview', 'document', 'evidence'].includes(layout)
  return <div role="status" aria-busy="true" aria-label={t(layout === 'list' || layout === 'form' ? 'studies.loading' : 'run.loading')} className="space-y-6">
    {!bodyOnly && <div aria-hidden="true" className="space-y-4">
      {run && <div className="flex flex-wrap gap-2 border-b border-border pb-3">
        {[0, 1, 2].map(item => <Skeleton key={item} className="h-11 w-20 rounded-full sm:w-32" />)}
      </div>}
      <div className="space-y-3 border-b border-border pb-6">
        {run && <Skeleton className="h-6 w-44 rounded-full" />}
        <Skeleton className="h-10 w-5/6 max-w-[23rem] lg:h-12" />
        <TextSkeleton lines={1} className="max-w-[33rem]" />
      </div>
    </div>}
    {layout === 'list' ? <StudyListSkeleton />
      : layout === 'form' || layout === 'plan' ? <div aria-hidden="true" className={studyGrid}>
        <div className={`${studyCard} space-y-4`}>
          <Skeleton className="h-6 w-48" />
          {[0, 1, 2, 3].map(item => <div key={item} className="space-y-2">
            <Skeleton className="h-4 w-28" /><Skeleton className={`${item === 2 && layout === 'form' ? 'h-20' : 'h-12'} w-full rounded-lg`} />
          </div>)}
        </div>
        <div className={studyCard}><TextSkeleton lines={5} /></div>
      </div>
      : layout === 'evidence' ? <div aria-hidden="true" className="space-y-4">
        <div className={`${studyCard} grid gap-3 sm:grid-cols-2`}>
          <Skeleton className="h-12 w-full rounded-lg" /><Skeleton className="h-12 w-full rounded-lg" />
        </div>
        <div className="grid gap-4 min-[1050px]:grid-cols-[minmax(250px,0.65fr)_minmax(0,1.35fr)]">
          <div className={studyCard}><TextSkeleton lines={8} /></div><div className={studyCard}><TextSkeleton lines={6} /></div>
        </div>
      </div>
      : layout === 'document' ? <div aria-hidden="true" className="mx-auto w-full max-w-720 space-y-4">
        <div className={studyCard}><TextSkeleton lines={5} /></div><div className={studyCard}><TextSkeleton lines={8} /></div>
      </div>
      : <div aria-hidden="true" className="space-y-4">
        <div className={studyCard}><TextSkeleton lines={2} /></div>
        <div className="grid gap-4 min-[1100px]:grid-cols-[minmax(0,1fr)_minmax(232px,0.43fr)]">
          <div className={`${studyCard} min-h-[21rem]`}><Skeleton className="mb-4 h-6 w-40" /><Skeleton className="h-64 w-full rounded-[14px]" /></div>
          <div className={studyCard}><TextSkeleton lines={7} /></div>
        </div>
      </div>}
  </div>
}
