import { useId, useState } from 'react'
import { niceTicks } from '../utils/chart'

/**
 * Single-series column chart for daily counts.
 *
 * Marks: bars at most 24px wide with a 4px rounded top and a square baseline, 2px of surface between neighbours, hairline solid gridlines.
 * Labels: only the peak is labelled on the chart; every value is in the tooltip (hover or keyboard focus) and in the table view.
 * Text uses text colours, never the data colour (--viz-series is only used for marks).
 */
const W = 560
const H = 150
const PAD = { l: 34, r: 8, t: 20, b: 24 }
const BAR_MAX = 24
const GAP = 2

const dayLabel = (iso: string, long: boolean) => {
  const d = new Date(`${iso}T00:00:00`)
  return long ? d.toLocaleDateString(undefined, { day: 'numeric', month: 'short' }) : d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric' })
}

export function BarChart({ title, unit, days, values, loading }: { title: string; unit: string; days: string[]; values: number[]; loading?: boolean }) {
  const [hover, setHover] = useState<number | null>(null)
  const [table, setTable] = useState(false)
  const id = useId()
  const total = values.reduce((a, b) => a + b, 0)
  const max = Math.max(0, ...values)
  const ticks = niceTicks(max)
  const top = ticks[ticks.length - 1] || 1
  const plotW = W - PAD.l - PAD.r
  const plotH = H - PAD.t - PAD.b
  const slot = plotW / Math.max(1, days.length)
  const barW = Math.min(BAR_MAX, Math.max(2, slot - GAP))
  const y = (v: number) => PAD.t + plotH - (v / top) * plotH
  const peak = max > 0 ? values.indexOf(max) : -1
  const long = days.length > 14
  const every = Math.ceil(days.length / 7)
  const unitLabel = (n: number) => `${n.toLocaleString()} ${n === 1 ? unit : `${unit}s`}`
  const summary = `${title}: ${unitLabel(total)} over ${days.length} days${peak >= 0 ? `, busiest on ${dayLabel(days[peak], true)} with ${max}` : ''}.`

  return (
    <figure className={`rounded-xl border border-slate-200 bg-white p-4 shadow-card transition-opacity ${loading ? 'opacity-60' : ''}`}>
      <figcaption className="flex items-baseline justify-between gap-3">
        <span className="text-sm font-semibold text-slate-800">{title}</span>
        <span className="text-xs text-slate-500"><span className="text-base font-semibold text-slate-900">{total.toLocaleString()}</span> in {days.length} days</span>
      </figcaption>

      {table ? (
        <div className="mt-3 max-h-44 overflow-auto rounded-lg border border-slate-200">
          <table className="min-w-full text-left text-sm">
            <thead className="sticky top-0 bg-slate-50 text-xs uppercase tracking-wide text-slate-500"><tr><th className="px-3 py-1.5 font-medium">Day</th><th className="px-3 py-1.5 text-right font-medium">{unit}s</th></tr></thead>
            <tbody className="divide-y divide-slate-100">{days.map((d, i) => <tr key={d}><td className="px-3 py-1.5 text-slate-700">{dayLabel(d, true)}</td><td className="px-3 py-1.5 text-right tabular-nums text-slate-900">{values[i]}</td></tr>)}</tbody>
          </table>
        </div>
      ) : (
        <div className="relative mt-2" onMouseLeave={() => setHover(null)}>
          <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-labelledby={`${id}-t`} className="block w-full [--viz-series:theme(colors.brand.600)]">
            <title id={`${id}-t`}>{summary}</title>
            {ticks.map((t) => (
              <g key={t}>
                <line x1={PAD.l} x2={W - PAD.r} y1={y(t)} y2={y(t)} stroke="#e2e8f0" strokeWidth={1} />
                <text x={PAD.l - 6} y={y(t) + 3.5} textAnchor="end" fontSize={10} fill="#64748b">{t.toLocaleString()}</text>
              </g>
            ))}
            {values.map((v, i) => {
              const cx = PAD.l + slot * i + slot / 2
              const h = v > 0 ? Math.max(3, (v / top) * plotH) : 0
              const r = Math.min(4, barW / 2, h)
              const x0 = cx - barW / 2
              const yTop = PAD.t + plotH - h
              return (
                <g key={days[i]}>
                  {h > 0 && (
                    <path fill="var(--viz-series)" opacity={hover === null || hover === i ? 1 : 0.55}
                      d={`M${x0},${PAD.t + plotH} V${yTop + r} Q${x0},${yTop} ${x0 + r},${yTop} H${x0 + barW - r} Q${x0 + barW},${yTop} ${x0 + barW},${yTop + r} V${PAD.t + plotH} Z`} />
                  )}
                  {i === peak && <text x={cx} y={yTop - 5} textAnchor="middle" fontSize={11} fontWeight={600} fill="#334155">{v}</text>}
                  {(i % every === 0 || i === days.length - 1) && <text x={cx} y={H - 7} textAnchor="middle" fontSize={10} fill="#64748b">{dayLabel(days[i], long)}</text>}
                  {/* the whole slot is the hit target, not just the painted bar */}
                  <rect x={PAD.l + slot * i} y={PAD.t} width={slot} height={plotH + 4} fill="transparent" tabIndex={0} role="img" aria-label={`${dayLabel(days[i], true)}: ${unitLabel(v)}`}
                    onMouseEnter={() => setHover(i)} onFocus={() => setHover(i)} onBlur={() => setHover(null)} className="outline-none focus-visible:stroke-brand-600 focus-visible:stroke-2" />
                </g>
              )
            })}
            <line x1={PAD.l} x2={W - PAD.r} y1={PAD.t + plotH} y2={PAD.t + plotH} stroke="#cbd5e1" strokeWidth={1} />
          </svg>
          {hover !== null && (
            <div role="tooltip" className="pointer-events-none absolute -top-1 z-10 -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs shadow-lg"
              style={{ left: `${((PAD.l + slot * hover + slot / 2) / W) * 100}%` }}>
              <div className="flex items-center gap-1.5"><span aria-hidden="true" className="h-0.5 w-3 rounded bg-brand-600" /><span className="text-sm font-semibold text-slate-900">{values[hover].toLocaleString()}</span></div>
              <div className="text-slate-500">{dayLabel(days[hover], true)}</div>
            </div>
          )}
        </div>
      )}
      <button type="button" onClick={() => setTable((t) => !t)} className="mt-1 text-xs text-brand-600 hover:underline">{table ? 'Show chart' : 'Show as table'}</button>
    </figure>
  )
}
