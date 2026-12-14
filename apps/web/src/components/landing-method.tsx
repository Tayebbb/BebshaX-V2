import { ArrowRight, FileCheck2, Search, ShieldCheck } from 'lucide-react'
import { Suspense, lazy, useEffect, useState } from 'react'
import { useI18n } from '../hooks'

/**
 * The Decision graph pulls in React Flow, which is far larger than the rest
 * of the landing page put together. Loading it as its own chunk keeps that
 * weight out of the bundle the browser has to parse before the first paint,
 * so the hero photograph is not held back by a graph further down the page.
 */
const DecisionGraph = lazy(() =>
  import('./decision-graph').then(module => ({ default: module.DecisionGraph })),
)

/**
 * DeferGraph loads the graph in its own chunk, after the page has painted.
 *
 * React Flow is the single heaviest dependency on the landing page: about
 * 230 KB of JavaScript plus the API and D3 chunks it pulls in. `React.lazy`
 * on its own is not enough, because the import fires as soon as the component
 * renders, and the landing page renders it during the first pass. That
 * competes with the hero photograph for the same bandwidth and the same
 * throttled CPU, and it pushed the Largest Contentful Paint past its
 * 2.5-second budget.
 *
 * The graph sits in the fourth section of the landing page, well below the
 * fold, so nothing is lost by letting the browser paint the hero first and
 * mounting the graph afterwards. The gate waits for a paint rather than for
 * an idle callback: on a slow connection the main thread is idle for a
 * long time while the bundle downloads, so an idle callback fires long
 * before the hero is on screen and the graph competes with it for the same
 * bandwidth. Waiting for two animation frames means the browser has painted
 * the hero, and the graph then loads without holding the paint back.
 *
 * The gate is time-based, not scroll-based: the graph mounts on every page
 * load regardless of where the visitor has scrolled, so it is never missing
 * from the DOM.
 *
 * The gate is also viewport-based. The graph is hidden below the medium
 * breakpoint, because a phone screen has no room for a diagram that is four
 * hundred pixels tall. A graph that is not on the screen is not worth
 * downloading, and React Flow is the heaviest dependency the landing page
 * has. A phone reader was paying for it on every visit.
 */
function DeferGraph() {
  const [ready, setReady] = useState(false)

  useEffect(() => {
    // The graph is only shown on a wide screen. A phone reader is not asked
    // to download it. The screen is watched, so a reader who widens the
    // window still gets the graph.
    const wide = window.matchMedia('(min-width: 640px)')
    if (!wide.matches) return
    let frame = 0
    let timer = 0
    // Two animation frames run after the browser has painted the current
    // frame, so the hero is on screen before the graph starts loading.
    const afterPaint = () => {
      frame = requestAnimationFrame(() => {
        frame = requestAnimationFrame(() => {
          timer = window.setTimeout(() => setReady(true), 200)
        })
      })
    }
    afterPaint()
    wide.addEventListener('change', afterPaint)
    return () => {
      wide.removeEventListener('change', afterPaint)
      cancelAnimationFrame(frame)
      window.clearTimeout(timer)
    }
  }, [])

  if (!ready) {
    // The placeholder reserves the graph's height so the lazy chunk does not
    // shift the content below it when it arrives.
    return <div className="hidden h-[400px] sm:block" aria-hidden="true" />
  }

  return (
    // The placeholder reserves the graph's height so the lazy chunk does not
    // shift the content below it when it arrives.
    <Suspense fallback={<div className="hidden h-[400px] sm:block" aria-hidden="true" />}>
      <DecisionGraph />
    </Suspense>
  )
}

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
        <DeferGraph />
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
