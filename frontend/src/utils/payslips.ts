/** Used until the configured holidays (Settings → Payslips) have loaded. */
export const DEFAULT_HOLIDAYS = ['01-26', '08-15', '10-02']

export interface PayslipPeriod {
  month: string
  label: string
  workingDays: number
  calendarDays: number
}

function utcDate(year: number, month: number, day: number): Date {
  const date = new Date(0)
  date.setUTCFullYear(year, month - 1, day)
  return date
}

export function payslipPeriods(startMonth: string, endMonth: string, holidays: readonly string[] = DEFAULT_HOLIDAYS): PayslipPeriod[] | null {
  const holidaySet = new Set(holidays)
  if (!/^\d{4}-(0[1-9]|1[0-2])$/.test(startMonth) || !/^\d{4}-(0[1-9]|1[0-2])$/.test(endMonth) || startMonth > endMonth) return null

  const [startYear, startNumber] = startMonth.split('-').map(Number)
  const [endYear, endNumber] = endMonth.split('-').map(Number)
  if (startYear < 1 || endYear < 1) return null
  const count = (endYear - startYear) * 12 + endNumber - startNumber + 1
  if (count > 100) return null

  const periods: PayslipPeriod[] = []
  for (let offset = 0; offset < count; offset += 1) {
    const index = startYear * 12 + startNumber - 1 + offset
    const year = Math.floor(index / 12)
    const month = index % 12 + 1
    const lastDay = utcDate(year, month + 1, 0).getUTCDate()
    let workingDays = 0
    for (let day = 1; day <= lastDay; day += 1) {
      const date = utcDate(year, month, day)
      const holiday = `${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
      if (date.getUTCDay() !== 0 && date.getUTCDay() !== 6 && !holidaySet.has(holiday)) workingDays += 1
    }
    const monthValue = `${year}-${String(month).padStart(2, '0')}`
    const label = new Intl.DateTimeFormat('en-IN', { month: 'short', year: 'numeric', timeZone: 'UTC' }).format(utcDate(year, month, 1))
    periods.push({ month: monthValue, label, workingDays, calendarDays: lastDay })
  }
  return periods
}
