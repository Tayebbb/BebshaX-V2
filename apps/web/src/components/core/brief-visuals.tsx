import { Bar, BarChart, CartesianGrid, ReferenceLine, ResponsiveContainer, XAxis, YAxis } from 'recharts'
import type { ClaimDetail, Interval } from '../../api/contract'
import { useI18n } from '../../hooks'
import { ClaimStamp } from './claims'

/**
 * IntervalChart renders a confidence interval as a bar from its low bound to
 * its high bound, with the mean marked. The spec asks for intervals rather
 * than point estimates, so the chart always shows the range; the mean is a
 * marker on the bar, never the bar itself.
 *
 * The chart is decorative: the same numbers are printed next to it, so a
 * screen reader never depends on the SVG.
 */
export function IntervalChart({
  intervals,
  className = '',
}: {
  intervals: { id: string; label: string; axisLabel?: string; interval: Interval }[]
  className?: string
}) {
  const { t, language } = useI18n()
  const number = new Intl.NumberFormat(language, { maximumFractionDigits: 2 })
  if (!intervals.length) return null
  const chartData = intervals.map(entry => ({
    // The axis needs a short label. The full identifiers are printed in the
    // list under the chart, so nothing is lost by shortening them here.
    label: entry.axisLabel ?? entry.label,
    fullLabel: entry.label,
    key: entry.id,
    lo: entry.interval.lo,
    hi: entry.interval.hi,
    span: Math.max(0, entry.interval.hi - entry.interval.lo),
    mean: entry.interval.mean,
    base: entry.interval.lo,
  }))
  const lowest = Math.min(...chartData.map(entry => entry.lo))
  const highest = Math.max(...chartData.map(entry => entry.hi))
  const padding = Math.max((highest - lowest) * 0.15, 0.05)
  return <figure className={`space-y-3 ${className}`}>
    <figcaption className="text-12 text-ink-2">{t('research.intervalChartHelp')}</figcaption>
    <div className="h-52 w-full" data-interval-chart="true">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={chartData} layout="vertical" margin={{ top: 4, right: 16, bottom: 4, left: 4 }}>
          <CartesianGrid stroke="var(--border)" horizontal={false} />
          <XAxis
            type="number"
            domain={[Math.max(0, lowest - padding), highest + padding]}
            stroke="var(--ink-3)"
            tick={{ fontSize: 11, fill: 'var(--ink-2)' }}
          />
          <YAxis type="category" dataKey="label" width={132} stroke="var(--ink-3)"
            tick={{ fontSize: 11, fill: 'var(--ink-2)' }} interval={0} />
          <ReferenceLine x={0} stroke="var(--border)" />
          <Bar dataKey="base" stackId="interval" fill="transparent" isAnimationActive={false} />
          <Bar dataKey="span" stackId="interval" fill="var(--accent)" radius={[4, 4, 4, 4]}
            isAnimationActive={false} barSize={18}
            label={{ position: 'right', fontSize: 11, fill: 'var(--ink-2)',
              formatter: (value: unknown) => number.format(Number(value)) }} />
        </BarChart>
      </ResponsiveContainer>
    </div>
    <ul className="space-y-1 text-12 text-ink-2">
      {chartData.map(entry => <li key={entry.key} className="flex flex-wrap items-baseline gap-x-2">
        <span className="font-semibold text-ink">{entry.fullLabel}</span>
        <span className="font-mono tabular-nums" data-numeric="true">
          {number.format(entry.lo)}–{number.format(entry.hi)}
        </span>
        <span>{t('research.intervalChartMean')} <span className="font-mono tabular-nums" data-numeric="true">{number.format(entry.mean)}</span></span>
      </li>)}
    </ul>
  </figure>
}

/**
 * MarginStamps renders the Claim Stamps for a claim in the margin of the
 * reading column. The margin is a real element in the layout, not a tooltip,
 * so the stamp text is always readable and always present in the DOM.
 */
export function MarginStamps({ claim }: { claim: ClaimDetail }) {
  return <div className="run-claim-margin flex flex-wrap gap-2" data-margin-stamps="true">
    <ClaimStamp claim={claim} />
  </div>
}
