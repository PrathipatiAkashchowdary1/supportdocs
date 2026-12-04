import { EMAIL_RE } from './format'

export type Errors = Record<string, string>

export function required(values: Record<string, unknown>, fields: Record<string, string>): Errors {
  const e: Errors = {}
  for (const [k, label] of Object.entries(fields)) {
    const v = values[k]
    if (v === undefined || v === null || String(v).trim() === '') e[k] = `${label} is required`
  }
  return e
}

export const emailError = (v: string): string | undefined => (v && !EMAIL_RE.test(v) ? 'Enter a valid email address' : undefined)

/** Empty strings become null so optional fields are cleared rather than stored as "". */
export function clean<T extends Record<string, unknown>>(obj: T): Record<string, unknown> {
  return Object.fromEntries(Object.entries(obj).map(([k, v]) => [k, typeof v === 'string' && v.trim() === '' ? null : v]))
}

export const today = (): string => new Date().toISOString().slice(0, 10)
