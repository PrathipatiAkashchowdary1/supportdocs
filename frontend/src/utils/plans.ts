import type { Term } from '../types'

export const inr = (amount: string | number) =>
  new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 }).format(Number(amount))

export const planName = (code: string | null) => (code ? code.replace(/^PLAN_/, 'Plan ') : '—')

export const PAYMENT_TEXT: Record<string, string> = {
  UNPAID: 'Not paid yet',
  PENDING: 'Waiting for verification',
  APPROVED: 'Plan active',
  REJECTED: 'Payment not verified',
  EXEMPT: 'No plan needed',
}

export const isPaid = (t: Pick<Term, 'payment_status'>) => t.payment_status === 'APPROVED' || t.payment_status === 'EXEMPT'
export const needsPayment = (t: Pick<Term, 'payment_status'>) => t.payment_status === 'UNPAID' || t.payment_status === 'REJECTED'

/** True when ``type`` may be requested for this term under its plan (the server enforces the same rule). */
export function planAllows(term: Pick<Term, 'allowed_letter_types' | 'payment_status'>, type: string, gated: string[] | undefined): boolean {
  if (term.allowed_letter_types === null || term.payment_status === 'EXEMPT') return true
  if (term.payment_status !== 'APPROVED') return false
  return term.allowed_letter_types.includes(type) || !(gated ?? []).includes(type)
}

/** Link to the registration wizard for one employee (it pays every unpaid term); ``addTerm`` starts by adding terms. */
export function registerLink(base: string, role: string | undefined, employeeId?: number, addTerm = false) {
  const q = new URLSearchParams()
  if (employeeId && role !== 'USER') q.set('employee', String(employeeId))
  if (addTerm) q.set('add', '1')
  const path = role === 'USER' ? `${base}/register` : `${base}/employees/register`
  return q.size ? `${path}?${q}` : path
}
