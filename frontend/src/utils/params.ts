export const PARAM_FIELDS: { key: string; label: string; placeholder?: string }[] = [
  { key: 'resignation_date', label: 'Resignation date', placeholder: 'DD-MM-YYYY' },
  { key: 'salary_effective_date', label: 'Salary effective date', placeholder: 'DD-MM-YYYY' },
  { key: 'duration_months', label: 'Internship duration (months)' },
  { key: 'years_worked', label: 'Years worked (overrides calculation)' },
]

export const compactParams = (p: Record<string, string>): Record<string, string> =>
  Object.fromEntries(Object.entries(p).filter(([, v]) => v.trim() !== ''))
