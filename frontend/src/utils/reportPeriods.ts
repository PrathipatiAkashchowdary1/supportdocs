/** Relative report periods ("Last month") worked out from today's date in the viewer's own time zone. */
export type Period = 'all' | 'today' | 'last_7_days' | 'last_30_days' | 'this_month' | 'last_month' | 'this_quarter' | 'this_year' | 'last_year' | 'custom'

export const PERIODS: { value: Period; label: string }[] = [
  { value: 'all', label: 'All time' },
  { value: 'today', label: 'Today' },
  { value: 'last_7_days', label: 'Last 7 days' },
  { value: 'last_30_days', label: 'Last 30 days' },
  { value: 'this_month', label: 'This month' },
  { value: 'last_month', label: 'Last month' },
  { value: 'this_quarter', label: 'This quarter' },
  { value: 'this_year', label: 'This year' },
  { value: 'last_year', label: 'Last year' },
  { value: 'custom', label: 'Custom range' },
]

const pad = (n: number) => String(n).padStart(2, '0')
/** YYYY-MM-DD from the local calendar date (not toISOString, which is UTC and can be a day off). */
export const isoDay = (d: Date): string => `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`

/** The first and last day (inclusive, YYYY-MM-DD) of a relative period, or empty strings for "all" and "custom". */
export function periodRange(period: Period, today: Date = new Date()): { from: string; to: string } {
  const y = today.getFullYear()
  const m = today.getMonth()
  const day = (yy: number, mm: number, dd: number) => isoDay(new Date(yy, mm, dd))  // Date normalises overflow, e.g. month -1 or day 0
  switch (period) {
    case 'today': return { from: isoDay(today), to: isoDay(today) }
    case 'last_7_days': return { from: day(y, m, today.getDate() - 6), to: isoDay(today) }
    case 'last_30_days': return { from: day(y, m, today.getDate() - 29), to: isoDay(today) }
    case 'this_month': return { from: day(y, m, 1), to: day(y, m + 1, 0) }
    case 'last_month': return { from: day(y, m - 1, 1), to: day(y, m, 0) }
    case 'this_quarter': { const q = Math.floor(m / 3) * 3; return { from: day(y, q, 1), to: day(y, q + 3, 0) } }
    case 'this_year': return { from: day(y, 0, 1), to: day(y, 11, 31) }
    case 'last_year': return { from: day(y - 1, 0, 1), to: day(y - 1, 11, 31) }
    default: return { from: '', to: '' }
  }
}
